import pytest

from dialect import guess_encoding


def test_utf8_bom() -> None:
    assert guess_encoding(b"\xef\xbb\xbfname\n") == "utf-8-sig"


def test_utf16_bom() -> None:
    assert guess_encoding(b"\xff\xfea\x00") == "utf-16"


def test_plain_utf8() -> None:
    assert guess_encoding("中文,值\n".encode("utf-8")) == "utf-8"


def test_gbk_fallback() -> None:
    """GBK 中文不是合法 UTF-8 序列, 所以能可靠地退回。"""
    assert guess_encoding("中文,值\n".encode("gbk")) == "gbk"


def test_ascii_is_utf8() -> None:
    assert guess_encoding(b"plain,ascii\n") == "utf-8"


def test_empty_bytes() -> None:
    assert guess_encoding(b"") == "utf-8"


def test_bom_wins_over_content() -> None:
    payload = b"\xef\xbb\xbf" + "中文".encode("utf-8")
    assert guess_encoding(payload) == "utf-8-sig"


def test_utf8_content_not_mistaken_for_gbk() -> None:
    """UTF-8 优先的直接理由: 反过来先用 GBK 会解出乱码且不报错。"""
    raw = "对账,金额\n".encode("utf-8")
    assert guess_encoding(raw) == "utf-8"
    assert raw.decode("gbk", errors="replace") != "对账,金额\n"
