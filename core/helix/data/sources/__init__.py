"""External market, news, filing, and macro data source adapters."""


class DataSourceConfigError(RuntimeError):
    """Raised when a data source adapter lacks required credentials or configuration."""


__all__ = ["DataSourceConfigError"]
