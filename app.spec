import os
import sys
from pathlib import Path
import PySide6

block_cipher = None

pyside_dir = Path(PySide6.__file__).parent
app_name = 'Detector'
main_script = 'gui.py'
model_dir = 'weights'

def get_plugins_path():
    """返回 PySide6 plugins 目录路径，兼容 Windows 和 Linux"""
    # 1. 默认位置：PySide6 包内的 plugins 目录
    default = pyside_dir / "plugins"
    if default.exists():
        return str(default)

    # 2. 递归搜索 PySide6 包内可能嵌套的 plugins
    for p in pyside_dir.rglob("plugins"):
        if p.is_dir():
            return str(p)

    # 3. 系统级回退路径
    if sys.platform == "linux":
        for sys_path in [
            "/usr/lib/x86_64-linux-gnu/qt6/plugins",
            "/usr/lib/qt6/plugins",
            "/usr/lib64/qt6/plugins",
        ]:
            if Path(sys_path).exists():
                return sys_path
    elif sys.platform == "win32":
        import site
        for sp in site.getsitepackages():
            candidate = Path(sp) / "PySide6" / "plugins"
            if candidate.exists():
                return str(candidate)

    # 4) 最终回退：返回默认位置（即使不存在，让 PyInstaller 报清晰错误）
    return str(default)


plugins_path = get_plugins_path()

a = Analysis(
    [main_script],
    pathex=[],
    binaries=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    datas=[
        (model_dir, model_dir),
        # 动态传入 plugins 路径
        (plugins_path, 'PySide6/plugins'),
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
    excludes=[
        'tkinter', 'PyQt5', 'PySide2',
        'tensorboard', 'torch.utils.tensorboard', # 主动排除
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
    name=app_name,
    debug=False,
    bootloader_ignore_signals=False,
    disable_windowed_traceback=False,
    strip=False,
    upx=True,
    console=False,          # GUI 程序关闭控制台
    target_arch=None,
)
