"""Web scraping module for fetching property website content."""

from __future__ import annotations

import logging
import time
from typing import Optional

import requests
from bs4 import BeautifulSoup, Comment

logger = logging.getLogger(__name__)

# Realistic browser headers to avoid blocks
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

# Tags that don't contain useful rent information
STRIP_TAGS = [
    "script",
    "style",
    "noscript",
    "svg",
    "img",
    "video",
    "audio",
    "iframe",
    "canvas",
    "map",
    "source",
    "picture",
    "link",
    "meta",
]


def fetch_page(
    url: str,
    timeout: int = 30,
    retries: int = 2,
    delay: float = 1.0,
    headers: Optional[dict[str, str]] = None,
) -> Optional[str]:
    """Fetch a web page and return the raw HTML.

    Args:
        url: The URL to fetch.
        timeout: Request timeout in seconds.
        retries: Number of retry attempts on failure.
        delay: Delay between retries in seconds.
        headers: Optional custom headers.

    Returns:
        Raw HTML string or None if the fetch failed.
    """
    req_headers = {**DEFAULT_HEADERS, **(headers or {})}

    for attempt in range(retries + 1):
        try:
            logger.info("Fetching %s (attempt %d)", url, attempt + 1)
            response = requests.get(
                url, headers=req_headers, timeout=timeout, allow_redirects=True
            )
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            logger.warning("Fetch failed for %s: %s", url, exc)
            if attempt < retries:
                time.sleep(delay * (attempt + 1))

    return None


def clean_html(raw_html: str, max_length: int = 80_000) -> str:
    """Clean HTML to extract text-relevant content for LLM processing.

    Strips scripts, styles, images, and other non-text elements.
    Preserves structural elements (tables, lists, headings) that
    contain rent/pricing information.

    Args:
        raw_html: Raw HTML string.
        max_length: Maximum character length for the cleaned output.

    Returns:
        Cleaned text content with structural hints preserved.
    """
    soup = BeautifulSoup(raw_html, "html.parser")

    # Remove non-content tags
    for tag_name in STRIP_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    # Remove HTML comments
    for comment in soup.find_all(string=lambda t: isinstance(t, Comment)):
        comment.extract()

    # Remove hidden elements
    for tag in soup.find_all(attrs={"style": True}):
        style = tag.get("style", "")
        if "display:none" in style.replace(" ", "") or "display: none" in style:
            tag.decompose()

    # Extract structured content preserving layout hints
    lines: list[str] = []
    _extract_text_with_structure(soup, lines)

    # Deduplicate consecutive blank lines
    result: list[str] = []
    prev_blank = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if not prev_blank:
                result.append("")
            prev_blank = True
        else:
            result.append(stripped)
            prev_blank = False

    text = "\n".join(result).strip()

    # Truncate if needed
    if len(text) > max_length:
        text = text[:max_length] + "\n\n[Content truncated due to length]"

    return text


def _extract_text_with_structure(
    element: BeautifulSoup, lines: list[str], depth: int = 0
) -> None:
    """Recursively extract text while preserving structural hints."""
    from bs4 import NavigableString, Tag

    if isinstance(element, NavigableString):
        text = element.strip()
        if text:
            lines.append(text)
        return

    if not isinstance(element, Tag):
        return

    tag_name = element.name

    # Add structural markers for important elements
    if tag_name in ("h1", "h2", "h3", "h4", "h5", "h6"):
        lines.append("")
        text = element.get_text(separator=" ", strip=True)
        if text:
            lines.append(f"[{tag_name.upper()}] {text}")
        lines.append("")
        return

    if tag_name == "table":
        _extract_table(element, lines)
        return

    if tag_name == "li":
        text = element.get_text(separator=" ", strip=True)
        if text:
            lines.append(f"  • {text}")
        return

    if tag_name in ("ul", "ol"):
        lines.append("")
        for child in element.children:
            _extract_text_with_structure(child, lines, depth + 1)
        lines.append("")
        return

    if tag_name in ("br",):
        lines.append("")
        return

    if tag_name in ("div", "section", "article", "p"):
        for child in element.children:
            _extract_text_with_structure(child, lines, depth + 1)
        lines.append("")
        return

    # Default: recurse into children
    for child in element.children:
        _extract_text_with_structure(child, lines, depth + 1)


def _extract_table(table: BeautifulSoup, lines: list[str]) -> None:
    """Extract table content in a readable format."""
    lines.append("")
    lines.append("[TABLE]")

    for row in table.find_all("tr"):
        cells = []
        for cell in row.find_all(["th", "td"]):
            text = cell.get_text(separator=" ", strip=True)
            cells.append(text)
        if any(cells):
            lines.append(" | ".join(cells))

    lines.append("[/TABLE]")
    lines.append("")


def extract_json_ld(raw_html: str) -> list[dict]:
    """Extract JSON-LD structured data from HTML.

    Many apartment websites include schema.org ApartmentComplex
    or similar structured data that contains rent information.
    """
    import json

    soup = BeautifulSoup(raw_html, "html.parser")
    results = []

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, list):
                results.extend(data)
            else:
                results.append(data)
        except (json.JSONDecodeError, TypeError):
            continue

    return results
