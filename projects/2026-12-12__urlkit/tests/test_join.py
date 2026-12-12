import pytest

from urlkit import join_path, same_origin


def test_join_without_trailing_slash() -> None:
    """这正是 urljoin 会出错的地方: base 没有尾斜杠, 最后一段被当成文件名。"""
    assert join_path("https://t.com/api/v1", "users") == "https://t.com/api/v1/users"


def test_join_with_trailing_slash_gives_same_result() -> None:
    assert join_path("https://t.com/api/v1/", "users") == join_path("https://t.com/api/v1", "users")


def test_join_handles_slashes_in_segments() -> None:
    assert join_path("https://t.com/api", "/users/", "42") == "https://t.com/api/users/42"


def test_join_root() -> None:
    assert join_path("https://t.com", "a") == "https://t.com/a"


def test_join_keeps_query_and_fragment() -> None:
    assert join_path("https://t.com/x?q=1#top", "y") == "https://t.com/x/y?q=1#top"


def test_join_ignores_empty_segments() -> None:
    assert join_path("https://t.com", "", "a") == "https://t.com/a"


def test_join_no_segments_returns_same_path() -> None:
    assert join_path("https://t.com/a/b") == "https://t.com/a/b"


def test_urljoin_contrast() -> None:
    """留一条对照: 标准库的 urljoin 在这里会丢路径。"""
    from urllib.parse import urljoin

    assert urljoin("https://t.com/api/v1", "users") == "https://t.com/api/users"


@pytest.mark.parametrize(
    "left,right,expected",
    [
        ("https://a.com/x", "https://a.com/y", True),
        ("https://a.com", "https://a.com:443/y", True),
        ("http://a.com", "http://a.com:80", True),
        ("https://a.com", "http://a.com", False),
        ("https://a.com", "https://b.com", False),
        ("https://a.com:8443", "https://a.com", False),
    ],
)
def test_same_origin(left: str, right: str, expected: bool) -> None:
    assert same_origin(left, right) is expected
