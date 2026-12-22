"""The face finder behind head tracking: refuses nonsense, and is quiet where it can't look."""

import pytest

from fruitylang.studio import face


@pytest.mark.parametrize(
    ("grey", "wide"), [(b"", 160), (bytes(100), 16), (bytes(160 * 120 + 1), 160), (bytes(160), 160)]
)
def test_a_wrong_picture_is_refused(grey: bytes, wide: int) -> None:
    with pytest.raises(ValueError, match="grey picture"):
        face.find(grey, wide)


def test_no_finder_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> None:
        raise RuntimeError("this Windows has no face finder")

    monkeypatch.setattr(face, "_able", None)
    monkeypatch.setattr(face, "_finder", None)
    monkeypatch.setattr(face, "_Finder", broken)
    assert face.find(bytes(160 * 120), 160) == {"able": False, "faces": []}


def test_an_empty_picture_has_no_faces() -> None:
    assert face.find(bytes(160 * 120), 160)["faces"] == []
