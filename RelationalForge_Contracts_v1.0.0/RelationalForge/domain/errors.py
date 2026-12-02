"""Errors shared by application use cases."""

class DomainOperationError(ValueError):
    """A requested operation violates a supported domain rule."""
