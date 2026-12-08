# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hiddenimports = ['win32timezone']
hiddenimports += collect_submodules('win32com')


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('src\\ui\\style.qss', 'src\\ui'),
        ('themes', 'themes'),
        ('donation_alipay.png', '.'),
        ('donation_wechat.png', '.'),
    ] + collect_data_files('pypinyin', excludes=['**/*.pyi']),
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)
# pypinyin ships typing stubs as data. They are unnecessary at runtime.
a.datas = [
    entry for entry in a.datas
    if not (entry[0].replace("\\", "/").startswith("pypinyin/") and entry[0].endswith(".pyi"))
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DesktopFoldBox',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icon.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='DesktopFoldBox',
)
