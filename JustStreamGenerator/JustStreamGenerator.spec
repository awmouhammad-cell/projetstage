# -*- mode: python ; coding: utf-8 -*-
# Spécification PyInstaller : build.bat -> dist\JustStreamGenerator\JustStreamGenerator.exe

block_cipher = None

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("juststream/resources", "juststream/resources")],
    hiddenimports=["PySide6.QtSvg", "PySide6.QtPdf", "PySide6.QtMultimedia",
                   "PySide6.QtMultimediaWidgets"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtQuick3D", "PySide6.QtCharts",
              "PySide6.QtDataVisualization"],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JustStreamGenerator",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="juststream/resources/app.ico",
)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False,
               name="JustStreamGenerator")
