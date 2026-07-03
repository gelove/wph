#!/usr/bin/env bash

# 定义 Usage 函数
usage() {
    cat <<EOF
用法:
    $(basename "$0") <输入文件夹路径> [输出文件夹路径]

功能: 递归处理指定文件夹及其子文件夹中的所有 PNG 图片，将其高度缩放为 640p。

参数:
    <输入文件夹路径>    必需。包含待处理 PNG 图片的源文件夹路径。
    [输出文件夹路径]    可选。处理后的图片输出路径。
                      如果不指定，默认输出到当前目录下的 'output' 文件夹。

示例:
    $0 /path/to/photos
    $0 /path/to/photos /path/to/custom_output
    $0 ./my_images ./resized_images
EOF
    exit "${1:-0}"
}

# 1. 检查是否传入了至少一个参数，或者用户主动请求帮助
if [ $# -lt 1 ] || [ "$1" == "-h" ] || [ "$1" == "--help" ]; then
    usage
fi

# 2. 接收输入路径，并转换为绝对路径
INPUT_DIR=$(realpath "$1")

# 3. 判断是否传入了第二个参数，如果没有，则默认使用 'output'
if [ -n "$2" ]; then
    OUTPUT_DIR=$(realpath -m "$2")
else
    OUTPUT_DIR=$(realpath -m "output")
fi

# 4. 检查输入文件夹是否存在
if [ ! -d "$INPUT_DIR" ]; then
    echo "❌ 错误：输入文件夹 '$INPUT_DIR' 不存在！"
    exit 1
fi

echo "🚀 开始批量处理..."
echo "📁 输入目录: $INPUT_DIR"
echo "📂 输出目录: $OUTPUT_DIR"
echo "-----------------------------------"

# 5. 递归查找所有 png 文件，并排除输出目录本身
find "$INPUT_DIR" -name "*.png" -not -path "$OUTPUT_DIR*" | while read -r f; do
    # 截取相对路径
    rel_path="${f#$INPUT_DIR/}"

    # 拼接完整的输出路径
    output="$OUTPUT_DIR/$rel_path"

    # 自动创建所需的子文件夹
    mkdir -p "$(dirname "$output")"

    # 执行 FFmpeg 缩放命令
    echo "⚙️  处理中: $rel_path"
    ffmpeg -y -i "$f" -vf "scale=-2:640" "$output" >/dev/null 2>&1
done

echo "-----------------------------------"
echo "✅ 所有图片处理完成！"
