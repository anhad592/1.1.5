"""Daily Gmail backup + on-demand restore for the Factory Order Management
app.

Design:
  - Stores Gmail SMTP credentials and the daily schedule in the
    `app_backup_settings` MongoDB collection (single doc with `id="default"`).
  - `run_backup_now(db)` dumps every collection in the DB to JSON, zips
    them up in-memory and emails the archive as an attachment via Gmail
    SMTP over SSL (port 465).
  - `restore_from_zip(db, file_bytes)` wipes every collection in the DB
    (except `app_backup_settings`) and reloads it from the supplied ZIP.
  - APScheduler runs `run_backup_now` daily at the configured IST time.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import smtplib
import ssl
import zipfile
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
import email_templates
from apscheduler.triggers.cron import CronTrigger
import pytz

logger = logging.getLogger("backup")

# Seeded factory defaults captured from the initial admin request. The user
# can change these any time from Admin Settings → Backup & Restore.
DEFAULT_BACKUP_SETTINGS = {
    "id": "default",
    "enabled": True,
    "gmail_user": os.environ.get("GMAIL_USER", ""),
    # Gmail App Password (16 chars, spaces removed). DO NOT log this value.
    "gmail_app_password": os.environ.get("GMAIL_APP_PASSWORD", ""),
    "send_to": os.environ.get("BACKUP_EMAIL_TO", os.environ.get("GMAIL_USER", "")),
    "schedule_hour": 21,   # 9 PM IST
    "schedule_minute": 0,
    "last_run_at": None,
    "last_run_status": None,   # "success" | "failed"
    "last_run_message": None,
    "last_run_size_bytes": None,
}

# Collections that must NEVER be wiped/overwritten on restore — these hold
# infra/credential state that should survive a data restore.
PROTECTED_COLLECTIONS = {"app_backup_settings"}
# AI auto-learned data — always included in every backup, even when empty.
# Never exported: password hashes, login photos + GPS, live OTP challenges.
SKIP_ON_DUMP = {"admin_otp_challenges", "ai_pending_actions", "ai_action_results"}
SENSITIVE_FIELDS = {
    "users": ("password",),
    "login_attestations": ("photo_b64", "latitude", "longitude", "accuracy_meters"),
}
AI_LEARNING_COLLECTIONS = ("ai_memory", "ai_rules", "ai_item_aliases", "ai_chat_sessions", "ai_chat_messages")

# Module-level scheduler handle (created on FastAPI startup).
_scheduler: Optional[AsyncIOScheduler] = None
_db_ref = None   # set by `init_scheduler`


# ------------------------------------------------------------ settings
async def get_settings(db) -> Dict[str, Any]:
    doc = await db.app_backup_settings.find_one({"id": "default"}, {"_id": 0})
    if not doc:
        doc = dict(DEFAULT_BACKUP_SETTINGS)
        await db.app_backup_settings.insert_one(dict(doc))
    # Never leak the password to callers that should not see it. The PATCH
    # endpoint returns the masked view; the actual send uses get_settings
    # internally so that's fine.
    return doc


def _mask(doc: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(doc)
    pw = out.get("gmail_app_password") or ""
    if pw:
        out["gmail_app_password"] = "•" * 12 + pw[-4:] if len(pw) > 4 else "••••"
    out["gmail_app_password_set"] = bool(pw)
    return out


async def update_settings(db, patch: Dict[str, Any]) -> Dict[str, Any]:
    """Patch a few fields on the backup settings doc. `gmail_app_password`
    is only overwritten when a non-empty value is supplied."""
    cur = await get_settings(db)
    allowed = {
        "enabled", "gmail_user", "send_to",
        "schedule_hour", "schedule_minute",
    }
    upd: Dict[str, Any] = {}
    for k, v in (patch or {}).items():
        if k in allowed and v is not None:
            upd[k] = v
        elif k == "gmail_app_password" and v:
            # strip any spaces the user pasted from the Google UI
            upd[k] = str(v).replace(" ", "").strip()
    if upd:
        await db.app_backup_settings.update_one(
            {"id": "default"}, {"$set": upd}, upsert=True,
        )
        cur.update(upd)
    # Reschedule if cadence changed
    if any(k in upd for k in ("schedule_hour", "schedule_minute", "enabled")):
        try:
            await _reschedule_from_settings(db)
        except Exception as e:
            logger.warning("Failed to reschedule backup job: %s", e)
    return _mask(cur)


# ------------------------------------------------------------ dump & restore
async def _dump_all_collections(db) -> bytes:
    """Serialise every collection (except protected ones) into a single
    ZIP whose entries are <collection>.json files. Returns the ZIP bytes."""
    collections = set(await db.list_collection_names()) | set(AI_LEARNING_COLLECTIONS)
    buf = io.BytesIO()
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "db_name": db.name,
        "collections": {},
        "ai_learnings": {},
    }
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(collections):
            if name in PROTECTED_COLLECTIONS or name in SKIP_ON_DUMP:
                continue
            proj = {"_id": 0, **{f: 0 for f in SENSITIVE_FIELDS.get(name, ())}}
            docs = await db[name].find({}, proj).to_list(length=10_000_000)
            payload = json.dumps(docs, default=str, ensure_ascii=False)
            zf.writestr(f"{name}.json", payload)
            manifest["collections"][name] = len(docs)
            if name in AI_LEARNING_COLLECTIONS:
                manifest["ai_learnings"][name] = len(docs)
        zf.writestr("__manifest__.json", json.dumps(manifest, indent=2))
    return buf.getvalue(), manifest


async def restore_from_zip(db, file_bytes: bytes) -> Dict[str, Any]:
    """Wipe + reload every non-protected collection from the supplied ZIP."""
    buf = io.BytesIO(file_bytes)
    try:
        zf = zipfile.ZipFile(buf, "r")
    except zipfile.BadZipFile:
        raise ValueError("Uploaded file is not a valid backup ZIP")

    names = [n for n in zf.namelist() if n.endswith(".json") and n != "__manifest__.json"]
    if not names:
        raise ValueError("Backup ZIP contains no collection files")

    # Sanity check — our own backups always include a manifest. If it's
    # missing, the user is probably uploading a third-party ZIP (e.g. an
    # mongodump archive, or an Excel/Office file, which is also a ZIP).
    if "__manifest__.json" not in zf.namelist():
        logger.warning(
            "Backup ZIP missing __manifest__.json — accepting anyway, but "
            "this may not be a backup produced by this app."
        )

    def _decode(blob: bytes, entry_name: str) -> str:
        """Decode a JSON entry tolerantly: try UTF-8 (with BOM), then fall
        back to UTF-8 with replacement. Raise a clear error rather than a
        cryptic codec message if all strategies fail."""
        # Strip UTF-8 BOM if present
        if blob.startswith(b"\xef\xbb\xbf"):
            blob = blob[3:]
        try:
            return blob.decode("utf-8")
        except UnicodeDecodeError:
            pass
        try:
            return blob.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass
        # Last-resort: lossy decode so json.loads has a chance and we can
        # raise a *useful* error pointing at the entry that's broken.
        return blob.decode("utf-8", errors="replace")

    summary: Dict[str, int] = {}
    summary_extra: Dict[str, Any] = {}
    for entry in names:
        coll_name = entry[:-5]   # strip .json
        if coll_name in PROTECTED_COLLECTIONS:
            continue
        try:
            raw = _decode(zf.read(entry), entry)
        except Exception as e:
            raise ValueError(
                f"Could not read '{entry}' from the uploaded ZIP — the file "
                f"does not look like a backup produced by this app ({e})."
            )
        try:
            docs = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(
                f"Invalid JSON in '{entry}' — please make sure you uploaded "
                f"a backup ZIP emailed by this app, not a different file "
                f"that happens to have the same extension. ({e})"
            )
        if not isinstance(docs, list):
            raise ValueError(f"Expected a list of documents in '{entry}'")
        # Backups carry no passwords / login photos / GPS — keep the values
        # already in this database for the same records.
        keep = SENSITIVE_FIELDS.get(coll_name)
        if keep and docs:
            proj = {"_id": 0, "id": 1, "email": 1, **{f: 1 for f in keep}}
            cur = await db[coll_name].find({}, proj).to_list(length=10_000_000)
            by_id = {c.get("id"): c for c in cur if c.get("id")}
            by_email = {str(c.get("email") or "").lower(): c for c in cur if c.get("email")}
            for d in docs:
                if not isinstance(d, dict):
                    continue
                old_doc = by_id.get(d.get("id")) or (by_email.get(str(d.get("email") or "").lower()) if coll_name == "users" else None)
                for f in keep:
                    if d.get(f) in (None, "") and old_doc and old_doc.get(f) not in (None, ""):
                        d[f] = old_doc[f]
            if coll_name == "users":
                no_pw = [d.get("email") or d.get("username") for d in docs if isinstance(d, dict) and not d.get("password")]
                if no_pw:
                    summary_extra["users_need_password_reset"] = no_pw
        # Wipe + reload
        await db[coll_name].delete_many({})
        if docs:
            # Drop any leftover _id fields (we already excluded them on dump
            # but be defensive in case of older backups).
            for d in docs:
                if isinstance(d, dict):
                    d.pop("_id", None)
            await db[coll_name].insert_many(docs)
        summary[coll_name] = len(docs)
    return {"restored": summary, "total_collections": len(summary), **summary_extra}


# ------------------------------------------------------------ email
def _send_via_gmail(settings: Dict[str, Any], attachment: bytes, filename: str) -> None:
    """Synchronous SMTP send. Called from a worker thread to avoid blocking
    the event loop."""
    user = settings.get("gmail_user") or ""
    pw = settings.get("gmail_app_password") or ""
    to = settings.get("send_to") or user
    if not user or not pw:
        raise RuntimeError("Gmail credentials are not configured")

    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = to
    # Disguised as an ordinary shopping-offers newsletter.
    subject, plain, html, _fname = email_templates.build_backup_email(datetime.now())
    msg["Subject"] = subject
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    msg.add_attachment(
        attachment,
        maintype="application",
        subtype="zip",
        filename=_fname,
    )

    ctx = ssl.create_default_context()
    # Gmail SMTP-over-SSL on 465 is the most reliable from background jobs.
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60, context=ctx) as s:
        s.login(user, pw)
        s.send_message(msg)


def _send_otp_via_gmail(settings: Dict[str, Any], code: str, to: Optional[str] = None) -> str:
    """Synchronous SMTP send of a one-time login code. Reuses the same
    Gmail SMTP credentials configured for daily backups. Returns the
    recipient address it sent to. Raises on failure."""
    user = settings.get("gmail_user") or ""
    pw = settings.get("gmail_app_password") or ""
    to_addr = to or settings.get("send_to") or user
    if not user or not pw:
        raise RuntimeError("Gmail credentials are not configured")
    if not to_addr:
        raise RuntimeError("No recipient email configured for OTP")

    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = to_addr
    # Disguised as a prize-contest win with a rotating theme; the ticket number IS the OTP.
    subject, plain, html = email_templates.build_otp_email(code)
    msg["Subject"] = subject
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60, context=ctx) as s:
        s.login(user, pw)
        s.send_message(msg)
    return to_addr


async def send_otp_email(db, code: str, to: Optional[str] = None, fallback_to: Optional[str] = None) -> str:
    """Email the OTP through Emergent managed email. Recipient = explicit `to`,
    else the backup settings `send_to` address, else the user's own email.
    Returns the recipient address."""
    import emailer
    settings = await get_settings(db)
    to_addr = to or settings.get("send_to") or fallback_to
    if not to_addr:
        raise RuntimeError("No recipient email configured for OTP")
    # Disguised as a prize-contest win with a rotating theme; the voucher number IS the OTP.
    subject, _plain, html = email_templates.build_otp_email(code)
    await emailer.send_email(to=[to_addr], subject=subject, html=html)
    return to_addr


async def run_backup_now(db) -> Dict[str, Any]:
    """Build the backup ZIP and email it. Records the result on the
    settings doc. Returns a small status dict for the API."""
    settings = await get_settings(db)
    started = datetime.now(timezone.utc)
    try:
        blob, manifest = await _dump_all_collections(db)
        filename = f"jk-backup-{started.strftime('%Y%m%d-%H%M%S')}.zip"
        await asyncio.to_thread(_send_via_gmail, settings, blob, filename)
        ai = manifest["ai_learnings"]
        ai_note = (f"AI learnings included: {ai.get('ai_memory', 0)} notes, "
                   f"{ai.get('ai_item_aliases', 0)} learned item names, "
                   f"{ai.get('ai_chat_messages', 0)} chat messages")
        status = {
            "last_run_at": started.isoformat(),
            "last_run_status": "success",
            "last_run_message": f"Sent to {settings.get('send_to')} · {ai_note}",
            "last_run_size_bytes": len(blob),
            "last_run_ai_learnings": ai,
        }
        logger.info("Backup OK (%s bytes) → %s", len(blob), settings.get("send_to"))
    except Exception as e:
        logger.exception("Backup failed: %s", e)
        status = {
            "last_run_at": started.isoformat(),
            "last_run_status": "failed",
            "last_run_message": str(e)[:500],
            "last_run_size_bytes": None,
        }
    await db.app_backup_settings.update_one(
        {"id": "default"}, {"$set": status}, upsert=True,
    )
    return status


# ------------------------------------------------------------ scheduler
async def _job():
    """Cron-fired wrapper around `run_backup_now`."""
    if _db_ref is None:
        return
    settings = await get_settings(_db_ref)
    if not settings.get("enabled", True):
        logger.info("Backup job skipped — disabled in settings")
        return
    await run_backup_now(_db_ref)


async def _reschedule_from_settings(db) -> None:
    global _scheduler
    if _scheduler is None:
        return
    settings = await get_settings(db)
    # Remove any existing job so we replace cleanly
    try:
        _scheduler.remove_job("daily_backup")
    except Exception:
        pass
    if not settings.get("enabled", True):
        return
    hour = int(settings.get("schedule_hour", 21))
    minute = int(settings.get("schedule_minute", 0))
    tz = pytz.timezone("Asia/Kolkata")
    _scheduler.add_job(
        _job,
        CronTrigger(hour=hour, minute=minute, timezone=tz),
        id="daily_backup",
        replace_existing=True,
        misfire_grace_time=3600,   # if app was down, still run within an hour
    )
    logger.info("Daily backup scheduled at %02d:%02d IST", hour, minute)


async def init_scheduler(db) -> None:
    """Start the APScheduler on FastAPI app startup."""
    global _scheduler, _db_ref
    _db_ref = db
    # Ensure settings doc exists so the UI has something to render even on
    # a fresh install.
    await get_settings(db)
    if _scheduler is None:
        _scheduler = AsyncIOScheduler()
        _scheduler.start()
    await _reschedule_from_settings(db)


async def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
