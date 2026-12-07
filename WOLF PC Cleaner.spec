# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['WOLF_PC_Cleaner_1_2.pyw'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['wolf_boot_log.py'],
    excludes=['tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WOLF PC Cleaner',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    icon='wolf.ico',
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
