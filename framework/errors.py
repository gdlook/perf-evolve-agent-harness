class ModuleLoadError(RuntimeError):
    """Raised when a module plugin cannot be loaded."""


class ToolDenied(RuntimeError):
    """Raised when a tool call is rejected by pre-execute policy."""
