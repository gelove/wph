#!/bin/bash

# =============== YOLO + PySide6 Ubuntu 打包脚本 (使用 uv) ===============

set -e  # 遇到错误立即退出

echo "=== YOLO + PySide6 打包脚本 (uv) ==="

# ====================== 配置区域 ======================
APP_NAME="Detector"
MAIN_SCRIPT="gui.py"            # ← 改成你的主文件
MODEL_DIR="weights"             # 模型文件夹（如果没有可留空）
MODE="cpu"                      # 默认 cpu，可改为 gpu

# 支持通过参数切换模式： ./build.sh gpu
if [ "$1" = "gpu" ] || [ "$1" = "cuda" ]; then
    MODE="gpu"
fi

echo "打包模式: $MODE"

# ====================== uv 虚拟环境 ======================
if [ ! -d ".venv" ]; then
    echo "创建 uv 虚拟环境..."
    uv venv --python 3.12
fi

echo "激活 uv 虚拟环境..."
source .venv/bin/activate

# ====================== 安装依赖 ======================
echo "安装依赖 (ultralytics + PySide6)..."

if [ "$MODE" = "gpu" ]; then
    echo "安装 GPU 版本..."
    # uv pip install -e ".[gpu]"
    uv sync --extra gpu --refresh
else
    echo "安装 CPU 版本..."
    # uv pip install -e ".[cpu]"
    uv sync --extra cpu --refresh
fi

echo "安装打包工具 pyinstaller..."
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
rm -rf build dist *.spec

# ====================== 关键修复：查找 PySide6 plugins 真实路径 ======================
echo "正在查找 PySide6 plugins 路径..."

PLUGINS_PATH=$(python -c '
import PySide6
import os
from pathlib import Path

pyside_dir = Path(PySide6.__file__).parent
plugins = pyside_dir / "plugins"

if plugins.exists():
    print(plugins)
else:
    # 常见其他可能位置
    for p in pyside_dir.rglob("plugins"):
        if p.is_dir():
            print(p)
            break
    else:
        # 最后尝试系统路径
        print("/usr/lib/x86_64-linux-gnu/qt6/plugins")
')

echo "找到 plugins 路径: $PLUGINS_PATH"

# exit 0

# ====================== 生成 spec 文件（动态生成） ======================
cat > app.spec << EOF
import os
from pathlib import Path

block_cipher = None

a = Analysis(
    ['$MAIN_SCRIPT'],
    pathex=[],
    binaries=[],
    datas=[
        ('$MODEL_DIR', '$MODEL_DIR'),
        # 动态传入 plugins 路径
        ('$PLUGINS_PATH', 'PySide6/plugins'),
    ],
    hiddenimports=[
        'ultralytics',
        'ultralytics.nn.tasks',
        'ultralytics.utils',
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtDBus',
        'torch',
        'cv2',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # excludes=['tkinter', 'PyQt5'],
    excludes=[
        'tkinter', 'PyQt5', 'PySide2',
        'tensorboard', 'torch.utils.tensorboard',           # 主动排除
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='$APP_NAME',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # GUI 程序关闭控制台
    disable_windowed_traceback=False,
    target_arch=None,
)
EOF

# ====================== 执行打包 ======================
echo "开始打包..."
pyinstaller app.spec --clean

echo "=== 打包完成！==="
echo "可执行文件: dist/$APP_NAME"

# 可选 UPX 压缩
if command -v upx &> /dev/null; then
    echo "正在使用 UPX 压缩..."
    upx --best "dist/$APP_NAME" 2>/dev/null || true
fi

ls -lh dist/
