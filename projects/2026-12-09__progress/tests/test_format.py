import pytest

from progress import format_eta, render_bar


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (0, "0s"),
        (45, "45s"),
        (90, "1m30s"),
        (599, "9m59s"),
        (600, "10m"),
        (1800, "30m"),
        (3540, "59m"),
    ],
)
def test_format_under_one_hour(seconds: int, expected: str) -> None:
    assert format_eta(seconds) == expected


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (3600, "1h"),
        (5400, "1h30m"),
        (7200, "2h"),
        (10000, "2h45m"),      # 166.7 分钟 -> 取整到 165
    ],
)
def test_format_above_one_hour_rounds_to_five_minutes(seconds: int, expected: str) -> None:
    assert format_eta(seconds) == expected


def test_unknown_eta_shows_question_mark() -> None:
    assert format_eta(None) == "?"


def test_negative_eta_rejected() -> None:
    with pytest.raises(ValueError):
        format_eta(-1)


def test_bar_full_and_empty() -> None:
    assert render_bar(0, 10, width=5) == "[-----]"
    assert render_bar(10, 10, width=5) == "[#####]"
    assert render_bar(5, 10, width=4) == "[##--]"


def test_bar_clamps_over_completion() -> None:
    assert render_bar(20, 10, width=4) == "[####]"


def test_bar_zero_total() -> None:
    assert render_bar(0, 0, width=4) == "[----]"


def test_bar_has_requested_width() -> None:
    for width in (1, 7, 20):
        assert len(render_bar(3, 10, width=width)) == width + 2


def test_bar_validation() -> None:
    with pytest.raises(ValueError):
        render_bar(0, 10, width=0)
    with pytest.raises(ValueError):
        render_bar(0, -5)
