"""
Unit tests for the branch version auto-increment logic.
Run with: pytest tests/test_bitbucket.py -v
"""
import pytest
from app.integrations.bitbucket import increment_minor_version


@pytest.mark.parametrize("input_branch, expected", [
    ("release/v.1.1.0", "release/v.1.2.0"),
    ("release/v.1.9.0", "release/v.1.10.0"),   # minor rollover edge case
    ("release/v.2.0.0", "release/v.2.1.0"),
    ("release/v.0.9.9", "release/v.0.10.0"),   # patch is ignored, minor increments
    ("release/v.10.20.30", "release/v.10.21.0"),
    ("release/v.1.122.0", "release/v.1.123.0"), # real-world high number
])
def test_increment_minor_version(input_branch: str, expected: str) -> None:
    assert increment_minor_version(input_branch) == expected


def test_increment_minor_version_invalid_input() -> None:
    """Unrecognised branch names fall back to the default."""
    assert increment_minor_version("main") == "release/v.1.1.0"
    assert increment_minor_version("feature/foo") == "release/v.1.1.0"
    assert increment_minor_version("") == "release/v.1.1.0"
    # Old format without dot should also fall back
    assert increment_minor_version("release/v1.1.0") == "release/v.1.1.0"
