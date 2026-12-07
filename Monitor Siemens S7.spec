from pathlib import Path
from PyInstaller.utils.hooks import copy_metadata

root = Path(SPECPATH)
assets = [(str(root / name), name) for name in ("assets", "esempi")]
analysis = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[],
    datas=assets + copy_metadata("python-snap7"),
    hiddenimports=["snap7.util", "snap7.type", "snap7.error"],
    hookspath=[],
    excludes=[],
)
archive = PYZ(analysis.pure)
exe = EXE(
    archive, analysis.scripts, analysis.binaries, analysis.datas, [],
    name="Monitor Siemens S7",
    icon=str(root / "assets" / "xhicks.ico"),
    console=False,
    upx=False,
)

