"""Alternative process colors for the three S13 reader requirements."""

from ..data.catalog import TREATMENTS


def palette(profile_id: str) -> dict[str, str]:
    """Return an isolated alternative palette for an existing print profile."""
    if not isinstance(profile_id, str) or profile_id not in TREATMENTS:
        raise ValueError("Unknown print profile")
    return TREATMENTS[profile_id]["alternative"].copy()
