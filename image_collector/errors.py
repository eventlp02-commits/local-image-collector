class CollectorError(Exception):
    """Base error for expected collector failures."""


class BlockedAccess(CollectorError):
    """The site requires user action or refuses automated access."""


class InvalidImage(CollectorError):
    """The response was not a valid supported image."""
