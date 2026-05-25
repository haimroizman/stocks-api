"""MarketWatch performance scraper: pure HTML parser + (later) fetch chain."""

from bs4 import BeautifulSoup, Tag


def parse_performance_table(html: str) -> dict[str, str]:
    """Extract the PERFORMANCE table from a MarketWatch stock page.

    Returns a `{label: value}` dict like `{"5 Day": "-1.23%", "1 Month": "+4.50%"}`.
    Returns an empty dict when the expected structure is absent (likely a blocked /
    challenged response, or a page format change).
    """
    soup = BeautifulSoup(html, "html.parser")

    # Locate the performance section. MarketWatch wraps it in a div with
    # 'performance' in its class. Fall back to searching for the heading text.
    perf_container = soup.find(
        "div", class_=lambda c: c is not None and "performance" in c.lower()
    )
    if perf_container is None:
        heading = soup.find(
            lambda tag: tag.name in ("h2", "h3", "header")
            and tag.get_text(strip=True).lower() == "performance"
        )
        if heading is None:
            return {}
        perf_container = heading.find_parent(["div", "section"])
        if perf_container is None:
            return {}

    table = perf_container.find("table") if isinstance(perf_container, Tag) else None
    if not isinstance(table, Tag):
        return {}

    result: dict[str, str] = {}
    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) < 2:
            continue
        label = cells[0].get_text(strip=True)
        value = cells[-1].get_text(strip=True)
        if label and value:
            result[label] = value
    return result
