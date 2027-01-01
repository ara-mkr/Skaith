# PyInstaller recipe. Run through desktop/build.sh, which prepares desktop/build first.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

here = Path(SPECPATH)
sys.path.insert(0, str(here.parent / "core"))
from helix import __version__
mac = sys.platform == "darwin"
windows = sys.platform == "win32"
icon = here / "build" / "icon.icns" if mac else here / "brand" / "app-icon.ico"
about = None
if windows:  # what Explorer shows under Properties, Details
    from PyInstaller.utils.win32 import versioninfo as vi

    numbers = (*(int(n) for n in __version__.split(".")[:3]), 0)
    words = {"ProductName": "Skaith", "FileDescription": "Skaith", "ProductVersion": __version__,
             "FileVersion": __version__, "CompanyName": "Skaith contributors",
             "LegalCopyright": "MIT License", "OriginalFilename": "Skaith.exe"}
    about = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(*w) for w in words.items()])]),
            vi.VarFileInfo([vi.VarStruct("Translation", [0x0409, 1200])]),
        ],
    )

datas = (
    [(str(here / "build" / "web"), "web")]
    + collect_data_files("lightgbm")
    + [(str(here.parent / "core" / "helix" / "phone" / n), "helix/phone") for n in ("page.html", "icon.png")]
)
hidden = (
    collect_submodules("helix")
    + collect_submodules("uvicorn")
    + collect_submodules("alpaca.trading")
    + ["alpaca.common.exceptions", "onnxruntime", "miniaudio", "_miniaudio", "_cffi_backend"]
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
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Skaith", console=False,
          icon=str(icon) if mac or windows else None, version=about)
coll = COLLECT(exe, a.binaries, a.datas, name="Skaith")
if mac:
    app = BUNDLE(
        coll,
        name="Skaith.app",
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
