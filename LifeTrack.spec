# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成 onedir 形式的 LifeTrack 目录。

使用：
    pyinstaller --noconfirm --clean LifeTrack.spec
"""

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        "lifetrack.ui.pages.dashboard",
        "lifetrack.ui.pages.time_page",
        "lifetrack.ui.pages.expense_page",
        "lifetrack.ui.pages.calendar_page",
        "lifetrack.ui.pages.diary_page",
        "lifetrack.ui.pages.memory_page",
        "lifetrack.ui.pages.habit_page",
        "lifetrack.ui.pages.stats_page",
        "lifetrack.ui.pages.settings_page",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pandas", "numpy", "scipy", "PIL"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LifeTrack",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/lifetrack.ico",
    version="version_info.txt",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="LifeTrack",
)
