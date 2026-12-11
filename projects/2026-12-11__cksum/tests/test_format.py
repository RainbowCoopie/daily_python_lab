import pytest

from cksum import DIGEST_LEN, ManifestError, format_line, parse_line

HEX = "a" * DIGEST_LEN


def test_text_mode_has_two_spaces() -> None:
    line = format_line(HEX, "data.csv")
    assert line == HEX + "  data.csv"
    # 下标 64 是分隔空格, 65 是模式字符(文本模式下它本身也是空格)
    assert line[DIGEST_LEN] == " "
    assert line[DIGEST_LEN + 1] == " "


def test_binary_mode_uses_asterisk() -> None:
    assert format_line(HEX, "data.csv", binary=True) == HEX + " *data.csv"


def test_parse_text_line() -> None:
    entry = parse_line(HEX + "  data.csv")
    assert entry.digest == HEX
    assert entry.path == "data.csv"
    assert entry.binary is False


def test_parse_binary_line() -> None:
    entry = parse_line(HEX + " *data.csv")
    assert entry.binary is True


def test_path_with_leading_space_survives() -> None:
    """用 split() 解析会把文件名开头的空格吃掉, 所以必须按固定位置切。"""
    entry = parse_line(format_line(HEX, " leading.txt"))
    assert entry.path == " leading.txt"


def test_backslash_path_gets_escape_prefix() -> None:
    """Windows 路径全是反斜杠, 这一行会以反斜杠开头 —— 真实事故就出在这里。"""
    line = format_line(HEX, r"C:\dir\a.txt")
    assert line.startswith("\\")
    assert "\\\\" in line


def test_roundtrip_backslash_path() -> None:
    original = r"C:\dir\a.txt"
    assert parse_line(format_line(HEX, original)).path == original


def test_newline_in_path_is_escaped() -> None:
    line = format_line(HEX, "a\nb.txt")
    assert "\\n" in line
    assert parse_line(line).path == "a\nb.txt"


def test_plain_path_has_no_prefix() -> None:
    assert not format_line(HEX, "plain.txt").startswith("\\")


def test_uppercase_digest_normalised() -> None:
    entry = parse_line("A" * DIGEST_LEN + "  f.txt")
    assert entry.digest == "a" * DIGEST_LEN


@pytest.mark.parametrize(
    "line",
    ["too short", "z" * DIGEST_LEN + "  f.txt", HEX + "Xf.txt", ""],
)
def test_invalid_lines_rejected(line: str) -> None:
    with pytest.raises(ManifestError):
        parse_line(line)


def test_format_rejects_bad_digest() -> None:
    with pytest.raises(ManifestError):
        format_line("abc", "f.txt")
