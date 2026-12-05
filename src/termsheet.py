"""Term-sheet model: the single source of truth every other module reads from.

Nothing downstream hardcodes a bond's shape — frequency, day-count, business-day
rule, EOM behaviour and redemption are all fields here, validated once at the
boundary so every other module can trust them.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import IntEnum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.daycount import DayCount
from src.calendars import BusinessDayConvention


class Frequency(IntEnum):
    """Coupon payments per year. ZERO means a zero-coupon bond (no periodic
    coupons at all — a single redemption cash flow at maturity)."""
    ZERO = 0
    ANNUAL = 1
    SEMIANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12


class TermSheet(BaseModel):
    model_config = ConfigDict(frozen=True)

    face: Decimal = Field(gt=0, description="Face / par value, e.g. 100")
    coupon_rate: Decimal = Field(ge=0, description="Annual coupon rate, e.g. 0.05 for 5%")
    frequency: Frequency
    issue_date: date
    maturity_date: date
    day_count: DayCount
    business_day_convention: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    holidays: frozenset[date] = Field(default_factory=frozenset)
    settlement_date: date
    eom_rule: bool = True
    redemption_pct: Decimal = Field(default=Decimal(100), gt=0)

    @field_validator("face", "coupon_rate", "redemption_pct", mode="before")
    @classmethod
    def _coerce_decimal(cls, v):
        if isinstance(v, Decimal):
            return v
        return Decimal(str(v))

    @model_validator(mode="after")
    def _check_dates(self) -> "TermSheet":
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be after issue_date")
        if self.settlement_date >= self.maturity_date:
            raise ValueError("settlement_date must be strictly before maturity_date")
        if self.frequency == Frequency.ZERO and self.coupon_rate != 0:
            raise ValueError("Frequency.ZERO (zero-coupon bond) requires coupon_rate == 0")
        return self

    @property
    def months_per_period(self) -> int:
        if self.frequency == Frequency.ZERO:
            return 0
        return 12 // int(self.frequency)
