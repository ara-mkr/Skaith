"""HTTP endpoints. Importing a module here registers its routes on `router`."""

from helix.api.routes import (
    ai,
    copilot,
    jobs,
    live,
    market,
    missions,
    notifications,
    research,
    settings,
    spaces,
)
from helix.api.routes.common import router, services
from helix.api.routes.passcode import require_passcode

__all__ = [
    "ai",
    "copilot",
    "jobs",
    "live",
    "market",
    "missions",
    "notifications",
    "require_passcode",
    "research",
    "router",
    "services",
    "settings",
    "spaces",
]
