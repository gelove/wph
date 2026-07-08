@echo off
chcp 65001 >nul
echo ================================================
echo    YOLO + PySide6 Windows 打包脚本 (uv)
echo ================================================

set APP_NAME=Detector
set MAIN_SCRIPT=gui.py
set MODEL_DIR=weights
set SPEC_FILE=app.spec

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
    uv sync --extra gpu --refresh
) else (
    echo [INFO] 安装 CPU 版本...
    @REM uv pip install -e ".[cpu]"
    uv sync --extra cpu --refresh
)

uv pip install pyinstaller tensorboard

:: ====================== 清理旧文件 ======================
echo [INFO] 清理旧打包文件...
if exist build rd /s /q build
if exist dist rd /s /q dist
if exist "%SPEC_FILE%" del /q "%SPEC_FILE%"

REM ===== PySide6 plugins path =====
echo 查找 PySide6 plugins 路径...
for /f "delims=" %%i in ('python -c "import PySide6;from pathlib import Path;p=Path(PySide6.__file__).parent;plugins=p/'plugins';print(plugins.as_posix())"') do set PLUGINS_PATH=%%i

echo plugins路径: %PLUGINS_PATH%

:: ====================== 生成 spec 文件（动态生成） ======================
echo [INFO] 生成 %SPEC_FILE%...
type nul > "%SPEC_FILE%"
>> "%SPEC_FILE%" echo import os
>> "%SPEC_FILE%" echo from pathlib import Path
>> "%SPEC_FILE%" echo.
>> "%SPEC_FILE%" echo block_cipher = None
>> "%SPEC_FILE%" echo.
>> "%SPEC_FILE%" echo a = Analysis(
>> "%SPEC_FILE%" echo     ['%MAIN_SCRIPT%'],
>> "%SPEC_FILE%" echo     pathex=[],
>> "%SPEC_FILE%" echo     binaries=[],
>> "%SPEC_FILE%" echo     datas=[
>> "%SPEC_FILE%" echo         ('%MODEL_DIR%', '%MODEL_DIR%'),
>> "%SPEC_FILE%" echo         ('%PLUGINS_PATH%', 'PySide6/plugins'),
>> "%SPEC_FILE%" echo     ],
>> "%SPEC_FILE%" echo     hiddenimports=[
>> "%SPEC_FILE%" echo         'ultralytics',
>> "%SPEC_FILE%" echo         'ultralytics.nn.tasks',
>> "%SPEC_FILE%" echo         'ultralytics.utils',
>> "%SPEC_FILE%" echo         'PySide6.QtCore',
>> "%SPEC_FILE%" echo         'PySide6.QtGui',
>> "%SPEC_FILE%" echo         'PySide6.QtWidgets',
>> "%SPEC_FILE%" echo         'PySide6.QtDBus',
>> "%SPEC_FILE%" echo         'torch',
>> "%SPEC_FILE%" echo         'cv2',
>> "%SPEC_FILE%" echo     ],
>> "%SPEC_FILE%" echo     hookspath=[],
>> "%SPEC_FILE%" echo     hooksconfig={},
>> "%SPEC_FILE%" echo     runtime_hooks=[],
>> "%SPEC_FILE%" echo     excludes=[
>> "%SPEC_FILE%" echo         'tkinter', 'PyQt5', 'PySide2',
>> "%SPEC_FILE%" echo         'tensorboard', 'torch.utils.tensorboard',
>> "%SPEC_FILE%" echo     ],
>> "%SPEC_FILE%" echo     noarchive=False,
>> "%SPEC_FILE%" echo ^)
>> "%SPEC_FILE%" echo.
>> "%SPEC_FILE%" echo pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
>> "%SPEC_FILE%" echo.
>> "%SPEC_FILE%" echo exe = EXE(
>> "%SPEC_FILE%" echo     pyz,
>> "%SPEC_FILE%" echo     a.scripts,
>> "%SPEC_FILE%" echo     a.binaries,
>> "%SPEC_FILE%" echo     a.zipfiles,
>> "%SPEC_FILE%" echo     a.datas,
>> "%SPEC_FILE%" echo     [],
>> "%SPEC_FILE%" echo     name='%APP_NAME%',
>> "%SPEC_FILE%" echo     debug=False,
>> "%SPEC_FILE%" echo     bootloader_ignore_signals=False,
>> "%SPEC_FILE%" echo     strip=False,
>> "%SPEC_FILE%" echo     upx=True,
>> "%SPEC_FILE%" echo     console=False,
>> "%SPEC_FILE%" echo     disable_windowed_traceback=False,
>> "%SPEC_FILE%" echo     target_arch=None,
>> "%SPEC_FILE%" echo ^)

echo [INFO] 使用 Python 确保 %SPEC_FILE% 以 UTF-8 写入...
python -c "from pathlib import Path; Path(r'%SPEC_FILE%').write_text('''import os\nfrom pathlib import Path\n\nblock_cipher = None\n\na = Analysis(\n    ['%MAIN_SCRIPT%'],\n    pathex=[],\n    binaries=[],\n    datas=[\n        ('%MODEL_DIR%', '%MODEL_DIR%'),\n        ('%PLUGINS_PATH%', 'PySide6/plugins'),\n    ],\n    hiddenimports=[\n        'ultralytics',\n        'ultralytics.nn.tasks',\n        'ultralytics.utils',\n        'PySide6.QtCore',\n        'PySide6.QtGui',\n        'PySide6.QtWidgets',\n        'PySide6.QtDBus',\n        'torch',\n        'cv2',\n    ],\n    hookspath=[],\n    hooksconfig={},\n    runtime_hooks=[],\n    excludes=[\n        'tkinter', 'PyQt5', 'PySide2',\n        'tensorboard', 'torch.utils.tensorboard',\n    ],\n    noarchive=False,\n)\n\npyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)\n\nexe = EXE(\n    pyz,\n    a.scripts,\n    a.binaries,\n    a.zipfiles,\n    a.datas,\n    [],\n    name='%APP_NAME%',\n    debug=False,\n    bootloader_ignore_signals=False,\n    strip=False,\n    upx=True,\n    console=False,\n    disable_windowed_traceback=False,\n    target_arch=None,\n)\n''', encoding='utf-8')"

:: ====================== 开始打包 ======================
echo [INFO] 开始打包...

:: 确保 build 目录存在（避免 base_library.zip 写入失败）
if not exist build mkdir build

pyinstaller "%SPEC_FILE%" --clean --noconfirm --log-level WARN

echo.
echo ================================================
echo 打包完成！
echo 可执行文件位置: dist\%APP_NAME%.exe
echo ================================================

pause
