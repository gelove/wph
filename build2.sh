#!/bin/bash

# =============== YOLO + PySide6 Ubuntu 打包脚本 (使用 uv) ===============

set -e  # 遇到错误立即退出

echo "=== YOLO + PySide6 打包脚本 (uv) ==="

# ====================== 配置区域 ======================
APP_NAME="Detector"
SPEC_FILE="app.spec"
MODE="cpu"                      # 默认 cpu，可改为 gpu

# 支持通过参数切换模式： ./build.sh gpu
if [ "$1" = "gpu" ] || [ "$1" = "cuda" ]; then
    MODE="gpu"
fi

echo "打包模式: $MODE"

# ====================== uv 虚拟环境 ======================
if [ ! -d ".venv" ]; then
    echo "创建 uv 虚拟环境..."
    uv venv --python 3.1

echo "激活 uv 虚拟环境..."
source .venv/bin/activate

# ====================== 安装依赖 ======================
echo "安装依赖 (ultralytics + PySide6)..."

if [ "$MODE" = "gpu" ]; then
    echo "安装 GPU 版本..."
    # uv pip install -e ".[gpu]"
    uv sync --extra gpu
else
    echo "安装 CPU 版本..."
    # uv pip install -e ".[cpu]"
    uv sync --extra cpu
fi

uv pip install pyinstaller

# ====================== 关键：减少警告 ======================
echo "安装 tensorboard（消除 torch 警告）..."
uv pip install tensorboard   # ← 加上这行即可解决大部分 tensorboard 警告

# ====================== 安装系统依赖（解决 Qt 库缺失） ======================
echo "安装系统依赖（减少 Qt plugins 警告）..."
# sudo apt update
# sudo apt install -y libgl1 libglib2.0-0 libsm6 libxext6 libxrender-dev libfontconfig1 libqt6core6 libqt6gui6 libqt6widgets6 libqt6printsupport6 libqt6dbus6 libqt6opengl6 libtiff6 libodbc2 libpq5 libmysqlclient24 libgomp1 libxcb-cursor0

# ====================== 清理旧文件 ======================
echo "清理旧打包文件..."
rm -rf build dist

if [ ! -f "$SPEC_FILE" ]; then
    echo "错误：找不到 $SPEC_FILE"
    exit 1
fi

# ====================== 执行打包 ======================
echo "开始打包..."
pyinstaller "$SPEC_FILE" --clean

echo "=== 打包完成！==="
echo "可执行文件: dist/$APP_NAME"

# 可选 UPX 压缩
if command -v upx &> /dev/null; then
    echo "正在使用 UPX 压缩..."
    upx --best "dist/$APP_NAME" 2>/dev/null || true
fi

ls -lh dist/
