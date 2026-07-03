#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<EOF
用法:
    $(basename "$0") [--dry-run] [源目录] [目标目录]

功能: 将 源目录 下每个一级子目录中的图片和标签合并到一个总的目标目录中:
    目标目录/images
    目标目录/labels

默认值:
    源目录    datasets/test
    目标目录  datasets/detect

短名称(不带 "/") 会被自动解析为 datasets/ 下的相对路径。例如:
    test    -> datasets/test
    detect  -> datasets/detect

当目标文件名已存在时，会将源文件夹的名称追加到文件基名中。如果追加后仍冲突，则再追加数字后缀。

示例:
    $0 --dry-run
    $0
    $0 datasets/test datasets/detect
    $0 test detect
    $0 val train
EOF
    exit "${1:-0}"
}

dry_run=0
args=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        -n|--dry-run)
            dry_run=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            while [[ $# -gt 0 ]]; do
                args+=("$1")
                shift
            done
            ;;
        -*)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
        *)
            args+=("$1")
            shift
            ;;
    esac
done

if [[ ${#args[@]} -gt 2 ]]; then
    usage >&2
    exit 2
fi

# 解析输入路径，如果是不带 "/" 的短名称，则默认相对于 datasets/ 目录
resolve_dataset_dir() {
    local dir="$1"

    if [[ "$dir" != "." && "$dir" != ".." && "$dir" != */* && "$dir" != ./* && "$dir" != ../* && "$dir" != /* ]]; then
        printf 'datasets/%s\n' "$dir"
    else
        printf '%s\n' "$dir"
    fi
}

source_dir="$(resolve_dataset_dir "${args[0]:-datasets/test}")"
target_dir="$(resolve_dataset_dir "${args[1]:-datasets/detect}")"
target_images_dir="$target_dir/images"
target_labels_dir="$target_dir/labels"

# 检查源目录是否存在
if [[ ! -d "$source_dir" ]]; then
    echo "Not a directory: $source_dir" >&2
    exit 1
fi

# 如果不是模拟运行 (dry-run)，则创建目标文件夹
if [[ "$dry_run" -eq 0 ]]; then
    mkdir -p "$target_images_dir" "$target_labels_dir"
fi

would_or_did="copied"
if [[ "$dry_run" -eq 1 ]]; then
    would_or_did="would copy"
fi

# 执行复制的函数
copy_one() {
    local src="$1"
    local dst="$2"

    if [[ -e "$dst" ]]; then
        echo "Refusing to overwrite existing file: $dst" >&2
        exit 1
    fi

    if [[ "$dry_run" -eq 1 ]]; then
        echo "would copy: $src -> $dst"
    else
        cp -p -- "$src" "$dst"
        echo "copied: $src -> $dst"
    fi

    # 记录该目标路径已被占用
    reserved_targets["$dst"]=1
}

# 检查候选的目标文件名是否已经存在冲突
candidate_conflicts() {
    local candidate_base="$1"
    local image_list="$2"
    local label_file="$3"
    local src filename ext dst

    # 检查图片文件是否冲突
    while IFS= read -r src; do
        [[ -n "$src" ]] || continue
        filename="${src##*/}"
        ext=".${filename##*.}"
        dst="$target_images_dir/$candidate_base$ext"
        [[ ! -e "$dst" && -z "${reserved_targets[$dst]+x}" ]] || return 0
    done <<< "$image_list"

    # 检查标签文件是否冲突
    if [[ -n "$label_file" ]]; then
        dst="$target_labels_dir/$candidate_base.txt"
        [[ ! -e "$dst" && -z "${reserved_targets[$dst]+x}" ]] || return 0
    fi

    return 1 # 没有冲突
}

declare -A reserved_targets=()

images_copied=0
labels_copied=0
folders_seen=0
renamed_groups=0

# 遍历源目录下的所有一级子目录
while IFS= read -r -d '' source_dir; do
    folder_name="${source_dir##*/}"
    images_dir="$source_dir/images"
    labels_dir="$source_dir/labels"

    # 用于暂存当前子目录中以 文件基名 (不含扩展名) 为键的数据
    declare -A keys=()
    declare -A images_by_key=()
    declare -A label_by_key=()

    # 读取 images 文件夹下所有支持的图片格式
    if [[ -d "$images_dir" ]]; then
        while IFS= read -r -d '' image_file; do
            filename="${image_file##*/}"
            stem="${filename%.*}"
            keys["$stem"]=1
            images_by_key["$stem"]+="$image_file"$'\n'
        done < <(
            find "$images_dir" -maxdepth 1 -type f \
                \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' \
                   -o -iname '*.bmp' -o -iname '*.webp' -o -iname '*.tif' \
                   -o -iname '*.tiff' \) -print0 | sort -z
        )
    fi

    # 读取 labels 文件夹下所有的 txt 文件
    if [[ -d "$labels_dir" ]]; then
        while IFS= read -r -d '' label_file; do
            filename="${label_file##*/}"
            stem="${filename%.txt}"
            keys["$stem"]=1
            label_by_key["$stem"]="$label_file"
        done < <(find "$labels_dir" -maxdepth 1 -type f -name '*.txt' -print0 | sort -z)
    fi

    [[ ${#keys[@]} -gt 0 ]] || continue
    folders_seen=$((folders_seen + 1))

    # 处理收集到的每一个基名文件组（图片及其对应的标签）
    while IFS= read -r stem; do
        image_list="${images_by_key[$stem]-}"
        label_file="${label_by_key[$stem]-}"
        target_base="$stem"

        # 如果在目标文件夹中存在冲突，则通过追加文件夹名和数字后缀来重命名文件
        if candidate_conflicts "$target_base" "$image_list" "$label_file"; then
            target_base="${stem}_${folder_name}"
            suffix_number=2
            while candidate_conflicts "$target_base" "$image_list" "$label_file"; do
                target_base="${stem}_${folder_name}_${suffix_number}"
                suffix_number=$((suffix_number + 1))
            done
            renamed_groups=$((renamed_groups + 1))
        fi

        # 复制图片
        while IFS= read -r image_file; do
            [[ -n "$image_file" ]] || continue
            filename="${image_file##*/}"
            ext=".${filename##*.}"
            copy_one "$image_file" "$target_images_dir/$target_base$ext"
            images_copied=$((images_copied + 1))
        done <<< "$image_list"

        # 复制标签
        if [[ -n "$label_file" ]]; then
            copy_one "$label_file" "$target_labels_dir/$target_base.txt"
            labels_copied=$((labels_copied + 1))
        fi
    done < <(printf '%s\n' "${!keys[@]}" | sort)

    unset keys images_by_key label_by_key
done < <(find "$source_dir" -mindepth 1 -maxdepth 1 -type d -print0 | sort -z)

echo "汇总: $would_or_did $images_copied 个图片, $labels_copied 个标签，来自 $folders_seen 个文件夹。"
echo "由于名称冲突而重命名的组数: $renamed_groups."
