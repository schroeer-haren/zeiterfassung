# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

datas = [('/Users/philippschroer/dev/test/deepseek-test/src/zeiterfassung/ressourcen', 'zeiterfassung/ressourcen')]
datas += collect_data_files('holidays')
datas += collect_data_files('openpyxl')


a = Analysis(
    ['/Users/philippschroer/dev/test/deepseek-test/src/zeiterfassung/__main__.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Zeiterfassung',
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
    icon=['/Users/philippschroer/dev/test/deepseek-test/src/zeiterfassung/ressourcen/icon.icns'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Zeiterfassung',
)
app = BUNDLE(
    coll,
    name='Zeiterfassung.app',
    icon='/Users/philippschroer/dev/test/deepseek-test/src/zeiterfassung/ressourcen/icon.icns',
    bundle_identifier=None,
)
