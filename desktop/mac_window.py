"""What the Mac window adds to a plain web view: a menu bar and a title bar shared with the page."""

from __future__ import annotations

import contextlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import AppKit
import objc
from menus import MENUS, SETTINGS, Item
from PyObjCTools import AppHelper

# The page looks for this name before it leaves room for the window's own buttons.
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) SkaithMac"
)
FULL_SIZE_CONTENT = 1 << 15
COMMAND, SHIFT, OPTION = (
    AppKit.NSEventModifierFlagCommand,
    AppKit.NSEventModifierFlagShift,
    AppKit.NSEventModifierFlagOption,
)


class MenuTarget(AppKit.NSObject):  # type: ignore[misc]
    """Receives every menu entry of ours; the entry carries the name of its command."""

    def initWithRun_(self, run: Callable[[str], None]) -> Any:  # noqa: N802
        self = objc.super(MenuTarget, self).init()
        self.run = run
        return self

    def choose_(self, sender: Any) -> None:
        self.run(str(sender.representedObject()))


def _submenu(bar: Any, title: str) -> Any:
    menu = AppKit.NSMenu.alloc().initWithTitle_(title)
    holder = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
    holder.setSubmenu_(menu)
    bar.addItem_(holder)
    return menu


def _system(menu: Any, title: str, action: str, key: str = "", flags: int = COMMAND) -> None:
    """An entry macOS carries out itself, through whatever has the keyboard."""
    menu.addItemWithTitle_action_keyEquivalent_(title, action, key).setKeyEquivalentModifierMask_(
        flags
    )


def build_menu(app_name: str, run: Callable[[str], None]) -> tuple[Any, Any]:
    """The menu bar and the object its entries call, which must be kept alive with it."""
    target = MenuTarget.alloc().initWithRun_(run)
    bar = AppKit.NSMenu.alloc().init()

    def ours(menu: Any, entries: list[Item | None]) -> None:
        for entry in entries:
            if entry is None:
                menu.addItem_(AppKit.NSMenuItem.separatorItem())
                continue
            item = menu.addItemWithTitle_action_keyEquivalent_(entry.title, "choose:", entry.key)
            item.setKeyEquivalentModifierMask_(COMMAND | (SHIFT if entry.shift else 0))
            item.setTarget_(target)
            item.setRepresentedObject_(entry.command)

    app = _submenu(bar, app_name)
    _system(app, f"About {app_name}", "orderFrontStandardAboutPanel:")
    ours(app, [None, SETTINGS, None])
    services = _submenu(app, "Services")
    AppKit.NSApplication.sharedApplication().setServicesMenu_(services)
    ours(app, [None])
    _system(app, f"Hide {app_name}", "hide:", "h")
    _system(app, "Hide Others", "hideOtherApplications:", "h", COMMAND | OPTION)
    _system(app, "Show All", "unhideAllApplications:")
    ours(app, [None])
    _system(app, f"Quit {app_name}", "terminate:", "q")

    # macOS adds "Enter Full Screen" to View, and its own entries to Edit, by itself.
    for title, entries in MENUS:
        if title == "Help":
            window = _submenu(bar, "Window")
            _system(window, "Minimize", "performMiniaturize:", "m")
            _system(window, "Zoom", "performZoom:")
            AppKit.NSApplication.sharedApplication().setWindowsMenu_(window)
        menu = _submenu(bar, title)
        ours(menu, entries)
        if title == "File":
            ours(menu, [None])
            _system(menu, "Close Window", "performClose:", "w")
            edit = _submenu(bar, "Edit")
            _system(edit, "Undo", "undo:", "z")
            _system(edit, "Redo", "redo:", "z", COMMAND | SHIFT)
            ours(edit, [None])
            _system(edit, "Cut", "cut:", "x")
            _system(edit, "Copy", "copy:", "c")
            _system(edit, "Paste", "paste:", "v")
            _system(edit, "Select All", "selectAll:", "a")
        elif title == "Help":
            AppKit.NSApplication.sharedApplication().setHelpMenu_(menu)
    return bar, target


class TitleBar(AppKit.NSObject):  # type: ignore[misc]
    """Lets the page's toolbar be the title bar.

    The web view covers the whole window and gets every click, which keeps the toolbar's buttons
    working but means macOS no longer moves or zooms the window. The page says when an empty part
    of the toolbar was pressed, and this hands the press back to macOS.
    """

    def initWithWindow_web_page_(  # noqa: N802
        self, window: Any, web: Any, page: Callable[[str], None]
    ) -> Any:
        self = objc.super(TitleBar, self).init()
        self.window = window
        self.web = web
        self.page = page
        self.press = None

        def remember(event: Any) -> Any:
            self.press = event
            return event

        self.monitor = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            AppKit.NSEventMaskLeftMouseDown, remember
        )
        return self

    def install(self) -> None:
        window = self.window
        window.setStyleMask_(window.styleMask() | FULL_SIZE_CONTENT)
        window.setTitlebarAppearsTransparent_(True)
        # pywebview paints the bar grey, which would cover the page.
        painted = window.contentView().superview().subviews().lastObject()
        painted.setBackgroundColor_(AppKit.NSColor.clearColor())
        window.setTitleVisibility_(AppKit.NSWindowTitleHidden)
        # An empty toolbar only makes the bar taller, so the window's buttons sit level with ours.
        window.setToolbar_(AppKit.NSToolbar.alloc().initWithIdentifier_("skaith"))
        window.setToolbarStyle_(AppKit.NSWindowToolbarStyleUnifiedCompact)
        centre = AppKit.NSNotificationCenter.defaultCenter()
        for name, action in (
            (AppKit.NSWindowWillEnterFullScreenNotification, "enter:"),
            (AppKit.NSWindowWillExitFullScreenNotification, "leave:"),
        ):
            centre.addObserver_selector_name_object_(self, action, name, window)
        controller = self.web.configuration().userContentController()
        controller.addScriptMessageHandler_name_(self, "skaith")

    def enter_(self, _note: Any) -> None:
        # In full screen the empty toolbar would cover the page, and there are no buttons to clear.
        self.window.toolbar().setVisible_(False)
        self.page("full")

    def leave_(self, _note: Any) -> None:
        self.window.toolbar().setVisible_(True)
        self.page("mac")

    def userContentController_didReceiveScriptMessage_(  # noqa: N802
        self, _controller: Any, message: Any
    ) -> None:
        if message.body() == "drag" and self.press is not None:
            self.window.performWindowDragWithEvent_(self.press)
        elif message.body() == "double-click":
            # Follow the choice in System Settings, Desktop & Dock.
            wish = AppKit.NSUserDefaults.standardUserDefaults().stringForKey_(
                "AppleActionOnDoubleClick"
            )
            if wish == "Minimize":
                self.window.performMiniaturize_(None)
            elif wish != "None":
                self.window.performZoom_(None)


class Corner:
    """The badge on the Dock icon, and an optional item in the menu bar."""

    def __init__(self, window: Any, app_name: str, run: Callable[[str], None]) -> None:
        self.item: Any = None

        def front(command: str) -> None:
            AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
            window.makeKeyAndOrderFront_(None)
            if command:
                run(command)

        self.target = MenuTarget.alloc().initWithRun_(front)
        self.menu = AppKit.NSMenu.alloc().init()
        # Stopping only opens the question, as it does everywhere else.
        for title, command in ((f"Open {app_name}", ""), ("Stop All Trading…", "stop")):
            entry = self.menu.addItemWithTitle_action_keyEquivalent_(title, "choose:", "")
            entry.setTarget_(self.target)
            entry.setRepresentedObject_(command)

    def show(self, badge: str, text: str | None) -> None:
        """Safe to call from any thread."""
        AppHelper.callAfter(self._show, badge, text)

    def _show(self, badge: str, text: str | None) -> None:
        AppKit.NSApplication.sharedApplication().dockTile().setBadgeLabel_(badge or None)
        bar = AppKit.NSStatusBar.systemStatusBar()
        if text is None:
            if self.item is not None:
                bar.removeStatusItem_(self.item)
                self.item = None
            return
        if self.item is None:
            self.item = bar.statusItemWithLength_(AppKit.NSVariableStatusItemLength)
            self.item.setMenu_(self.menu)
        self.item.button().setTitle_(text)


def dress(window: Any, app_name: str, run: Callable[[str], None], saved: Path) -> list[Any]:
    """Give a pywebview window its title bar, menus and last position, from `before_show`.

    macOS keeps no reference of its own to the result, so hold on to it while the window is open.
    """
    from webview.platforms.cocoa import BrowserView

    native, web = window.native, BrowserView.instances[window.uid].webview
    bar = TitleBar.alloc().initWithWindow_web_page_(native, web, lambda s: run(f"window:{s}"))
    bar.install()
    # On the first launch there is no file, and a damaged one is no reason not to open.
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        native.setFrameFromString_(json.loads(saved.read_text(encoding="utf-8"))["frame"])
    menu, target = build_menu(app_name, run)
    # pywebview puts up its own short menu just before the app starts, so ours goes in after.
    AppHelper.callAfter(AppKit.NSApplication.sharedApplication().setMainMenu_, menu)
    return [bar, menu, target]
