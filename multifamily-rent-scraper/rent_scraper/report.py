"""Report generation for compiled rent survey data."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from .models import PropertyData, RentSurvey


def to_json(survey: RentSurvey, indent: int = 2) -> str:
    """Export the full rent survey as JSON."""

    def _serialize(obj: Any) -> Any:
        if hasattr(obj, "__dataclass_fields__"):
            return asdict(obj)
        return str(obj)

    return json.dumps(asdict(survey), indent=indent, default=_serialize)


def to_csv(survey: RentSurvey) -> str:
    """Export a flat CSV with one row per unit type per property."""
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(
        [
            "Property Type",
            "Property Name",
            "Address",
            "URL",
            "Phone",
            "Management Company",
            "Year Built",
            "Total Units",
            "Floor Plan",
            "Bedrooms",
            "Bathrooms",
            "Sq Ft Min",
            "Sq Ft Max",
            "Rent Min",
            "Rent Max",
            "Deposit",
            "Available Units",
            "Available Date",
            "Specials",
            "Application Fee",
            "Admin Fee",
            "Pet Deposit",
            "Pet Rent/Mo",
            "Pet Policy",
            "Amenities",
            "Utilities Included",
            "Lease Terms",
        ]
    )

    for prop in survey.all_properties:
        prop_type = (
            "Subject"
            if survey.subject_property and prop.url == survey.subject_property.url
            else "Comparable"
        )
        specials_text = " | ".join(s.description for s in prop.specials)

        if prop.unit_types:
            for unit in prop.unit_types:
                writer.writerow(
                    [
                        prop_type,
                        prop.name or "Unknown",
                        prop.address or "",
                        prop.url,
                        prop.phone or "",
                        prop.management_company or "",
                        prop.year_built or "",
                        prop.total_units or "",
                        unit.name,
                        unit.bedrooms or "",
                        unit.bathrooms or "",
                        unit.sqft_min or "",
                        unit.sqft_max or "",
                        unit.rent_min or "",
                        unit.rent_max or "",
                        unit.deposit or "",
                        unit.available_units or "",
                        unit.available_date or "",
                        specials_text,
                        prop.fees.application_fee if prop.fees else "",
                        prop.fees.admin_fee if prop.fees else "",
                        prop.fees.pet_deposit if prop.fees else "",
                        prop.fees.pet_rent_monthly if prop.fees else "",
                        prop.pet_policy or "",
                        "; ".join(prop.amenities),
                        "; ".join(prop.utilities_included),
                        "; ".join(prop.lease_terms),
                    ]
                )
        else:
            # Property with no unit data (scrape error or empty page)
            writer.writerow(
                [
                    prop_type,
                    prop.name or "Unknown",
                    prop.address or "",
                    prop.url,
                    prop.phone or "",
                    prop.management_company or "",
                    prop.year_built or "",
                    prop.total_units or "",
                    "N/A",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    specials_text,
                    prop.fees.application_fee if prop.fees else "",
                    prop.fees.admin_fee if prop.fees else "",
                    prop.fees.pet_deposit if prop.fees else "",
                    prop.fees.pet_rent_monthly if prop.fees else "",
                    prop.pet_policy or "",
                    "; ".join(prop.amenities),
                    "; ".join(prop.utilities_included),
                    "; ".join(prop.lease_terms),
                ]
            )

    return output.getvalue()


def to_summary_text(survey: RentSurvey) -> str:
    """Generate a human-readable summary report."""
    lines: list[str] = []
    now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines.append(f"{'=' * 70}")
    lines.append(f"  MULTIFAMILY RENT SURVEY REPORT")
    lines.append(f"  Generated: {now}")
    lines.append(f"{'=' * 70}")
    lines.append("")

    for i, prop in enumerate(survey.all_properties):
        is_subject = (
            survey.subject_property and prop.url == survey.subject_property.url
        )
        label = "SUBJECT PROPERTY" if is_subject else f"COMPARABLE #{i}"

        lines.append(f"{'─' * 70}")
        lines.append(f"  {label}")
        lines.append(f"{'─' * 70}")
        lines.append(f"  Name:       {prop.name or 'Unknown'}")
        lines.append(f"  Address:    {prop.address or 'N/A'}")
        lines.append(f"  URL:        {prop.url}")

        if prop.phone:
            lines.append(f"  Phone:      {prop.phone}")
        if prop.management_company:
            lines.append(f"  Mgmt:       {prop.management_company}")
        if prop.year_built:
            lines.append(f"  Year Built: {prop.year_built}")
        if prop.total_units:
            lines.append(f"  Total Units:{prop.total_units}")
        lines.append("")

        if prop.scrape_error:
            lines.append(f"  ⚠ SCRAPE ERROR: {prop.scrape_error}")
            lines.append("")
            continue

        # Unit types / floor plans
        if prop.unit_types:
            lines.append("  FLOOR PLANS:")
            lines.append(
                f"  {'Plan':<25} {'Bed/Bath':<12} {'Sq Ft':<18} {'Rent':<20}"
            )
            lines.append(f"  {'-' * 65}")
            for unit in prop.unit_types:
                bed_bath = ""
                if unit.bedrooms is not None:
                    bed_bath = f"{unit.bedrooms}bd"
                    if unit.bathrooms is not None:
                        bed_bath += f"/{unit.bathrooms}ba"

                lines.append(
                    f"  {unit.name:<25} {bed_bath:<12} "
                    f"{unit.sqft_display():<18} {unit.rent_display():<20}"
                )
                if unit.available_units is not None:
                    lines.append(
                        f"  {'':>25} Available: {unit.available_units} units"
                    )
            lines.append("")

        # Specials
        if prop.specials:
            lines.append("  SPECIALS & CONCESSIONS:")
            for special in prop.specials:
                lines.append(f"    ★ {special.description}")
                if special.details:
                    lines.append(f"      {special.details}")
                if special.expiration:
                    lines.append(f"      Expires: {special.expiration}")
            lines.append("")

        # Fees
        if prop.fees:
            lines.append("  FEES:")
            if prop.fees.application_fee:
                lines.append(f"    Application: ${prop.fees.application_fee:,.0f}")
            if prop.fees.admin_fee:
                lines.append(f"    Admin:       ${prop.fees.admin_fee:,.0f}")
            if prop.fees.pet_deposit:
                lines.append(f"    Pet Deposit: ${prop.fees.pet_deposit:,.0f}")
            if prop.fees.pet_rent_monthly:
                lines.append(f"    Pet Rent/Mo: ${prop.fees.pet_rent_monthly:,.0f}")
            if prop.fees.parking_fee:
                lines.append(f"    Parking:     ${prop.fees.parking_fee:,.0f}/mo")
            for name, amount in prop.fees.other_fees.items():
                lines.append(f"    {name}: ${amount:,.0f}")
            lines.append("")

        # Pet policy
        if prop.pet_policy:
            lines.append(f"  PET POLICY: {prop.pet_policy}")
            lines.append("")

        # Amenities
        if prop.amenities:
            lines.append(f"  AMENITIES: {', '.join(prop.amenities)}")
            lines.append("")

        # Utilities included
        if prop.utilities_included:
            lines.append(
                f"  UTILITIES INCLUDED: {', '.join(prop.utilities_included)}"
            )
            lines.append("")

        # Lease terms
        if prop.lease_terms:
            lines.append(f"  LEASE TERMS: {', '.join(prop.lease_terms)}")
            lines.append("")

    # Summary comparison table
    if len(survey.all_properties) > 1:
        lines.append(f"{'=' * 70}")
        lines.append("  RENT COMPARISON SUMMARY")
        lines.append(f"{'=' * 70}")
        lines.append(
            f"  {'Property':<30} {'Rent Range':<25} {'Specials':<15}"
        )
        lines.append(f"  {'-' * 65}")
        for prop in survey.all_properties:
            name = (prop.name or "Unknown")[:28]
            rent_min = prop.overall_rent_min
            rent_max = prop.overall_rent_max
            if rent_min and rent_max:
                rent_range = f"${rent_min:,.0f} - ${rent_max:,.0f}"
            elif rent_min:
                rent_range = f"From ${rent_min:,.0f}"
            else:
                rent_range = "N/A"
            has_specials = "Yes" if prop.has_specials() else "No"
            lines.append(f"  {name:<30} {rent_range:<25} {has_specials:<15}")
        lines.append("")

    return "\n".join(lines)
