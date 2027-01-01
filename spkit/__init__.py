"""muOS SP Kit core package."""

VERSION = "1.1.3"  # the package and its updater read it here

from spkit.profiles import PROFILES, Profile, profile_for, viewport, write_tsv

__all__ = [
    "PROFILES",
    "Profile",
    "VERSION",
    "profile_for",
    "viewport",
    "write_tsv",
]
