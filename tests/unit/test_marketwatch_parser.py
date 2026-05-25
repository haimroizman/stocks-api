from pathlib import Path

from stocks_api.services.marketwatch import parse_performance_table

FIXTURE_HTML = (Path(__file__).parent.parent / "fixtures" / "marketwatch_aapl.html").read_text(
    encoding="utf-8"
)


def test_parse_performance_returns_non_empty_dict() -> None:
    result = parse_performance_table(FIXTURE_HTML)
    assert isinstance(result, dict)
    assert len(result) > 0


def test_parse_performance_keys_look_like_time_periods() -> None:
    result = parse_performance_table(FIXTURE_HTML)
    # At least one of the expected MarketWatch period labels should be present.
    expected_labels = {"5 Day", "1 Month", "3 Month", "YTD", "1 Year"}
    assert expected_labels & set(result.keys()), (
        f"None of {expected_labels} present in {list(result.keys())}"
    )


def test_parse_performance_values_look_like_percentages() -> None:
    result = parse_performance_table(FIXTURE_HTML)
    for value in result.values():
        assert "%" in value, f"Expected '%' in value, got {value!r}"


def test_parse_performance_on_blocked_page_returns_empty_dict() -> None:
    blocked_html = "<html><body>Access denied (Akamai challenge)</body></html>"
    assert parse_performance_table(blocked_html) == {}
