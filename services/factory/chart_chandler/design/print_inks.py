"""Alternative process colors for the three S13 reader requirements."""

# Keep separate swatches for each role, including white roads in monochrome.
# The route value is darker than the land for every family.
_PALETTES = {
    "atlas-survey-v1": dict(paper="#F7F9FF", ink="#182547", water="#80BDDF", land="#EBEFF7",
                            route="#94194B", road="#FFFDFA", stream="#18648C",
                            contour="#9F93AB", woodland="#C9DFDB"),
    "atlas-heath-v1": dict(paper="#FBF8E8", ink="#272418", water="#93CCE2", land="#F8F1D5",
                           route="#8B260E", road="#FFFDFA", stream="#155B89",
                           contour="#B59472", woodland="#92AF78"),
    "atlas-ink-v1": dict(paper="#FAFAFA", ink="#101010", water="#9E9E9E", land="#F0F0F0",
                         route="#262626", road="#FFFFFF", stream="#626262",
                         contour="#ABABAB", woodland="#CECECE"),
}


def palette(profile_id: str) -> dict[str, str]:
    """Return an isolated alternative palette for an existing print profile."""
    if not isinstance(profile_id, str) or profile_id not in _PALETTES:
        raise ValueError("Unknown print profile")
    return _PALETTES[profile_id].copy()
