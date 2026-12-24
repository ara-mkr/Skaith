"""The app's menus, once, for every system. Each entry names a command for the interface."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    title: str
    # A command from web/lib/commands.ts, or "app:..." for something the desktop app does itself.
    command: str
    key: str = ""  # pressed with the command key, or control on Linux
    shift: bool = False


SEPARATOR = None
SETTINGS = Item("Settings…", "go:/settings", ",")

# "Edit" and "Window" hold only what the system provides, so each platform adds those itself.
MENUS: list[tuple[str, list[Item | None]]] = [
    (
        "File",
        [
            Item("New", "new", "n"),
            SEPARATOR,
            Item("New AI Space…", "new-space"),
            Item("New Strategy…", "new-strategy"),
            Item("New Conversation", "new-conversation"),
            SEPARATOR,
            Item("Edit a Copy of the Strategy…", "duplicate", "d"),
            SEPARATOR,
            Item("Print or Save as PDF…", "print", "p"),
        ],
    ),
    (
        "View",
        [
            Item("Show or Hide Sidebar", "sidebar", "\\"),
            Item("Show or Hide Inspector", "inspector", "i"),
            SEPARATOR,
            Item("Filter Table", "find", "f"),
            Item("Refresh Data", "refresh", "r"),
        ],
    ),
    (
        "Go",
        [
            Item("Desk", "go:/", "1"),
            Item("Trade", "go:/trade"),
            Item("Copilot", "go:/copilot", "2"),
            Item("Research", "go:/research", "3"),
            Item("Chart", "go:/chart", "4"),
            Item("Activity", "go:/activity", "5"),
            Item("Spaces", "go:/spaces"),
            SEPARATOR,
            Item("Back", "back", "["),
            Item("Forward", "forward", "]"),
            SEPARATOR,
            Item("Search or Ask…", "palette", "k"),
        ],
    ),
    (
        "Trading",
        [
            Item("Notifications", "notices"),
            SEPARATOR,
            Item("Stop All Trading…", "stop", ".", shift=True),
        ],
    ),
    (
        "Help",
        [
            Item("Keyboard Shortcuts", "shortcuts"),
            SEPARATOR,
            Item("Show Log File", "app:log"),
            Item("Show Data Folder", "app:data"),
            SEPARATOR,
            Item("Report a Problem…", "app:report"),
        ],
    ),
]
