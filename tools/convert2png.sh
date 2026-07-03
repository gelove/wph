#!/usr/bin/env bash

# 定义 usage 函数，用于输出帮助信息
usage() {
    cat <<EOF
用法:
    $(basename "$0") <目标文件夹路径>

描述:
    批量将指定目录下的 JPG/JPEG 图片转换为 PNG 格式，并保持原始画质。

参数:
    <目标文件夹路径>  包含待转换图片的文件夹路径（支持绝对路径和相对路径）

示例:
    $0 ./my_photos
    $0 /home/user/Pictures/my_photos
EOF
    exit "${1:-0}"
}

# 1. 检查是否传入了目标文件夹路径参数
if [ -z "$1" ]; then
    echo "错误: 缺少目标文件夹路径参数！"
    usage
fi

TARGET_DIR="$1"

# 2. 检查传入的路径是否为一个存在的目录
if [ ! -d "$TARGET_DIR" ]; then
    echo "错误: 路径 '$TARGET_DIR' 不存在或不是一个有效的文件夹！"
    usage
fi

# 3. 开启大小写不敏感匹配，且如果没有匹配文件时不报错
shopt -s nullglob nocaseglob

# 4. 遍历指定目标目录下的 jpg 和 jpeg 文件
for file in "$TARGET_DIR"/*.jpg "$TARGET_DIR"/*.jpeg; do
    # 提取不含扩展名的文件名
    name="${file%.*}"

    echo "正在转换: $file -> ${name}.png"

    # 使用 ffmpeg 进行转换
    # -compression_level 0 : 使用最快的无损压缩，确保画质不损失且转换速度最快
    # -y                   : 自动覆盖同名输出文件
    ffmpeg -i "$file" -compression_level 0 -y "${name}.png"
done

echo "指定目录下的图片转换完成！"
