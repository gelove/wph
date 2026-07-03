#!/usr/bin/env bash

# intersect_files - 保留图片与JSON文件的交集，删除无配对的文件
set -euo pipefail

usage() {
    cat <<EOF
用法:
    $(basename "$0") <directory>

保留目录中具有相同文件名（不含扩展名）的图片和JSON文件对，
删除没有配对的图片或JSON文件。

参数:
    directory 目标目录路径（默认为当前目录）

支持的图片格式: jpg, jpeg, png（不区分大小写）

示例:
    $0 datasets/yolo/clothes
    $0 .

假设目录中有以下文件:
    frame_001.jpg, frame_001.json   # 保留（互相配对）
    frame_002.png                   # 删除（缺少 frame_002.json）
    frame_003.json                  # 删除（缺少 frame_003.jpg/png）
EOF
    exit "${1:-0}"
}

[[ "${1:-}" == "-h" || "${1:-}" == "--help" ]] && usage 0

dir="${1:-.}"

if [ ! -d "$dir" ]; then
    echo "Error: '$dir' is not a directory"
    echo
    usage 1
fi

deleted=0

for img in "$dir"/*.jpg "$dir"/*.jpeg "$dir"/*.png "$dir"/*.JPG "$dir"/*.JPEG "$dir"/*.PNG; do
    [ -f "$img" ] || continue
    base="${img%.*}"
    if [ ! -f "$base.json" ]; then
        rm "$img"
        echo "deleted: $img"
        ((deleted++)) || true
    fi
done

for json in "$dir"/*.json; do
    [ -f "$json" ] || continue
    base="${json%.json}"
    found=0
    for ext in jpg jpeg png JPG JPEG PNG; do
        if [ -f "$base.$ext" ]; then
            found=1
            break
        fi
    done
    if [ "$found" -eq 0 ]; then
        rm "$json"
        echo "deleted: $json"
        ((deleted++)) || true
    fi
done

echo "done. deleted $deleted files."
