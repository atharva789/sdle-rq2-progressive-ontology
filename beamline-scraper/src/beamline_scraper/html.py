"""Convert raw HTML into structured, immutable PageContent."""

from __future__ import annotations

import html
import re

from selectolax.parser import HTMLParser, Node

from beamline_scraper.models import HtmlTable, PageCell, PageContent, PageLink

_SUP_RE = re.compile(r"<sup[^>]*>(.*?)</sup>", flags=re.IGNORECASE | re.DOTALL)
_BR_RE = re.compile(r"<br\s*/?>", flags=re.IGNORECASE)
_BLOCK_END_RE = re.compile(r"</(?:p|li|div|tr)>", flags=re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_SPACES_RE = re.compile(r"[ \t]+")
_STRIP_SELECTORS = ("script", "style", "nav", "header", "footer")


def _clean_node_text(node: Node | None) -> str:
    if node is None:
        return ""
    raw = node.html or ""
    raw = _SUP_RE.sub(lambda m: "^" + _TAG_RE.sub("", m.group(1)).strip(), raw)
    raw = _BR_RE.sub("\n", raw)
    raw = _BLOCK_END_RE.sub("\n", raw)
    text = _TAG_RE.sub(" ", raw)
    text = html.unescape(text).replace("\xa0", " ")
    lines = [_SPACES_RE.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _strip_chrome(root: Node) -> None:
    for selector in _STRIP_SELECTORS:
        for node in root.css(selector):
            node.decompose()


def _extract_tables(root: Node) -> tuple[HtmlTable, ...]:
    tables: list[HtmlTable] = []
    for tbl in root.css("table"):
        tr_nodes = tbl.css("tr")
        if not tr_nodes:
            continue
        headers = tuple(_clean_node_text(c) for c in tr_nodes[0].css("th, td"))
        rows: list[tuple[str, ...]] = []
        row_links: list[tuple[str, ...]] = []
        for tr in tr_nodes[1:]:
            cells = tr.css("th, td")
            rows.append(tuple(_clean_node_text(c) for c in cells))
            hrefs = [
                a.attributes["href"]
                for c in cells
                for a in c.css("a")
                if a.attributes.get("href")
            ]
            row_links.append(tuple(hrefs))
        tables.append(HtmlTable(headers=headers, rows=tuple(rows), row_links=tuple(row_links)))
    return tuple(tables)


def _extract_cells(root: Node) -> tuple[PageCell, ...]:
    cells: list[PageCell] = []
    idx = 0
    for tbl in root.css("table"):
        for tr in tbl.css("tr"):
            cols = tr.css("th, td")
            if len(cols) != 2:
                continue
            label, value = _clean_node_text(cols[0]), _clean_node_text(cols[1])
            if label or value:
                cells.append(PageCell(index=idx, label=label, value=value))
                idx += 1
    for dl in root.css("dl"):
        for dt, dd in zip(dl.css("dt"), dl.css("dd")):
            label, value = _clean_node_text(dt), _clean_node_text(dd)
            if label or value:
                cells.append(PageCell(index=idx, label=label, value=value))
                idx += 1
    return tuple(cells)


def _extract_links(root: Node) -> tuple[PageLink, ...]:
    links: list[PageLink] = []
    for a in root.css("a, area"):
        href = (a.attributes.get("href") or "").strip()
        if href:
            links.append(PageLink(text=_clean_node_text(a), href=href))
    return tuple(links)


def parse_html(raw_html: str, final_url: str) -> PageContent:
    """Parse raw HTML into PageContent using <main> only."""
    doc = HTMLParser(raw_html)
    root = doc.css_first("main") or doc.body or doc.root
    if root is None:
        return PageContent(final_url=final_url, h1="")
    _strip_chrome(root)
    h1 = _clean_node_text(root.css_first("h1"))
    headings = tuple(
        txt for node in root.css("h1, h2, h3, h4") if (txt := _clean_node_text(node))
    )
    return PageContent(
        final_url=final_url,
        h1=h1,
        headings=headings,
        cells=_extract_cells(root),
        tables=_extract_tables(root),
        links=_extract_links(root),
    )
