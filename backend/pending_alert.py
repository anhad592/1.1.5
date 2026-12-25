"""Evening email to the admin listing every dispatch slip the Daily Report shows red (pending)."""
from __future__ import annotations

import html as _html
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import pytz
from apscheduler.triggers.cron import CronTrigger

import backup
import emailer

logger = logging.getLogger("pending_alert")
IST = pytz.timezone("Asia/Kolkata")
ALERT_HOUR, ALERT_MINUTE = 20, 0  # 8 PM IST, before the 9 PM backup
_LUDHIANA = re.compile(r"\bludhiana\b", re.I)


async def build_pending(db) -> List[Dict[str, Any]]:
    """Every slip (any date) that the Daily Report shows RED — same rules:
    non-Ludhiana: GR#, bags, pvt mark (or bill number in bill-number mode),
    bill amount (only when the party's price list needs it);
    Ludhiana: bill amount only (when required)."""
    rows = await db.dispatches.find(
        {"blank_view": {"$ne": True}},
        {"_id": 0, "slip_no": 1, "customer_id": 1, "customer_name": 1, "dispatched_at": 1,
         "gr_number": 1, "bag_count": 1, "customer_city": 1, "bill_number": 1, "total_value": 1},
    ).sort("dispatched_at", 1).to_list(100000)
    cids = list({r.get("customer_id") for r in rows if r.get("customer_id")})
    custs = {c["id"]: c for c in await db.customers.find(
        {"id": {"$in": cids}},
        {"_id": 0, "id": 1, "name": 1, "city": 1, "location": 1, "address": 1,
         "private_mark": 1, "bill_number_mode": 1, "price_list_id": 1},
    ).to_list(len(cids) or 1)}
    pl_ids = list({c.get("price_list_id") for c in custs.values() if c.get("price_list_id")})
    bill_req = {p["id"]: p.get("bill_amount_required", True) for p in await db.price_lists.find(
        {"id": {"$in": pl_ids}}, {"_id": 0, "id": 1, "bill_amount_required": 1}).to_list(len(pl_ids) or 1)}
    out = []
    for r in rows:
        c = custs.get(r.get("customer_id"), {})
        hay = " | ".join(str(x or "") for x in (r.get("customer_city"), c.get("city"), c.get("location"), c.get("address")))
        ludhiana = bool(_LUDHIANA.search(hay))
        needs_bill = bool(bill_req.get(c.get("price_list_id"), True))
        missing = []
        if not ludhiana:
            if not str(r.get("gr_number") or "").strip():
                missing.append("GR#")
            if not int(r.get("bag_count") or 0) > 0:
                missing.append("bags")
            if c.get("bill_number_mode"):
                if not str(r.get("bill_number") or "").strip():
                    missing.append("bill no.")
            elif not str(c.get("private_mark") or "").strip():
                missing.append("pvt mark")
        if needs_bill and not float(r.get("total_value") or 0) > 0:
            missing.append("bill amt")
        if missing:
            out.append({
                "slip_no": r.get("slip_no"),
                "party": c.get("name") or r.get("customer_name") or "—",
                "date": datetime.fromisoformat(r["dispatched_at"]).astimezone(IST).strftime("%d %b %Y"),
                "missing": missing,
            })
    return out


def _render(items: List[Dict[str, Any]]) -> tuple[str, str]:
    today = datetime.now(IST).strftime("%d %b %Y")
    if not items:
        return f"All slips complete · {today}", (
            f"<p style='font-family:Arial'>No pending slips — every slip is complete.</p>")
    trs = "".join(
        f"<tr><td style='padding:4px 10px;border-bottom:1px solid #eee'>#{_html.escape(str(i['slip_no']))}</td>"
        f"<td style='padding:4px 10px;border-bottom:1px solid #eee'>{_html.escape(i['date'])}</td>"
        f"<td style='padding:4px 10px;border-bottom:1px solid #eee'>{_html.escape(i['party'])}</td>"
        f"<td style='padding:4px 10px;border-bottom:1px solid #eee;color:#b91c1c;font-weight:bold'>"
        f"{', '.join(i['missing'])}</td></tr>" for i in items)
    body = (
        f"<div style='font-family:Arial;font-size:14px;color:#0f172a'>"
        f"<p><b>{len(items)} slip{'s' if len(items) != 1 else ''}</b> still pending "
        f"(GR number, bags, pvt mark or bill amount missing).</p>"
        f"<table style='border-collapse:collapse;font-size:13px'><tr style='background:#f1f5f9;text-align:left'>"
        f"<th style='padding:6px 10px'>Slip</th><th style='padding:6px 10px'>Date</th>"
        f"<th style='padding:6px 10px'>Party</th><th style='padding:6px 10px'>Missing</th></tr>{trs}</table>"
        f"<p style='color:#64748b;font-size:12px'>Open Ledger → \"Show only incomplete slips\" to fill them in.</p></div>")
    return f"{len(items)} pending slips · {today}", body


async def _recipient(db) -> str:
    settings = await backup.get_settings(db)
    to = settings.get("send_to") or settings.get("gmail_user")
    if to:
        return to
    async for u in db.users.find({"role": "admin", "email": {"$regex": "@"}}, {"_id": 0, "email": 1}).sort("created_at", 1):
        if not u["email"].lower().endswith("@factory.com"):  # skip placeholder logins
            return u["email"]
    return ""


async def send_pending_alert(db, scheduled: bool = False) -> Dict[str, Any]:
    to = await _recipient(db)
    if not to:
        raise RuntimeError("No admin email found — set 'Send to' in Backup settings")
    items = await build_pending(db)
    subject, body = _render(items)
    day = datetime.now(IST).strftime("%Y-%m-%d")
    await emailer.send_email(to=[to], subject=subject, html=body, idempotency_key=f"pending-alert-{day}" if scheduled else None)
    status = {"pending_alert_last_run_at": datetime.now(timezone.utc).isoformat(),
              "pending_alert_last_count": len(items), "pending_alert_last_to": to}
    await db.app_backup_settings.update_one({"id": "default"}, {"$set": status}, upsert=True)
    return {"sent_to": to, "count": len(items), "items": items}


async def _job(db):
    try:
        await send_pending_alert(db, scheduled=True)
    except Exception as e:
        logger.warning("Pending alert failed: %s", e)


def schedule(db) -> None:
    if backup._scheduler is None:
        return
    backup._scheduler.add_job(
        _job, CronTrigger(hour=ALERT_HOUR, minute=ALERT_MINUTE, timezone=IST), args=[db],
        id="daily_pending_alert", replace_existing=True, misfire_grace_time=3600)
    logger.info("Daily pending alert scheduled at %02d:%02d IST", ALERT_HOUR, ALERT_MINUTE)
