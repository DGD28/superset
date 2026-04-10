"""Data models for multifamily rent scraper."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class UnitType:
    """Represents a unit/floor plan type at a property."""

    name: str  # e.g. "Studio", "1 Bed / 1 Bath", "The Aspen"
    bedrooms: Optional[int] = None
    bathrooms: Optional[float] = None
    sqft_min: Optional[int] = None
    sqft_max: Optional[int] = None
    rent_min: Optional[float] = None
    rent_max: Optional[float] = None
    deposit: Optional[float] = None
    available_units: Optional[int] = None
    available_date: Optional[str] = None

    def rent_display(self) -> str:
        if self.rent_min and self.rent_max and self.rent_min != self.rent_max:
            return f"${self.rent_min:,.0f} - ${self.rent_max:,.0f}"
        if self.rent_min:
            return f"${self.rent_min:,.0f}"
        if self.rent_max:
            return f"${self.rent_max:,.0f}"
        return "Call for pricing"

    def sqft_display(self) -> str:
        if self.sqft_min and self.sqft_max and self.sqft_min != self.sqft_max:
            return f"{self.sqft_min:,} - {self.sqft_max:,} sq ft"
        if self.sqft_min:
            return f"{self.sqft_min:,} sq ft"
        if self.sqft_max:
            return f"{self.sqft_max:,} sq ft"
        return "N/A"


@dataclass
class Special:
    """Represents a move-in special or concession."""

    description: str
    details: Optional[str] = None
    expiration: Optional[str] = None


@dataclass
class FeeInfo:
    """Represents fee information."""

    application_fee: Optional[float] = None
    admin_fee: Optional[float] = None
    pet_deposit: Optional[float] = None
    pet_rent_monthly: Optional[float] = None
    parking_fee: Optional[float] = None
    storage_fee: Optional[float] = None
    other_fees: dict[str, float] = field(default_factory=dict)


@dataclass
class PropertyData:
    """All scraped data for a single property."""

    url: str
    name: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    management_company: Optional[str] = None
    year_built: Optional[int] = None
    total_units: Optional[int] = None
    unit_types: list[UnitType] = field(default_factory=list)
    specials: list[Special] = field(default_factory=list)
    fees: Optional[FeeInfo] = None
    amenities: list[str] = field(default_factory=list)
    pet_policy: Optional[str] = None
    utilities_included: list[str] = field(default_factory=list)
    lease_terms: list[str] = field(default_factory=list)
    scrape_error: Optional[str] = None

    @property
    def overall_rent_min(self) -> Optional[float]:
        rents = [u.rent_min for u in self.unit_types if u.rent_min is not None]
        return min(rents) if rents else None

    @property
    def overall_rent_max(self) -> Optional[float]:
        rents = [u.rent_max for u in self.unit_types if u.rent_max is not None]
        return max(rents) if rents else None

    def has_specials(self) -> bool:
        return len(self.specials) > 0


@dataclass
class RentSurvey:
    """Complete rent survey across all properties."""

    subject_property: Optional[PropertyData] = None
    comparables: list[PropertyData] = field(default_factory=list)

    @property
    def all_properties(self) -> list[PropertyData]:
        props = []
        if self.subject_property:
            props.append(self.subject_property)
        props.extend(self.comparables)
        return props
