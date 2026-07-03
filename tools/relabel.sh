#!/usr/bin/env bash

set -euo pipefail

# 定义 usage 函数，用于输出帮助信息
usage() {
    cat <<EOF
用法:
    $(basename "$0") [--dry-run] <标签目录> <原类别ID> <目标类别ID>

功能:
    批量修改 YOLO 标签文件中的类别 ID。
    仅替换每行开头的类别 ID，不修改后面的坐标数据。

参数:
    <标签目录>      包含 .txt 标签文件的目录。
    <原类别ID>      需要被替换的类别 ID。
    <目标类别ID>    替换后的类别 ID。

选项:
    -n, --dry-run   只预览将要修改的文件和行数，不实际写入。
    -h, --help      显示此帮助信息。

示例:
    $0 --dry-run datasets/test/check_cuff/labels 0 1
    $0 datasets/test/check_cuff/labels 0 1
EOF
    exit "${1:-0}"
}

dry_run=0
args=()

# 1. 解析命令行选项，普通参数统一放入 args 数组
while [[ $# -gt 0 ]]; do
    case "$1" in
        -n|--dry-run)
            dry_run=1
            shift
            ;;
        -h|--help)
            usage 0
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
            usage 2 >&2
            ;;
        *)
            args+=("$1")
            shift
            ;;
    esac
done

# 2. 校验必需参数数量：标签目录、原类别 ID、目标类别 ID
if [[ ${#args[@]} -ne 3 ]]; then
    usage 2 >&2
fi

label_dir="${args[0]}"
from="${args[1]}"
to="${args[2]}"

# 3. 防止传入空类别 ID，避免出现误替换
if [[ -z "$from" || -z "$to" ]]; then
    echo "FROM and TO must not be empty." >&2
    usage 2 >&2
fi

# 4. 确认标签目录存在
if [[ ! -d "$label_dir" ]]; then
    echo "Not a directory: $label_dir" >&2
    exit 1
fi

# 5. 构造匹配前缀，确保只替换行首的类别 ID 和后面的空格
from_prefix="${from% } "
to_prefix="${to% } "

files_changed=0
lines_changed=0

# 6. 遍历标签目录下的 .txt 文件，只处理当前目录，不递归子目录
while IFS= read -r -d '' label_file; do
    # 统计当前文件中需要替换的标签行数量
    matching_lines=$(
        FROM_PREFIX="$from_prefix" awk '
            BEGIN { count = 0; from = ENVIRON["FROM_PREFIX"] }
            index($0, from) == 1 { count++ }
            END { print count }
        ' "$label_file"
    )

    if [[ "$matching_lines" -eq 0 ]]; then
        continue
    fi

    # dry-run 模式只输出预览；正常模式使用 perl 原地替换
    if [[ "$dry_run" -eq 1 ]]; then
        echo "would update: $label_file ($matching_lines line(s))"
    else
        FROM_PREFIX="$from_prefix" TO_PREFIX="$to_prefix" perl -0pi -e '
            BEGIN {
                $from = $ENV{"FROM_PREFIX"};
                $to = $ENV{"TO_PREFIX"};
            }
            s/^\Q$from\E/$to/mg;
        ' "$label_file"
        echo "updated: $label_file ($matching_lines line(s))"
    fi

    files_changed=$((files_changed + 1))
    lines_changed=$((lines_changed + matching_lines))
done < <(find "$label_dir" -maxdepth 1 -type f -name '*.txt' -print0 | sort -z)

# 7. 输出处理结果汇总
if [[ "$dry_run" -eq 1 ]]; then
    echo "Summary: would update $files_changed file(s), $lines_changed line(s)."
else
    echo "Summary: updated $files_changed file(s), $lines_changed line(s)."
fi
