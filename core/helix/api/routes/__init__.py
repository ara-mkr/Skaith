"""HTTP endpoints. Importing a module here registers its routes on `router`."""

from helix.api.routes import (
    ai,
    broker,
    copilot,
    eye,
    jobs,
    live,
    market,
    missions,
    notifications,
    phone,
    research,
    settings,
    spaces,
)
from helix.api.routes.common import router, services
from helix.api.routes.passcode import require_passcode

__all__ = [
    "ai",
    "broker",
    "copilot",
    "eye",
    "jobs",
    "live",
    "market",
    "missions",
    "notifications",
    "phone",
    "require_passcode",
    "research",
    "router",
    "services",
    "settings",
    "spaces",
]
