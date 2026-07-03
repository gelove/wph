@echo off
chcp 65001 >nul
echo ================================================
echo    YOLO + PySide6 Windows 打包脚本 (uv)
echo ================================================

set APP_NAME=Detector
set MAIN_SCRIPT=gui.py
set MODEL_DIR=weights

:: ====================== 选择打包模式 ======================
set MODE=cpu
if "%1"=="gpu" set MODE=gpu
if "%1"=="GPU" set MODE=gpu

echo 当前打包模式: %MODE%

:: ====================== uv 虚拟环境 ======================
if not exist ".venv" (
    echo [INFO] 创建 uv 虚拟环境...
    uv venv --python 3.12
)

call .venv\Scripts\activate
echo [INFO] 已激活虚拟环境

:: ====================== 安装依赖 ======================
echo [INFO] 安装依赖...

if "%MODE%"=="gpu" (
    echo [INFO] 安装 GPU 版本...
    @REM uv pip install -e ".[gpu]"
    uv sync --extra gpu
) else (
    echo [INFO] 安装 CPU 版本...
    @REM uv pip install -e ".[cpu]"
    uv sync --extra cpu
)

uv pip install pyinstaller tensorboard

:: ====================== 清理旧文件 ======================
echo [INFO] 清理旧打包文件...
if exist build rd /s /q build
if exist dist rd /s /q dist

REM ===== PySide6 plugins path =====
echo 查找 PySide6 plugins 路径...
for /f "delims=" %%i in ('python -c "import PySide6;from pathlib import Path;p=Path(PySide6.__file__).parent;plugins=p/'plugins';print(plugins.as_posix())"') do set PLUGINS_PATH=%%i

echo plugins路径: %PLUGINS_PATH%

:: ====================== 开始打包 ======================
echo [INFO] 开始打包...

:: 确保 build 目录存在（避免 base_library.zip 写入失败）
if not exist build mkdir build

pyinstaller app.spec --noconfirm --log-level WARN

echo.
echo ================================================
echo 打包完成！
echo 可执行文件位置: dist\%APP_NAME%.exe
echo ================================================

pause
