# PyInstaller recipe. Run through desktop/build.sh, which prepares desktop/build first.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

here = Path(SPECPATH)
sys.path.insert(0, str(here.parent / "core"))
from helix import __version__
mac = sys.platform == "darwin"

datas = [(str(here / "build" / "web"), "web")] + collect_data_files("lightgbm")
hidden = (
    collect_submodules("helix")
    + collect_submodules("uvicorn")
    + collect_submodules("alpaca.trading")
    + ["alpaca.common.exceptions", "onnxruntime"]
)
# LightGBM needs an OpenMP runtime that a user's machine may not have; build.sh finds it.
binaries = collect_dynamic_libs("lightgbm") + collect_dynamic_libs("onnxruntime") + [
    (str(p), ".") for p in (here / "build" / "lib").glob("*") if p.is_file()
]

a = Analysis(
    [str(here / "helix_app.py")],
    pathex=[str(here.parent / "core")],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    excludes=["ccxt", "duckdb", "psycopg", "psycopg_binary", "tkinter", "matplotlib", "pytest",
              "hypothesis", "IPython", "mypy", "ruff"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="quAIntitative", console=False,
          icon=str(here / "build" / ("icon.icns" if mac else "icon.ico"))
          if (here / "build" / ("icon.icns" if mac else "icon.ico")).exists() else None)
coll = COLLECT(exe, a.binaries, a.datas, name="quAIntitative")
if mac:
    app = BUNDLE(
        coll,
        name="quAIntitative.app",
        icon=str(here / "build" / "icon.icns"),
        bundle_identifier="app.helix.desktop",
        version=__version__,
        info_plist={
            "CFBundleShortVersionString": __version__,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
            "LSApplicationCategoryType": "public.app-category.finance",
            # Shown by macOS the first time the person switches the microphone on.
            "NSMicrophoneUsageDescription": "So that you can talk to your trading coach. "
            "What you say is turned into text on this Mac. The sound is never saved or sent.",
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        },
    )
