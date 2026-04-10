"""Claude-powered extraction of structured rent data from property websites."""

from __future__ import annotations

import json
import logging
from typing import Any

import anthropic

from .models import FeeInfo, PropertyData, Special, UnitType

logger = logging.getLogger(__name__)

EXTRACTION_PROMPT = """\
You are a multifamily real estate data extraction specialist. Analyze the
following property website content and extract ALL available rent and property
information into the specified JSON format.

Be thorough — capture every floor plan, unit type, rent price, special, and
fee mentioned. If a value is not present, use null.

For rent ranges: if a single price is shown, set both rent_min and rent_max
to that value. If "starting at $X" is shown, set rent_min to X and rent_max
to null.

Return ONLY valid JSON with this exact structure (no markdown, no explanation):
{
  "name": "Property Name",
  "address": "Full street address, city, state ZIP",
  "phone": "Phone number",
  "management_company": "Management company name or null",
  "year_built": 2020,
  "total_units": 250,
  "unit_types": [
    {
      "name": "Floor plan name (e.g. 'Studio', '1 Bed/1 Bath', 'The Aspen')",
      "bedrooms": 1,
      "bathrooms": 1.0,
      "sqft_min": 650,
      "sqft_max": 750,
      "rent_min": 1200.0,
      "rent_max": 1450.0,
      "deposit": 500.0,
      "available_units": 3,
      "available_date": "2025-02-01 or 'Now' or null"
    }
  ],
  "specials": [
    {
      "description": "Brief description of the special/concession",
      "details": "Full details if available",
      "expiration": "Expiration date or null"
    }
  ],
  "fees": {
    "application_fee": 50.0,
    "admin_fee": 250.0,
    "pet_deposit": 300.0,
    "pet_rent_monthly": 25.0,
    "parking_fee": 100.0,
    "storage_fee": 50.0,
    "other_fees": {"key": 0.0}
  },
  "amenities": ["Pool", "Fitness Center", "Dog Park"],
  "pet_policy": "Dogs and cats allowed, 2 pet max, breed restrictions apply",
  "utilities_included": ["Water", "Trash"],
  "lease_terms": ["12 months", "6 months available"]
}
"""


def extract_property_data(
    cleaned_text: str,
    url: str,
    json_ld: list[dict] | None = None,
    model: str = "claude-sonnet-4-20250514",
) -> PropertyData:
    """Use Claude to extract structured property data from website content.

    Args:
        cleaned_text: Cleaned text content from the property website.
        url: The original URL of the property.
        json_ld: Optional JSON-LD structured data found on the page.
        model: Claude model to use for extraction.

    Returns:
        PropertyData with all extracted fields populated.
    """
    client = anthropic.Anthropic()

    # Build the user message with all available context
    user_content = f"Property URL: {url}\n\n"

    if json_ld:
        user_content += "=== STRUCTURED DATA (JSON-LD) ===\n"
        user_content += json.dumps(json_ld, indent=2)[:10_000]
        user_content += "\n\n"

    user_content += "=== WEBSITE CONTENT ===\n"
    user_content += cleaned_text

    try:
        logger.info("Sending content to Claude for extraction (%s)", url)

        message = client.messages.create(
            model=model,
            max_tokens=4096,
            messages=[
                {"role": "user", "content": user_content},
            ],
            system=EXTRACTION_PROMPT,
        )

        response_text = message.content[0].text
        data = _parse_json_response(response_text)

        return _build_property_data(data, url)

    except anthropic.APIError as exc:
        logger.error("Claude API error for %s: %s", url, exc)
        return PropertyData(url=url, scrape_error=f"API error: {exc}")
    except (json.JSONDecodeError, KeyError, IndexError) as exc:
        logger.error("Failed to parse extraction response for %s: %s", url, exc)
        return PropertyData(url=url, scrape_error=f"Parse error: {exc}")


def _parse_json_response(text: str) -> dict[str, Any]:
    """Parse JSON from Claude's response, handling markdown fences."""
    text = text.strip()

    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first and last lines (fences)
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)

    return json.loads(text)


def _build_property_data(data: dict[str, Any], url: str) -> PropertyData:
    """Convert raw JSON dict into typed PropertyData."""
    unit_types = []
    for ut in data.get("unit_types") or []:
        unit_types.append(
            UnitType(
                name=ut.get("name", "Unknown"),
                bedrooms=ut.get("bedrooms"),
                bathrooms=ut.get("bathrooms"),
                sqft_min=_int_or_none(ut.get("sqft_min")),
                sqft_max=_int_or_none(ut.get("sqft_max")),
                rent_min=_float_or_none(ut.get("rent_min")),
                rent_max=_float_or_none(ut.get("rent_max")),
                deposit=_float_or_none(ut.get("deposit")),
                available_units=_int_or_none(ut.get("available_units")),
                available_date=ut.get("available_date"),
            )
        )

    specials = []
    for sp in data.get("specials") or []:
        specials.append(
            Special(
                description=sp.get("description", ""),
                details=sp.get("details"),
                expiration=sp.get("expiration"),
            )
        )

    fees = None
    if fee_data := data.get("fees"):
        fees = FeeInfo(
            application_fee=_float_or_none(fee_data.get("application_fee")),
            admin_fee=_float_or_none(fee_data.get("admin_fee")),
            pet_deposit=_float_or_none(fee_data.get("pet_deposit")),
            pet_rent_monthly=_float_or_none(fee_data.get("pet_rent_monthly")),
            parking_fee=_float_or_none(fee_data.get("parking_fee")),
            storage_fee=_float_or_none(fee_data.get("storage_fee")),
            other_fees=fee_data.get("other_fees") or {},
        )

    return PropertyData(
        url=url,
        name=data.get("name"),
        address=data.get("address"),
        phone=data.get("phone"),
        management_company=data.get("management_company"),
        year_built=_int_or_none(data.get("year_built")),
        total_units=_int_or_none(data.get("total_units")),
        unit_types=unit_types,
        specials=specials,
        fees=fees,
        amenities=data.get("amenities") or [],
        pet_policy=data.get("pet_policy"),
        utilities_included=data.get("utilities_included") or [],
        lease_terms=data.get("lease_terms") or [],
    )


def _float_or_none(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _int_or_none(val: Any) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None
