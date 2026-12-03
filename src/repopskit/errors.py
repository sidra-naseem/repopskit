"""Typed errors raised by RepOpsKit so callers never need bare excepts."""


class RepOpsKitError(Exception):
    """Base class for all RepOpsKit errors."""


class ConfigError(RepOpsKitError):
    """repopskit.yml is missing, unreadable or invalid."""


class DryRunError(RepOpsKitError):
    """A write was attempted while mode == dry-run."""
