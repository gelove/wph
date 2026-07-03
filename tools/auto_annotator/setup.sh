#!/bin/bash
# Rex-Omni 自动安装脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"
REX_OMNI_DIR="/tmp/Rex-Omni-$(date +%s)"
FORCE_REINSTALL=false

# 解析参数
while [[ $# -gt 0 ]]; do
    case $1 in
        -y|--yes)
            FORCE_REINSTALL=true
            shift
            ;;
        *)
            echo "未知参数: $1"
            echo "用法: $0 [-y|--yes]"
            exit 1
            ;;
    esac
done

echo "================================"
echo "Rex-Omni 安装脚本"
echo "================================"
echo ""

# 检查 uv 是否安装
if ! command -v uv &> /dev/null; then
    echo "错误: uv 未安装"
    echo "请先安装 uv: curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi

# 检查是否已安装
if [ -d "$VENV_DIR" ]; then
    echo "检测到已存在的环境: $VENV_DIR"
    if [ "$FORCE_REINSTALL" = true ]; then
        echo "删除现有环境..."
        rm -rf "$VENV_DIR"
    else
        if [ -t 0 ]; then
            # 交互式终端
            read -p "是否删除并重新安装？(y/N) " -n 1 -r
            echo
            if [[ $REPLY =~ ^[Yy]$ ]]; then
                echo "删除现有环境..."
                rm -rf "$VENV_DIR"
            else
                echo "安装已取消"
                exit 0
            fi
        else
            # 非交互式模式，默认不覆盖
            echo "非交互模式下检测到已存在环境，使用 -y 参数强制重装"
            exit 1
        fi
    fi
fi

# 克隆 Rex-Omni
echo ""
echo "[1/7] 克隆 Rex-Omni..."
if [ -d "$REX_OMNI_DIR" ]; then
    rm -rf "$REX_OMNI_DIR"
fi
git clone --depth 1 https://github.com/IDEA-Research/Rex-Omni.git "$REX_OMNI_DIR"

# 创建虚拟环境
echo ""
echo "[2/7] 创建虚拟环境..."
cd "$SCRIPT_DIR"
uv venv "$VENV_DIR" --python 3.10

# 激活环境
echo ""
echo "[3/7] 激活虚拟环境..."
source "$VENV_DIR/bin/activate"

# 设置 CUDA 环境变量（修复 flash-attn 编译路径问题）
export CUDA_HOME=/usr/local/cuda
export PATH=$CUDA_HOME/bin:$PATH
export LD_LIBRARY_PATH=$CUDA_HOME/lib64:$LD_LIBRARY_PATH

# 安装 PyTorch（必须先安装，flash-attn 编译时需要）
echo ""
echo "[4/7] 安装 PyTorch (这可能需要几分钟)..."
uv pip install torch==2.7.0 torchvision --index-url https://download.pytorch.org/whl/cu128

# 安装 ninja（加速编译）
echo ""
echo "[5/7] 安装编译工具..."
uv pip install ninja packaging wheel

# 安装 Rex-Omni（使用 --no-build-isolation 让 flash-attn 能找到 torch）
echo ""
echo "[6/7] 安装 Rex-Omni 依赖 (flash-attn 编译较慢，请耐心等待 5-10 分钟)..."
cd "$REX_OMNI_DIR"
# 安装依赖
uv pip install --no-build-isolation -r requirements.txt
# 安装到虚拟环境中
uv pip install .

# 测试安装
echo ""
echo "[7/7] 测试安装..."
if python -c "from rex_omni import RexOmniWrapper; print('✓ Rex-Omni 导入成功')" 2>/dev/null; then
    echo "✓ 安装验证通过"
else
    echo "✗ 安装验证失败"
    exit 1
fi

# 清理临时目录（现在可以安全删除）
cd "$SCRIPT_DIR"
rm -rf "$REX_OMNI_DIR"

echo ""
echo "================================"
echo "安装完成！"
echo "================================"
echo ""
echo "虚拟环境位置: $VENV_DIR"
echo ""
echo "使用方法："
echo "  1. 使用便捷脚本（推荐）："
echo "     ./tools/auto_annotate auto-label <image_dir> --categories <categories>"
echo ""
echo "  2. 手动激活环境："
echo "     source $VENV_DIR/bin/activate"
echo "     PYTHONPATH=./tools python -m auto_annotator auto-label <image_dir> --categories <categories>"
echo ""
