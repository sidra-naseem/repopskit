"""Typed errors raised by RepOpsKit so callers never need bare excepts."""


class RepOpsKitError(Exception):
    """Base class for all RepOpsKit errors."""


class ConfigError(RepOpsKitError):
    """repopskit.yml is missing, unreadable or invalid."""


class DryRunError(RepOpsKitError):
    """A write was attempted while mode == dry-run."""


class GitHubError(RepOpsKitError):
    """A GitHub API call failed."""


class NotFoundError(GitHubError):
    """GitHub answered 404."""


class RateLimitError(GitHubError):
    """Rate limit exhausted and the reset is too far away to wait for."""


class LLMError(RepOpsKitError):
    """An LLM call failed (network, budget or provider error)."""


class VersionError(RepOpsKitError):
    """A version string is not MAJOR.MINOR.PATCH."""


class PyPIError(RepOpsKitError):
    """A PyPI call failed or returned an unusable body."""


class OsvError(RepOpsKitError):
    """An OSV call failed or returned an unusable body."""


class MLError(RepOpsKitError):
    """The ML layer cannot proceed (e.g. one training class, too little data)."""


class FrictionError(RepOpsKitError):
    """Friction or traffic input could not be loaded."""
