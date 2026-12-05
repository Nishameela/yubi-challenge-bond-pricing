"""FastAPI surface: one endpoint to price/analyze a single bond from a
term-sheet JSON body, one batch endpoint, and the static single-page UI.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from src.termsheet import TermSheet, Frequency
from src.daycount import DayCount
from src.calendars import BusinessDayConvention
from src.schedule import generate_schedule
from src.pricing import dirty_price_from_yield, clean_price_from_yield, accrual_info, period_coupon_amount, redemption_amount
from src.yield_solver import yield_from_clean_price
from src.risk import macaulay_duration, modified_duration, convexity, dv01
from src.fastpath import extract_cashflows, price_batch

app = FastAPI(title="Yubi Challenge — High-Precision Bond Pricing Engine")

STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class TermSheetIn(BaseModel):
    face: Decimal
    coupon_rate: Decimal
    frequency: int
    issue_date: date
    maturity_date: date
    day_count: DayCount
    business_day_convention: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    holidays: list[date] = []
    settlement_date: date
    eom_rule: bool = True
    redemption_pct: Decimal = Decimal(100)
    yield_: Optional[Decimal] = None
    clean_price: Optional[Decimal] = None


def _to_termsheet(body: TermSheetIn) -> TermSheet:
    try:
        return TermSheet(
            face=body.face,
            coupon_rate=body.coupon_rate,
            frequency=Frequency(body.frequency),
            issue_date=body.issue_date,
            maturity_date=body.maturity_date,
            day_count=body.day_count,
            business_day_convention=body.business_day_convention,
            holidays=frozenset(body.holidays),
            settlement_date=body.settlement_date,
            eom_rule=body.eom_rule,
            redemption_pct=body.redemption_pct,
        )
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get("/")
def root():
    index = STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"message": "UI not built; see /docs for the API."}


@app.post("/price")
def price(body: TermSheetIn):
    if body.yield_ is None and body.clean_price is None:
        raise HTTPException(422, "provide either yield_ or clean_price")

    sheet = _to_termsheet(body)
    periods = generate_schedule(sheet)

    if body.yield_ is not None:
        y = body.yield_
    else:
        y = yield_from_clean_price(sheet, periods, body.clean_price, sheet.settlement_date)

    dirty = dirty_price_from_yield(sheet, periods, y, sheet.settlement_date)
    clean = clean_price_from_yield(sheet, periods, y, sheet.settlement_date)
    info = accrual_info(sheet, periods, sheet.settlement_date)

    cashflow_table = [
        {
            "accrual_start": p.accrual_start.isoformat(),
            "accrual_end": p.accrual_end.isoformat(),
            "payment_date": p.payment_date.isoformat(),
            "is_stub": p.is_stub,
            "coupon_amount": str(period_coupon_amount(sheet, p) + (redemption_amount(sheet) if p is periods[-1] else Decimal(0))),
        }
        for p in periods
    ]

    return {
        "yield": str(y),
        "dirty_price": str(dirty),
        "clean_price": str(clean),
        "accrued_interest": str(info.accrued_interest),
        "macaulay_duration": str(macaulay_duration(sheet, periods, y, sheet.settlement_date)),
        "modified_duration": str(modified_duration(sheet, periods, y, sheet.settlement_date)),
        "convexity": str(convexity(sheet, periods, y, sheet.settlement_date)),
        "dv01": str(dv01(sheet, periods, y, sheet.settlement_date)),
        "cashflows": cashflow_table,
    }


class BatchItem(BaseModel):
    sheet: TermSheetIn
    yield_: Decimal


@app.post("/price/batch")
def price_batch_endpoint(items: list[BatchItem]):
    cashflows = []
    yields = np.empty(len(items), dtype=np.float64)
    for i, item in enumerate(items):
        sheet = _to_termsheet(item.sheet)
        periods = generate_schedule(sheet)
        cashflows.append(extract_cashflows(sheet, periods, sheet.settlement_date))
        yields[i] = float(item.yield_)
    prices = price_batch(cashflows, yields)
    return {"prices": [float(p) for p in prices]}
