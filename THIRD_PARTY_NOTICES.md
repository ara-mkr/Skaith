# Third-party notices

List every third-party project whose code is copied or adapted here, with its license.

| Project | License | What was used |
|---|---|---|
| [tradingview/lightweight-charts](https://github.com/tradingview/lightweight-charts) | Apache-2.0 | Interactive canvas candlestick, volume, and overlay chart component on `/chart` (includes required TradingView attribution link). |
| [Archivo](https://github.com/Omnibus-Type/Archivo) | OFL-1.1 | Interface typeface, bundled with the built site. |
| [pywebview](https://github.com/r0x0r/pywebview) | BSD-3-Clause | Native window of the desktop app. |
| [Qt](https://www.qt.io/) and [Qt for Python](https://doc.qt.io/qtforpython-6/) | LGPL-3.0 | Window of the Linux app only. Shipped unmodified as separate library files in `_internal/PySide6`, which can be replaced. |
| [Python.NET](https://github.com/pythonnet/pythonnet) | MIT | Connects the window to Windows. Windows app only. |
| [Microsoft WebView2 SDK](https://www.nuget.org/packages/Microsoft.Web.WebView2) | BSD-3-Clause | Small libraries that open the WebView2 already in Windows. Windows app only, shipped through pywebview. |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | Inno Setup License | Builds the Windows installer, and its installing program is part of that file. No code is copied here. |
| [three.js](https://github.com/mrdoob/three.js) | MIT | 3D coins on the website. A trimmed build is in `site/vendor/three.js`. |
| [Lenis](https://github.com/darkroomengineering/lenis) | MIT | Weighted scrolling on the website, in `site/vendor/lenis.js`. |
| [Lobe Icons](https://github.com/lobehub/lobe-icons) | MIT | One-colour logos of AI makers in `web/lib/logos.ts`. Each logo is the trademark of its owner and only says whose model it is. |
| [segno](https://github.com/heuer/segno) | BSD-3-Clause | Draws the QR code for the phone page. |
| [LightGBM](https://github.com/microsoft/LightGBM) | MIT | Learned ranking strategy; bundled with the desktop app. |
| [misaki](https://github.com/hexgrad/misaki) | Apache-2.0 | Rules for word endings in `core/helix/voice/pronounce.py` are adapted from it. Its British dictionaries are downloaded on first use of voice, not shipped. |
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [ONNX version](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX) | Apache-2.0 | The spoken voice. Downloaded on first use, not shipped. |
| [Moonshine base](https://huggingface.co/onnx-community/moonshine-base-ONNX) | MIT | Speech recognition. Downloaded on first use, not shipped. |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT | Runs both voice models; bundled with the desktop app. |
