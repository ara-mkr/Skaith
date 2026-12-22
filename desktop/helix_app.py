"""Skaith desktop app: the trading engine and its interface in one native window."""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

APP_NAME = "Skaith"
OLD_NAMES = ("Helix", "quAIntitative")  # earlier names, whose folders may hold records
PREFERRED_PORT = 47615
WINDOW = {"width": 1380, "height": 880}
SMALLEST = (900, 600)
BRAND_ICON = Path(__file__).resolve().parent / "brand" / "app-icon.png"
REPORT_URL = "https://github.com/ara-mkr/Skaith/issues/new"
SETTINGS_TEMPLATE = """# Skaith settings. Restart the app after changing this file.
# API keys are better added inside the app, where they are stored encrypted.

# paper: no real-money buying is possible.
# live:  spaces that pass every check may be opened with real money.
HELIX_MODE=paper

# Most the copilot may spend per day on hosted AI models, in US dollars.
LLM_DAILY_BUDGET_USD=5

# Optional Telegram alerts.
TELEGRAM_CHAT_ID=
"""


def data_home() -> Path:
    """Per-user folder for records, price history and settings."""
    if override := os.environ.get("HELIX_HOME"):
        return Path(override)
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", str(Path.home())))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
    # Existing records stay where they are. Moving them could lose something; reading them cannot.
    for name in OLD_NAMES:
        old = base / (name.lower() if name == "Helix" and sys.platform == "linux" else name)
        if old.exists():
            return old
    return base / APP_NAME


def resource(name: str) -> Path:
    """Path of a bundled file, both frozen and from a source checkout."""
    bundled = getattr(sys, "_MEIPASS", None)
    return Path(bundled) / name if bundled else Path(__file__).resolve().parent / "build" / name


def pick_port() -> int:
    """Keep one port so the window's saved state survives restarts; fall back when it is taken."""
    for port in (PREFERRED_PORT, 0):
        with socket.socket() as s:
            if sys.platform != "win32":  # a port closed moments ago is still usable
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return int(s.getsockname()[1])
    raise RuntimeError("No free local port")


def set_up_logging(home: Path) -> None:
    handler = logging.handlers.RotatingFileHandler(
        home / "helix.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for noisy in ("httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def notify_macos(title: str, body: str) -> None:
    """Show a system notification. Text is passed as arguments, never as script source."""
    script = (
        "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run"
    )
    subprocess.run(  # noqa: S603
        ["/usr/bin/osascript", "-e", script, title, body or " "],
        check=False,
        timeout=10,
        capture_output=True,
    )


def notify_linux(title: str, body: str) -> None:
    """Show a system notification where the desktop has `notify-send`; otherwise stay quiet."""
    if tool := shutil.which("notify-send"):
        subprocess.run(  # noqa: S603
            [tool, f"--app-name={APP_NAME}", "--", title, body or " "],
            check=False,
            timeout=10,
            capture_output=True,
        )


def notify_desktop(title: str, body: str) -> None:
    if sys.platform == "darwin":
        notify_macos(title, body)
    elif sys.platform == "linux":
        notify_linux(title, body)


def prepare_linux_window() -> None:
    """Choose Qt, and work where Ubuntu blocks the browser engine's own sandbox."""
    os.environ.setdefault("QT_API", "pyside6")
    limit = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
    blocked = limit.exists() and limit.read_text().strip() == "1"
    if blocked and not Path("/etc/apparmor.d/skaith").exists():
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")


def start_engine(home: Path, port: int) -> tuple[object, threading.Thread]:
    """Boot the API in a background thread and wait until it answers."""
    settings_file = home / "helix.env"
    if not settings_file.exists():
        settings_file.write_text(SETTINGS_TEMPLATE, encoding="utf-8")
        settings_file.chmod(0o600)
    os.environ["HELIX_WEB_DIR"] = str(resource("web"))
    os.environ["HELIX_ALLOWED_HOSTS"] = "127.0.0.1"

    import uvicorn

    from helix.api.main import create_app
    from helix.config import Settings

    settings = Settings(  # type: ignore[call-arg]
        _env_file=settings_file,
        helix_data_dir=home / "data",
        database_url="sqlite:///:memory:",
        helix_api_cors_origins="",
    )
    app = create_app(settings)
    if "--window-test" in sys.argv:
        listen_to_window(app)
    app.state.services.notices.channels.append(lambda n: notify_desktop(n.title, n.body))
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, access_log=False)
    )
    thread = threading.Thread(target=server.run, name="helix-engine", daemon=True)
    thread.start()
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1):
                return server, thread
        except OSError:
            if not thread.is_alive():
                break
            time.sleep(0.1)
    raise RuntimeError("The engine did not start")


def self_test(port: int) -> int:
    """Used by the build: prove that the packaged app can serve pages, compute and use LightGBM."""
    base = f"http://127.0.0.1:{port}"
    page = urllib.request.urlopen(f"{base}/research/", timeout=5).read().decode()  # noqa: S310
    if APP_NAME not in page:
        raise RuntimeError("The interface was not served")
    listed = json.load(urllib.request.urlopen(f"{base}/api/v1/strategies", timeout=5))  # noqa: S310
    if len(listed["strategies"]) < 8:
        raise RuntimeError("The engine did not answer correctly")
    import lightgbm as lgb
    import numpy as np

    data = lgb.Dataset(np.random.rand(400, 3), label=np.random.rand(400))
    lgb.train({"verbose": -1, "num_threads": 1}, data, num_boost_round=2)
    import alpaca.trading.client  # noqa: F401

    print("self-test passed")
    return 0


def saved_window(home: Path, screens: list[tuple[int, int, int, int]]) -> dict[str, Any]:
    """Linux: size and position from last time, or the defaults for whatever no longer makes sense.

    `screens` holds the x, y, width and height of every connected display.
    """
    try:
        was = json.loads((home / "window.json").read_text(encoding="utf-8"))
        width, height, x, y = (int(was[k]) for k in ("width", "height", "x", "y"))
    except (OSError, ValueError, KeyError, TypeError):
        return dict(WINDOW)
    size = {"width": max(width, SMALLEST[0]), "height": max(height, SMALLEST[1])}
    # The title bar has to be within reach, or the window could not be moved back.
    for left, top, wide, high in screens:
        if left <= x + 100 <= left + wide and top <= y + 10 <= top + high - 50:
            return {**size, "x": x, "y": y}
    return size


def remember_window(home: Path, window: Any) -> None:
    if sys.platform == "darwin":
        # macOS has its own form for this, which also copes with a display that is gone next time.
        state = {"frame": str(window.native.stringWithSavedFrame())}
        (home / "window.json").write_text(json.dumps(state), encoding="utf-8")
        return
    state = {
        "width": window.width,
        "height": window.height,
        "x": window.x,
        "y": window.y,
    }
    (home / "window.json").write_text(json.dumps(state), encoding="utf-8")


def show_in_folder(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", "-R", str(path)], check=False)  # noqa: S603
    elif tool := shutil.which("xdg-open"):
        folder = path if path.is_dir() else path.parent
        subprocess.run([tool, str(folder)], check=False)  # noqa: S603


def menu_runner(window: Any, home: Path) -> Any:
    """Carry out a menu entry by its command. See menus.py for the names."""

    def run(command: str) -> None:
        if command == "app:log":
            show_in_folder(home / "helix.log")
        elif command == "app:data":
            show_in_folder(home / "data")
        elif command == "app:report":
            webbrowser.open(REPORT_URL)
        elif command.startswith("window:"):
            state = json.dumps(command.removeprefix("window:"))
            window.run_js(f"document.documentElement.dataset.window = {state}")
        else:
            detail = json.dumps({"detail": command})
            window.run_js(f"window.dispatchEvent(new CustomEvent('skaith:command', {detail}))")

    # `run_js` waits for the window, which it could never do from the thread that draws it.
    return lambda command: threading.Thread(target=run, args=(command,), daemon=True).start()


def linux_menu(run: Any) -> list[Any]:
    """The same menus through pywebview. It has no shortcuts, but the page has them anyway."""
    from menus import MENUS, SETTINGS
    from webview.menu import Menu, MenuAction, MenuSeparator

    def entries(items: list[Any]) -> list[Any]:
        return [
            MenuAction(i.title, lambda c=i.command: run(c)) if i else MenuSeparator() for i in items
        ]

    return [
        Menu(title, entries([*items, None, SETTINGS] if title == "File" else items))
        for title, items in MENUS
    ]


def main() -> int:
    home = data_home()
    home.mkdir(parents=True, exist_ok=True)
    set_up_logging(home)
    port = pick_port()
    try:
        server, thread = start_engine(home, port)
    except Exception:
        logging.getLogger("helix").exception("Start-up failed")
        notify_desktop(f"{APP_NAME} could not start", f"Details are in {home / 'helix.log'}")
        return 1
    if "--self-test" in sys.argv:
        return self_test(port)

    if sys.platform == "linux":
        prepare_linux_window()
    import webview

    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.settings["ALLOW_DOWNLOADS"] = True
    mac = sys.platform == "darwin"
    place = dict(WINDOW)
    if not mac:
        try:
            screens = [(d.x, d.y, d.width, d.height) for d in webview.screens]
        except Exception:  # some Linux desktops cannot list their displays before a window exists
            screens = []
        place = saved_window(home, screens)
    window = webview.create_window(
        APP_NAME,
        # "launch" asks the page to go back to where it was when the app was last open.
        f"http://127.0.0.1:{port}/?launch",
        **place,
        min_size=SMALLEST,
        background_color="#0b0e0d",
        text_select=True,
    )
    run = menu_runner(window, home)
    kept: list[Any] = []
    if mac:
        from mac_window import USER_AGENT, dress

        window.events.before_show += lambda: kept.append(
            dress(window, APP_NAME, run, home / "window.json")
        )

    def closing() -> None:
        try:
            remember_window(home, window)
        except Exception:
            logging.getLogger("helix").exception("Could not save the window's place")

    window.events.closing += closing
    shown: list[str] = []
    webview.start(
        (lambda: shown.append(look_at_window(window))) if "--window-test" in sys.argv else None,
        gui="qt" if sys.platform == "linux" else None,
        private_mode=False,
        storage_path=str(home / "window"),
        user_agent=USER_AGENT if mac else None,
        # The packaged app has its icon built in. From source it would show Python's.
        icon=None if getattr(sys, "frozen", False) else str(BRAND_ICON),
        menu=[] if mac else linux_menu(run),
    )
    server.should_exit = True  # type: ignore[attr-defined]
    thread.join(timeout=8)
    if "--window-test" in sys.argv:
        print(f"window test: {shown[0] if shown else 'the window never opened'}")
        return 0 if shown and shown[0] == "ok" else 1
    return 0


SEEN: list[str] = []  # what the window under test says it is showing


def listen_to_window(app: Any) -> None:
    """The page's security policy blocks `eval`, so under test it reports its text by request."""
    from starlette.requests import Request
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route

    async def heard(request: Request) -> PlainTextResponse:
        SEEN.append(request.query_params.get("text", ""))
        return PlainTextResponse("ok")

    app.router.routes.insert(0, Route("/window-test", heard))


def look_at_window(window: Any) -> str:
    """Used by the build: prove that a real window opens and draws the interface."""
    ask = (
        "fetch('/window-test?text=' + encodeURIComponent("
        "(document.querySelector('main')?.innerText || '').slice(0, 400)))"
    )
    said = "the page stayed empty"
    try:
        for _ in range(60):
            time.sleep(0.5)
            window.run_js(ask)
            if any("Give an AI" in text for text in SEEN):
                said = "ok"
                break
    except Exception as exc:
        said = f"{type(exc).__name__}: {exc}"
    window.destroy()
    return said


if __name__ == "__main__":
    raise SystemExit(main())
