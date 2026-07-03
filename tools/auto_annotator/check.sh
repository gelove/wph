#!/bin/bash
# Rex-Omni 环境检查脚本

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"

echo "================================"
echo "Rex-Omni 环境检查"
echo "================================"
echo ""

# 检查虚拟环境
if [ -d "$VENV_DIR" ]; then
    echo "✓ 虚拟环境已找到: $VENV_DIR"
else
    echo "✗ 虚拟环境未找到"
    echo "  请运行: ./tools/auto_annotator/setup.sh"
    exit 1
fi

# 激活环境
source "$VENV_DIR/bin/activate"

which python

# 检查 Rex-Omni 包
echo -n "检查 Rex-Omni 包... "
if python -c "from rex_omni import RexOmniWrapper" 2>/dev/null; then
    echo "✓"
else
    echo "✗"
    echo "  Rex-Omni 未正确安装"
    exit 1
fi

# 检查 PyTorch
echo -n "检查 PyTorch... "
if python -c "import torch; print(f'✓ (版本 {torch.__version__})')" 2>/dev/null; then
    :
else
    echo "✗"
    exit 1
fi

# 检查 CUDA
echo -n "检查 CUDA 支持... "
if python -c "import torch; print('✓ CUDA 可用' if torch.cuda.is_available() else '✗ CUDA 不可用')" 2>/dev/null; then
    :
else
    echo "✗"
fi

echo ""
echo "================================"
echo "环境检查完成"
echo "================================"
echo ""
echo "可以开始使用 Rex-Omni 工具了！"
echo "使用方法: ./tools/auto_annotate auto-label <image_dir> --categories <categories>"
