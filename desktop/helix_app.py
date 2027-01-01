"""Skaith desktop app: the trading engine and its interface in one native window."""

from __future__ import annotations

import json
import logging
import logging.handlers
import mimetypes
import multiprocessing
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
IDEAL_SIZE = (1380, 880)
WINDOWS_ID = "Skaith.Desktop"  # the same as in windows/skaith.iss
WEBVIEW2_PAGE = "https://developer.microsoft.com/microsoft-edge/webview2/consumer/"
TESTING = "--self-test" in sys.argv or "--window-test" in sys.argv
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
        # Local, not roaming: price history is too big to copy between computers at every sign-in.
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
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


def notify_macos(title: str, body: str, *, sound: bool = False) -> None:
    """Show a system notification. Text is passed as arguments, never as script source."""
    show = "display notification (item 2 of argv) with title (item 1 of argv)"
    script = f"on run argv\n{show}{' sound name "Glass"' if sound else ''}\nend run"
    subprocess.run(  # noqa: S603
        ["/usr/bin/osascript", "-e", script, title, body or " "],
        check=False,
        timeout=10,
        capture_output=True,
    )


def notify_linux(title: str, body: str, *, sound: bool = False) -> None:
    """Show a system notification where the desktop has `notify-send`; otherwise stay quiet."""
    if tool := shutil.which("notify-send"):
        subprocess.run(  # noqa: S603
            [
                tool,
                f"--app-name={APP_NAME}",
                *(["--hint=string:sound-name:message-new-instant"] if sound else []),
                *("--", title, body or " "),
            ],
            check=False,
            timeout=10,
            capture_output=True,
        )


def notify_windows(title: str, body: str, *, sound: bool = False) -> int:
    """Show a system notification. Text travels as variables, never as script source."""
    toast = "Windows.UI.Notifications.ToastNotification"
    # Windows plays a sound unless the notice says not to.
    hush = (
        "$audio = $xml.CreateElement('audio'); $audio.SetAttribute('silent', 'true');"
        "$xml.DocumentElement.AppendChild($audio) | Out-Null;"
    )
    script = (
        "$ErrorActionPreference = 'Stop';"
        f"[{toast}Manager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
        f"$xml = [{toast}Manager]::GetTemplateContent('ToastText02');"
        "$lines = $xml.GetElementsByTagName('text');"
        "$lines.Item(0).AppendChild($xml.CreateTextNode($env:SKAITH_TITLE)) | Out-Null;"
        "$lines.Item(1).AppendChild($xml.CreateTextNode($env:SKAITH_BODY)) | Out-Null;"
        f"{'' if sound else hush}"
        f"[{toast}Manager]::CreateToastNotifier('{WINDOWS_ID}').Show([{toast}]::new($xml))"
    )
    system = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
    done = subprocess.run(  # noqa: S603
        [
            str(system / "WindowsPowerShell" / "v1.0" / "powershell.exe"),
            *("-NoProfile", "-NonInteractive", "-Command", script),
        ],
        check=False,
        timeout=20,
        capture_output=True,
        text=True,
        errors="replace",
        env={**os.environ, "SKAITH_TITLE": title, "SKAITH_BODY": body or " "},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if done.returncode:
        logging.getLogger("helix").warning("Notification failed: %s", done.stderr[-400:])
    return done.returncode


def tell_windows(text: str, *, ask: bool = False) -> bool:
    """A plain message box, for when there is no window yet. With `ask`, True means OK."""
    import ctypes

    ok_cancel, warning, front = 0x1, 0x30, 0x10000
    style = warning | front | (ok_cancel if ask else 0)
    return bool(ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, style) == 1)  # type: ignore[attr-defined]


def notify_desktop(title: str, body: str, *, sound: bool = False) -> None:
    if sys.platform == "darwin":
        notify_macos(title, body, sound=sound)
    elif sys.platform == "linux":
        notify_linux(title, body, sound=sound)
    elif sys.platform == "win32":
        notify_windows(title, body, sound=sound)


def corner(services: Any) -> tuple[str, str | None]:
    """The Dock's badge, and the menu bar's text or None when it is switched off. No amounts."""
    unread = services.notices.unread()
    badge = "99+" if unread > 99 else str(unread or "")
    if not services.notices.preferences.menu_bar:
        return badge, None
    if services.kill_switch.is_halted():
        return badge, "Stopped"
    total = services.desk.summary()
    before = total["equity"] - total["day_pnl"]
    if not total["spaces"] or before <= 0:
        return badge, APP_NAME
    change = f"{total['day_pnl'] / before:+.2%}"
    if change[1:] == "0.00%":
        return badge, change[1:]
    return badge, change.replace("-", "\u2212")


def watch_corner(services: Any, show: Any) -> None:
    """Call `show` with each new badge and text. Off the main thread, since the desk may be busy."""

    def run() -> None:
        last: tuple[str, str | None] | None = None
        while True:
            try:
                now = corner(services)
                if now != last:
                    show(*now)
                    last = now
            except Exception:
                logging.getLogger("helix").exception("Could not update the Dock or menu bar")
            time.sleep(3)

    threading.Thread(target=run, name="helix-corner", daemon=True).start()


def prepare_linux_window() -> None:
    """Choose Qt, and work where Ubuntu blocks the browser engine's own sandbox."""
    os.environ.setdefault("QT_API", "pyside6")
    limit = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
    blocked = limit.exists() and limit.read_text().strip() == "1"
    if blocked and not Path("/etc/apparmor.d/skaith").exists():
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")


def prepare_windows() -> None:
    """Undo three Windows defaults that would break a windowed app."""
    import ctypes

    # Without a console there is no output stream, and libraries that write to it would crash.
    sys.stdout = sys.stdout or open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    sys.stderr = sys.stderr or open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    # File types come from the registry, where other programs often relabel scripts as plain text.
    for kind, ending in (
        ("text/javascript", ".js"),
        ("text/css", ".css"),
        ("image/svg+xml", ".svg"),
        ("font/woff2", ".woff2"),
        ("application/manifest+json", ".webmanifest"),
    ):
        mimetypes.add_type(kind, ending)
    # Groups the window with its Start menu entry, and lets notifications carry the app's name.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_ID)  # type: ignore[attr-defined]


def windows_room() -> tuple[int, int]:
    """Free screen space without the taskbar, in the units that window sizes use."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    area, get_work_area = wintypes.RECT(), 0x30
    if not user32.SystemParametersInfoW(get_work_area, 0, ctypes.byref(area), 0):
        return IDEAL_SIZE
    scale = user32.GetDpiForSystem() / 96
    return int((area.right - area.left) / scale), int((area.bottom - area.top) / scale)


def window_shape(room: tuple[int, int]) -> dict[str, Any]:
    """The ideal size, or the whole screen where that does not fit."""
    width, height = (min(ideal, free) for ideal, free in zip(IDEAL_SIZE, room, strict=True))
    return {
        "width": width,
        "height": height,
        "min_size": (min(900, width), min(600, height)),
        "maximized": (width, height) != IDEAL_SIZE,
    }


def windows_can_draw() -> bool:
    """Without Microsoft's WebView2 the window falls back to Internet Explorer, which cannot."""
    from webview.platforms import winforms

    # The app is always dark, so its title bar is too, whatever the system's own theme.
    winforms.BrowserView.BrowserForm.is_dark_theme = lambda _form: True
    if winforms.renderer == "edgechromium":
        return True
    logging.getLogger("helix").error("WebView2 is missing")
    if not TESTING and tell_windows(
        f"{APP_NAME} needs Microsoft Edge WebView2, which is missing on this computer. "
        "It is free.\n\nPress OK to open Microsoft's download page, install it, "
        f"then start {APP_NAME} again.",
        ask=True,
    ):
        import webbrowser

        webbrowser.open(WEBVIEW2_PAGE)
    return False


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
    notices = app.state.services.notices
    notices.channels.append(
        lambda n: notify_desktop(*notices.on_screen(n), sound=notices.preferences.sound)
    )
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
    import onnxruntime

    if "CPUExecutionProvider" not in onnxruntime.get_available_providers():
        raise RuntimeError("The voice engine is missing")

    print("self-test passed")
    return 0


def saved_size(home: Path) -> dict[str, int]:
    """Linux: the window's size from last time. Many desktops there choose the place themselves."""
    try:
        was = json.loads((home / "window.json").read_text(encoding="utf-8"))
        width, height = int(was["width"]), int(was["height"])
    except (OSError, ValueError, KeyError, TypeError):
        return dict(WINDOW)
    return {"width": max(width, SMALLEST[0]), "height": max(height, SMALLEST[1])}


def remember_window(home: Path, window: Any) -> None:
    if sys.platform == "darwin":
        # macOS has its own form for size and place, which copes with a display that is gone.
        state = {"frame": str(window.native.stringWithSavedFrame())}
    else:
        state = {"width": window.width, "height": window.height}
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
    if sys.platform == "win32":
        prepare_windows()
    home = data_home()
    home.mkdir(parents=True, exist_ok=True)
    set_up_logging(home)
    port = pick_port()
    try:
        server, thread = start_engine(home, port)
    except Exception:
        logging.getLogger("helix").exception("Start-up failed")
        problem, where = f"{APP_NAME} could not start", f"Details are in {home / 'helix.log'}"
        if sys.platform == "win32" and not TESTING:
            tell_windows(f"{problem}.\n\n{where}")
        elif sys.platform != "win32":
            notify_desktop(problem, where)
        return 1
    if "--self-test" in sys.argv:
        return self_test(port)

    if sys.platform == "linux":
        prepare_linux_window()
    import webview

    if sys.platform == "win32" and not windows_can_draw():
        return 1
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.settings["ALLOW_DOWNLOADS"] = True
    mac = sys.platform == "darwin"
    if sys.platform == "win32":
        shape = window_shape(windows_room())
    else:
        shape = {**(dict(WINDOW) if mac else saved_size(home)), "min_size": SMALLEST}
    window = webview.create_window(
        APP_NAME,
        # "launch" asks the page to go back to where it was when the app was last open.
        f"http://127.0.0.1:{port}/?launch",
        **shape,
        background_color="#0b0e0d",
        text_select=True,
    )
    run = menu_runner(window, home)
    kept: list[Any] = []
    if mac:
        from mac_window import USER_AGENT, Corner, dress

        services = server.config.app.state.services  # type: ignore[attr-defined]

        def dressed() -> None:
            kept.append(dress(window, APP_NAME, run, home / "window.json"))
            kept.append(Corner(window.native, APP_NAME, run))
            watch_corner(services, kept[-1].show)

        window.events.before_show += dressed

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
        menu=linux_menu(run) if sys.platform == "linux" else [],
    )
    server.should_exit = True  # type: ignore[attr-defined]
    thread.join(timeout=8)
    if "--window-test" in sys.argv:
        said = shown[0] if shown else "the window never opened"
        print(f"window test: {said}")
        logging.getLogger("helix").info("window test: %s", said)
        if sys.platform == "win32" and notify_windows("Test", 'A "quoted" & <odd> message'):
            return 1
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
        "(document.querySelector('main')?.innerText || '').slice(0, 4000)))"
    )
    said = "the page stayed empty"
    try:
        for _ in range(60):
            time.sleep(0.5)
            window.run_js(ask)
            if any("AI space" in text for text in SEEN):
                said = "ok"
                break
    except Exception as exc:
        said = f"{type(exc).__name__}: {exc}"
    window.destroy()
    return said


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
