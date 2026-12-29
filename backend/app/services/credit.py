from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.money import ZERO, business_today, to_money, utc_now
from app.models.catalog import Customer
from app.models.core import Business
from app.models.finance import CreditEntry
from app.models.transactions import Sale
from app.repositories.base import get_scoped_or_none
from app.services.audit import record_audit_event


def record_credit_payment(
    db: Session,
    *,
    business_id: str,
    customer_id: str,
    amount: Decimal,
    payment_mode: str = "cash",
    sale_id: Optional[str] = None,
    occurred_at=None,
    notes: Optional[str] = None,
    actor_user_id: Optional[str] = None,
) -> CreditEntry:
    customer = get_scoped_or_none(db, Customer, business_id=business_id, entity_id=customer_id)
    if customer is None:
        raise NotFoundError(f"Customer '{customer_id}' not found.")
    amt = to_money(amount)
    sale: Optional[Sale] = None
    if sale_id:
        sale = get_scoped_or_none(db, Sale, business_id=business_id, entity_id=sale_id)
        if sale is None:
            raise NotFoundError(f"Sale '{sale_id}' not found.")

    entry = CreditEntry(
        business_id=business_id,
        customer_id=customer.id,
        sale_id=sale.id if sale else None,
        entry_type="payment",
        amount=amt,
        payment_mode=payment_mode,
        occurred_at=occurred_at or utc_now(),
        status="settled",
        notes=notes or "Credit repayment",
        created_by=actor_user_id,
    )
    db.add(entry)
    if sale:
        sale.paid_amount = to_money(sale.paid_amount + amt)
    db.flush()

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="credit_payment_recorded",
        entity_type="customer",
        entity_id=customer.id,
        summary=f"Received payment {amt} ({payment_mode}) from {customer.display_name}",
    )
    return entry


def get_credit_ageing(
    db: Session,
    business_id: str,
    *,
    as_of_date: Optional[date] = None,
    customer_id: Optional[str] = None,
) -> dict[str, Any]:
    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    as_of = as_of_date or business_today(tz_name)

    cust_stmt = select(Customer).where(Customer.business_id == business_id)
    if customer_id:
        cust_stmt = cust_stmt.where(Customer.id == customer_id)
    customers = {c.id: c for c in db.scalars(cust_stmt).all()}

    entry_stmt = select(CreditEntry).where(CreditEntry.business_id == business_id)
    if customer_id:
        entry_stmt = entry_stmt.where(CreditEntry.customer_id == customer_id)
    entries = db.scalars(entry_stmt.order_by(CreditEntry.occurred_at.asc())).all()

    charges_by_cust: dict[str, list[CreditEntry]] = defaultdict(list)
    unallocated_payments_by_cust: dict[str, Decimal] = defaultdict(lambda: ZERO)
    payments_by_sale: dict[str, Decimal] = defaultdict(lambda: ZERO)
    last_payment_by_cust: dict[str, Any] = {}
    last_reminded_by_cust: dict[str, Any] = {}

    for e in entries:
        if e.entry_type == "charge" and e.status != "voided":
            charges_by_cust[e.customer_id].append(e)
            if e.last_reminded_at and (
                e.customer_id not in last_reminded_by_cust
                or e.last_reminded_at > last_reminded_by_cust[e.customer_id]
            ):
                last_reminded_by_cust[e.customer_id] = e.last_reminded_at
        elif e.entry_type in {"payment", "adjustment", "reversal"}:
            amt = to_money(e.amount)
            if e.sale_id:
                payments_by_sale[e.sale_id] = to_money(payments_by_sale[e.sale_id] + amt)
            else:
                unallocated_payments_by_cust[e.customer_id] = to_money(
                    unallocated_payments_by_cust[e.customer_id] + amt
                )
            if e.entry_type == "payment":
                if e.customer_id not in last_payment_by_cust or e.occurred_at > last_payment_by_cust[e.customer_id]:
                    last_payment_by_cust[e.customer_id] = e.occurred_at

    buckets = {
        "current": ZERO,
        "1_7": ZERO,
        "8_30": ZERO,
        "31_60": ZERO,
        "60_plus": ZERO,
    }
    customer_rows = []
    total_outstanding = ZERO

    for cid, charges in charges_by_cust.items():
        charges.sort(key=lambda c: (c.due_date or c.occurred_at.date(), c.occurred_at))
        paid_pool = unallocated_payments_by_cust.get(cid, ZERO)
        c_buckets = {k: ZERO for k in buckets}
        c_outstanding = ZERO
        earliest_due: Optional[date] = None

        for ch in charges:
            amt = to_money(ch.amount)
            # First apply payments explicitly linked to this invoice (sale_id)
            if ch.sale_id and payments_by_sale.get(ch.sale_id, ZERO) > 0:
                linked_avail = payments_by_sale[ch.sale_id]
                linked_applied = min(amt, linked_avail)
                payments_by_sale[ch.sale_id] = to_money(linked_avail - linked_applied)
                # Any overpayment against this invoice spills over into customer FIFO pool
                amt = to_money(amt - linked_applied)
            # Then apply unallocated customer-level payments FIFO
            applied = min(amt, paid_pool)
            paid_pool = to_money(paid_pool - applied)
            rem = to_money(amt - applied)
            if rem <= 0:
                continue
            c_outstanding = to_money(c_outstanding + rem)
            due = ch.due_date or ch.occurred_at.date()
            if earliest_due is None or due < earliest_due:
                earliest_due = due
            days_overdue = (as_of - due).days
            if days_overdue <= 0:
                bkey = "current"
            elif days_overdue <= 7:
                bkey = "1_7"
            elif days_overdue <= 30:
                bkey = "8_30"
            elif days_overdue <= 60:
                bkey = "31_60"
            else:
                bkey = "60_plus"
            c_buckets[bkey] = to_money(c_buckets[bkey] + rem)
            buckets[bkey] = to_money(buckets[bkey] + rem)

        if c_outstanding > 0:
            total_outstanding = to_money(total_outstanding + c_outstanding)
            cust = customers.get(cid)
            customer_rows.append(
                {
                    "customer_id": cid,
                    "customer_name": cust.display_name if cust else cid,
                    "contact_preference": cust.contact_preference if cust else "whatsapp",
                    "outstanding_balance": f"{c_outstanding:.2f}",
                    "earliest_due_date": earliest_due.isoformat() if earliest_due else None,
                    "last_payment_at": last_payment_by_cust[cid].isoformat() if cid in last_payment_by_cust else None,
                    "last_reminded_at": last_reminded_by_cust[cid].isoformat() if cid in last_reminded_by_cust else None,
                    "buckets": {k: f"{v:.2f}" for k, v in c_buckets.items()},
                }
            )

    customer_rows.sort(key=lambda r: Decimal(r["outstanding_balance"]), reverse=True)
    largest_bucket = max(buckets.keys(), key=lambda k: buckets[k]) if total_outstanding > 0 else "none"
    overdue_total = to_money(total_outstanding - buckets["current"])

    return {
        "as_of_date": as_of.isoformat(),
        "currency": business.currency if business else "INR",
        "total_outstanding": f"{total_outstanding:.2f}",
        "total_overdue": f"{overdue_total:.2f}",
        "largest_bucket": largest_bucket,
        "buckets": {k: f"{v:.2f}" for k, v in buckets.items()},
        "customers": customer_rows,
    }


def draft_credit_reminder(
    db: Session,
    *,
    business_id: str,
    customer_id: str,
    tone: str = "polite",
    language: str = "en",
    mark_drafted: bool = True,
) -> dict[str, Any]:
    """Generate a polite manual-send reminder draft (Section 6.7 — never sends automatically!)."""
    business = db.get(Business, business_id)
    currency_sym = "₹" if (not business or business.currency == "INR") else f"{business.currency} "
    customer = get_scoped_or_none(db, Customer, business_id=business_id, entity_id=customer_id)
    if customer is None:
        raise NotFoundError(f"Customer '{customer_id}' not found.")

    ageing = get_credit_ageing(db, business_id, customer_id=customer.id)
    if not ageing["customers"]:
        return {
            "customer_id": customer.id,
            "customer_name": customer.display_name,
            "outstanding_balance": "0.00",
            "draft_message": None,
            "note": "No outstanding balance due for this customer.",
            "auto_sent": False,
        }

    row = ageing["customers"][0]
    amt = row["outstanding_balance"]
    due = row["earliest_due_date"] or "recently"

    if language == "ml":
        draft = (
            f"നമസ്കാരം {customer.display_name}, {currency_sym}{amt} തുക "
            f"{due}-ന് അടയ്ക്കേണ്ടിയിരുന്നത് ഓർമ്മിപ്പിക്കുകയാണ്. സൗകര്യപ്പെടുമ്പോൾ "
            f"പണമടയ്ക്കേണ്ട തീയതി അറിയിക്കാമോ? നന്ദി."
        )
    elif tone == "firm":
        draft = (
            f"Hello {customer.display_name}, your balance of {currency_sym}{amt} "
            f"was due on {due} and remains unpaid. Please confirm when we can expect payment."
        )
    else:
        draft = (
            f"Hello {customer.display_name}, just a gentle reminder that {currency_sym}{amt} "
            f"was due on {due}. Whenever convenient, please let us know when we can expect the payment. Thank you!"
        )

    now = utc_now()
    if mark_drafted:
        charges = db.scalars(
            select(CreditEntry).where(
                CreditEntry.business_id == business_id,
                CreditEntry.customer_id == customer.id,
                CreditEntry.entry_type == "charge",
                CreditEntry.status != "voided",
            )
        ).all()
        for ch in charges:
            ch.last_reminded_at = now
            ch.reminder_status = "drafted"
        db.flush()

    return {
        "customer_id": customer.id,
        "customer_name": customer.display_name,
        "contact_preference": customer.contact_preference,
        "outstanding_balance": amt,
        "earliest_due_date": row["earliest_due_date"],
        "tone": tone,
        "language": language,
        "draft_message": draft,
        "reminder_status": "drafted" if mark_drafted else "preview",
        "auto_sent": False,
        "note": "Owner approval required. Send manually via preferred channel.",
    }
