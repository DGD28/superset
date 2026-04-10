"""Main agent orchestrator for multifamily rent scraping."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from .extractor import extract_property_data
from .models import PropertyData, RentSurvey
from .scraper import clean_html, extract_json_ld, fetch_page

logger = logging.getLogger(__name__)


def scrape_property(url: str, model: str = "claude-sonnet-4-20250514") -> PropertyData:
    """Scrape a single property URL and extract structured rent data.

    Args:
        url: The property website URL.
        model: Claude model to use for extraction.

    Returns:
        PropertyData with extracted information.
    """
    # Step 1: Fetch the page
    raw_html = fetch_page(url)
    if not raw_html:
        return PropertyData(url=url, scrape_error="Failed to fetch page")

    # Step 2: Extract any structured data (JSON-LD)
    json_ld = extract_json_ld(raw_html)
    if json_ld:
        logger.info("Found %d JSON-LD blocks on %s", len(json_ld), url)

    # Step 3: Clean HTML for LLM processing
    cleaned = clean_html(raw_html)
    if len(cleaned.strip()) < 100:
        return PropertyData(
            url=url, scrape_error="Page content too short — may require JavaScript"
        )

    # Step 4: Extract structured data via Claude
    property_data = extract_property_data(
        cleaned_text=cleaned,
        url=url,
        json_ld=json_ld if json_ld else None,
        model=model,
    )

    return property_data


def run_rent_survey(
    subject_url: str,
    comparable_urls: list[str],
    model: str = "claude-sonnet-4-20250514",
    max_workers: int = 3,
) -> RentSurvey:
    """Run a full rent survey across the subject and comparable properties.

    Scrapes all properties concurrently (up to max_workers at a time)
    and compiles results into a RentSurvey.

    Args:
        subject_url: URL of the subject property.
        comparable_urls: URLs of comparable properties.
        model: Claude model to use for extraction.
        max_workers: Maximum concurrent scraping threads.

    Returns:
        RentSurvey with all property data compiled.
    """
    all_urls = [subject_url] + comparable_urls
    results: dict[str, PropertyData] = {}

    logger.info(
        "Starting rent survey: 1 subject + %d comparables", len(comparable_urls)
    )

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_url = {
            executor.submit(scrape_property, url, model): url for url in all_urls
        }

        for future in as_completed(future_to_url):
            url = future_to_url[future]
            try:
                data = future.result()
                results[url] = data
                if data.scrape_error:
                    logger.warning("Error for %s: %s", url, data.scrape_error)
                else:
                    logger.info(
                        "Scraped %s: %s — %d floor plans, %d specials",
                        url,
                        data.name or "Unknown",
                        len(data.unit_types),
                        len(data.specials),
                    )
            except Exception as exc:
                logger.error("Unexpected error for %s: %s", url, exc)
                results[url] = PropertyData(url=url, scrape_error=str(exc))

    survey = RentSurvey(
        subject_property=results.get(subject_url),
        comparables=[results[u] for u in comparable_urls if u in results],
    )

    return survey
