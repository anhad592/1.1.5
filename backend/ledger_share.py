"""Ledger share utilities — render ledger PDF and deliver via
Gmail SMTP or Meta WhatsApp Cloud API.

Reuses the Gmail credentials already configured for the backup feature
(see backup.py → `app_backup_settings`). WhatsApp uses Cloud API v21
with env vars META_WHATSAPP_TOKEN, META_PHONE_NUMBER_ID, META_GRAPH_VERSION.
"""
from __future__ import annotations

import asyncio
import html
import io
import logging
import os
import re
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

import requests
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, A5
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger("ledger_share")

GRAPH_VERSION = os.environ.get("META_GRAPH_VERSION", "v21.0")


# ---------------------------------------------------------- font setup
# reportlab's default Helvetica does NOT include the Rupee sign (U+20B9).
# DejaVu Sans (installed via `fonts-dejavu-core`) does. Register it as
# our default so ₹ renders correctly in emailed / WhatsApp'd PDFs.
_DEJAVU_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_DEJAVU_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_DEJAVU_OBL = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"
_DEJAVU_BOLDOBL = "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf"

DEFAULT_FONT = "Helvetica"
DEFAULT_FONT_BOLD = "Helvetica-Bold"

try:
    if os.path.exists(_DEJAVU_REG):
        pdfmetrics.registerFont(TTFont("DejaVuSans", _DEJAVU_REG))
    if os.path.exists(_DEJAVU_BOLD):
        pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", _DEJAVU_BOLD))
    # DejaVu ships italics on some distros but not all — fall back to
    # bold/regular for italic/bolditalic if the file isn't there.
    if os.path.exists(_DEJAVU_OBL):
        pdfmetrics.registerFont(TTFont("DejaVuSans-Oblique", _DEJAVU_OBL))
    if os.path.exists(_DEJAVU_BOLDOBL):
        pdfmetrics.registerFont(TTFont("DejaVuSans-BoldOblique", _DEJAVU_BOLDOBL))
    if os.path.exists(_DEJAVU_REG) and os.path.exists(_DEJAVU_BOLD):
        registerFontFamily(
            "DejaVuSans",
            normal="DejaVuSans",
            bold="DejaVuSans-Bold",
            italic=(
                "DejaVuSans-Oblique"
                if os.path.exists(_DEJAVU_OBL)
                else "DejaVuSans"
            ),
            boldItalic=(
                "DejaVuSans-BoldOblique"
                if os.path.exists(_DEJAVU_BOLDOBL)
                else "DejaVuSans-Bold"
            ),
        )
        DEFAULT_FONT = "DejaVuSans"
        DEFAULT_FONT_BOLD = "DejaVuSans-Bold"
        logger.info("Registered DejaVuSans for PDF (₹ supported)")
except Exception as e:
    logger.warning("Failed to register DejaVuSans, falling back to Helvetica: %s", e)


# ---------------------------------------------------------- formatting
def _fmt_num(v: Any) -> str:
    try:
        n = float(v or 0)
    except Exception:
        return str(v or "")
    # Indian number formatting: 1,23,456.78
    negative = n < 0
    n = abs(n)
    int_part = int(n)
    frac_part = round(n - int_part, 2)
    s = str(int_part)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head_grp: List[str] = []
        while len(head) > 2:
            head_grp.insert(0, head[-2:])
            head = head[:-2]
        if head:
            head_grp.insert(0, head)
        s = ",".join(head_grp) + "," + tail
    if frac_part:
        s += f"{frac_part:.2f}"[1:]  # keeps ".xx"
    return f"-{s}" if negative else s


def _fmt_date(iso: Any) -> str:
    if not iso:
        return "—"
    try:
        s = str(iso)
        # Try parse ISO and reformat as dd/mm/YYYY
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.strftime("%d/%m/%Y")
        except Exception:
            pass
        # If it's a bare YYYY-MM-DD
        if len(s) >= 10 and s[4] == "-" and s[7] == "-":
            return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"
        return s
    except Exception:
        return str(iso)


def _dr_cr(v: Any) -> str:
    try:
        return "Dr" if float(v or 0) >= 0 else "Cr"
    except Exception:
        return ""


# ---------------------------------------------------------- PDF renderer
def render_ledger_pdf(payload: Dict[str, Any]) -> bytes:
    """Build a print-friendly PDF from the ledger payload the frontend
    passes to LedgerPrintDialog. Returns raw PDF bytes.

    payload keys:
      title (str), party (dict|None), period (dict|None),
      opening (num), closing (num), total_debit (num), total_credit (num),
      rows (list of dict), pcs_total (num|None)
    """
    title = str(payload.get("title") or "Ledger")
    party = payload.get("party") or {}
    period = payload.get("period") or {}
    opening = payload.get("opening") or 0
    closing = payload.get("closing") or 0
    total_debit = payload.get("total_debit") or 0
    total_credit = payload.get("total_credit") or 0
    rows: List[Dict[str, Any]] = payload.get("rows") or []
    pcs_total = payload.get("pcs_total")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=title,
    )

    styles = getSampleStyleSheet()
    # Override base fonts so inherited ParagraphStyles use DejaVu (₹ support)
    for _n in ("Normal", "Heading1", "Heading2", "Heading3", "BodyText", "Italic"):
        if _n in styles.byName:
            styles[_n].fontName = DEFAULT_FONT
    h_title = ParagraphStyle(
        "h_title",
        parent=styles["Heading1"],
        fontName=DEFAULT_FONT_BOLD,
        fontSize=16,
        leading=20,
        textColor=colors.black,
        alignment=2,  # right
    )
    h_meta = ParagraphStyle(
        "h_meta",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.black,
        alignment=2,
    )
    lbl = ParagraphStyle(
        "lbl",
        parent=styles["Normal"],
        fontName=DEFAULT_FONT_BOLD,
        fontSize=7,
        leading=9,
        textColor=colors.black,
    )
    lblv = ParagraphStyle(
        "lblv",
        parent=styles["Normal"],
        fontName=DEFAULT_FONT_BOLD,
        fontSize=10,
        leading=12,
        textColor=colors.black,
    )
    tbl_head = ParagraphStyle(
        "tbl_head",
        parent=styles["Normal"],
        fontName=DEFAULT_FONT_BOLD,
        fontSize=7.5,
        leading=10,
        textColor=colors.black,
    )
    tbl_cell = ParagraphStyle(
        "tbl_cell",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.black,
    )
    tbl_note = ParagraphStyle(
        "tbl_note",
        parent=styles["Normal"],
        fontSize=7,
        leading=9,
        textColor=colors.black,
    )

    story: List[Any] = []

    # ---- Header (title + period) ----
    period_str = ""
    if period and (period.get("startDate") or period.get("endDate")):
        period_str = (
            f"Period: <b>{_fmt_date(period.get('startDate'))} → "
            f"{_fmt_date(period.get('endDate'))}</b>"
        )
    printed_str = f"Printed: {_fmt_date(datetime.utcnow().isoformat())}"
    header_tbl = Table(
        [[
            "",
            [
                Paragraph(title, h_title),
                Paragraph(period_str, h_meta) if period_str else Spacer(1, 1),
                Paragraph(printed_str, h_meta),
            ],
        ]],
        colWidths=["*", 90 * mm],
    )
    header_tbl.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 1.4, colors.black),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(header_tbl)
    story.append(Spacer(1, 6))

    # ---- Party card ----
    if party:
        lines = [Paragraph("ACCOUNT OF", lbl), Paragraph(str(party.get("name") or "—"), lblv)]
        sub = []
        if party.get("phone"):
            sub.append(f"Phone: {party.get('phone')}")
        addr = ", ".join(
            [x for x in [party.get("city"), party.get("location"), party.get("address")] if x]
        )
        if addr:
            sub.append(addr)
        if party.get("gst_number"):
            sub.append(f"GST: {party.get('gst_number')}")
        if party.get("material_category"):
            sub.append(f"Category: {party.get('material_category')}")
        if sub:
            lines.append(
                Paragraph(
                    " · ".join(sub),
                    ParagraphStyle(
                        "party_sub",
                        parent=styles["Normal"],
                        fontSize=8,
                        leading=10,
                        textColor=colors.black,
                    ),
                )
            )
        party_tbl = Table([[lines]], colWidths=["*"])
        party_tbl.setStyle(
            TableStyle([
                ("BOX", (0, 0), (-1, -1), 0.6, colors.black),
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        story.append(party_tbl)
        story.append(Spacer(1, 8))

    # ---- Summary boxes ----
    def _box(label: str, value: str):
        return Table(
            [[Paragraph(label, lbl)], [Paragraph(value, lblv)]],
            colWidths=[40 * mm],
        )

    summary_row = [
        _box("OPENING", f"₹{_fmt_num(opening)} {_dr_cr(opening)}"),
        _box("TOTAL DEBIT", f"₹{_fmt_num(total_debit)}"),
        _box("TOTAL CREDIT", f"₹{_fmt_num(total_credit)}"),
        _box("CLOSING", f"₹{_fmt_num(closing)} {_dr_cr(closing)}"),
    ]
    sum_tbl = Table([summary_row], colWidths=["*"] * 4)
    sum_tbl.setStyle(
        TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.4, colors.black),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.black),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    story.append(sum_tbl)
    story.append(Spacer(1, 8))

    # ---- Transaction table ----
    data: List[List[Any]] = [[
        Paragraph("DATE", tbl_head),
        Paragraph("PARTICULARS", tbl_head),
        Paragraph("REFERENCE", tbl_head),
        Paragraph("DEBIT ₹", tbl_head),
        Paragraph("CREDIT ₹", tbl_head),
        Paragraph("BALANCE ₹", tbl_head),
    ]]

    # Opening row
    data.append([
        Paragraph("—", tbl_cell),
        Paragraph("<i>Opening balance</i>", tbl_cell),
        "",
        "",
        "",
        Paragraph(
            f"<b>{_fmt_num(opening)} {_dr_cr(opening)}</b>",
            tbl_cell,
        ),
    ])

    if not rows:
        data.append([
            Paragraph(
                "<i>No transactions in this period.</i>", tbl_cell
            ),
            "",
            "",
            "",
            "",
            "",
        ])
    else:
        for r in rows:
            particulars = str(r.get("particulars") or "—")
            notes = r.get("notes")
            part_cell = [Paragraph(particulars, tbl_cell)]
            if notes:
                part_cell.append(Paragraph(f"<i>{notes}</i>", tbl_note))
            debit = r.get("debit") or 0
            credit = r.get("credit") or 0
            balance = r.get("balance") or 0
            data.append([
                Paragraph(_fmt_date(r.get("when")), tbl_cell),
                part_cell,
                Paragraph(str(r.get("reference") or "—"), tbl_note),
                Paragraph(
                    _fmt_num(debit) if float(debit or 0) > 0 else "—",
                    tbl_cell,
                ),
                Paragraph(
                    _fmt_num(credit) if float(credit or 0) > 0 else "—",
                    tbl_cell,
                ),
                Paragraph(
                    f"<b>{_fmt_num(balance)} {_dr_cr(balance)}</b>",
                    tbl_cell,
                ),
            ])

    # Footer totals row
    data.append([
        Paragraph("<b>Period totals</b>", tbl_head),
        "",
        "",
        Paragraph(f"<b>₹{_fmt_num(total_debit)}</b>", tbl_cell),
        Paragraph(f"<b>₹{_fmt_num(total_credit)}</b>", tbl_cell),
        Paragraph(
            f"<b>₹{_fmt_num(closing)} {_dr_cr(closing)}</b>", tbl_cell
        ),
    ])

    col_widths = [22 * mm, "*", 28 * mm, 22 * mm, 22 * mm, 30 * mm]
    txn_tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl_style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("ALIGN", (3, 0), (5, -1), "RIGHT"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.white),
        ("ALIGN", (0, -1), (2, -1), "RIGHT"),
        ("SPAN", (0, -1), (2, -1)),
    ]
    # Handle "no rows" spanning
    if not rows:
        tbl_style_cmds.append(("SPAN", (0, 2), (-1, 2)))
        tbl_style_cmds.append(("ALIGN", (0, 2), (-1, 2), "CENTER"))
    txn_tbl.setStyle(TableStyle(tbl_style_cmds))
    story.append(txn_tbl)

    if pcs_total is not None:
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                f"Total pieces dispatched: <b>{pcs_total}</b>",
                ParagraphStyle(
                    "pcs",
                    parent=styles["Normal"],
                    fontSize=9,
                    leading=11,
                    textColor=colors.black,
                ),
            )
        )

    # ---- Signatures ----
    story.append(Spacer(1, 24))
    sig_tbl = Table(
        [[
            Paragraph(
                "____________________<br/>Authorised signature",
                ParagraphStyle(
                    "sig",
                    parent=styles["Normal"],
                    fontSize=9,
                    leading=12,
                    alignment=1,
                    textColor=colors.black,
                ),
            ),
            Paragraph(
                "____________________<br/>Receiver signature",
                ParagraphStyle(
                    "sig2",
                    parent=styles["Normal"],
                    fontSize=9,
                    leading=12,
                    alignment=1,
                    textColor=colors.black,
                ),
            ),
        ]],
        colWidths=["*", "*"],
    )
    sig_tbl.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(sig_tbl)

    doc.build(story, onFirstPage=_slip_page_border, onLaterPages=_slip_page_border)
    return buf.getvalue()


# ---------------------------------------------------------- Email
def _send_pdf_via_gmail(
    settings: Dict[str, Any],
    to_email: str,
    pdf_bytes: bytes,
    filename: str,
    subject: str,
    body_text: str,
) -> None:
    """Blocking SMTP send using the same Gmail credentials the backup
    feature uses. Runs in a worker thread — see share_ledger_email()."""
    user = settings.get("gmail_user") or ""
    pw = settings.get("gmail_app_password") or ""
    if not user or not pw:
        raise RuntimeError(
            "Gmail credentials are not configured. Ask an admin to fill "
            "them in Admin Settings → Backup & Restore first."
        )
    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)
    msg.add_attachment(
        pdf_bytes,
        maintype="application",
        subtype="pdf",
        filename=filename,
    )
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60, context=ctx) as s:
        s.login(user, pw)
        s.send_message(msg)


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


async def share_ledger_email(
    db,
    payload: Dict[str, Any],
    recipient_email: str,
) -> Dict[str, Any]:
    """Render the ledger PDF and email it to `recipient_email` using the
    Gmail credentials stored on the backup settings doc."""
    if not recipient_email or not _EMAIL_RE.match(recipient_email.strip()):
        raise ValueError("Please enter a valid email address")
    settings = await db.app_backup_settings.find_one(
        {"id": "default"}, {"_id": 0}
    )
    if not settings or not settings.get("gmail_user") or not settings.get(
        "gmail_app_password"
    ):
        raise RuntimeError(
            "Gmail credentials are not configured. Ask an admin to fill "
            "them in Admin Settings → Backup & Restore first."
        )

    pdf_bytes = render_ledger_pdf(payload)
    party_name = (payload.get("party") or {}).get("name") or "ledger"
    safe_party = re.sub(r"[^A-Za-z0-9_-]+", "-", party_name).strip("-") or "ledger"
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    filename = f"{safe_party}-ledger-{stamp}.pdf"

    title = payload.get("title") or "Ledger"
    period = payload.get("period") or {}
    period_str = ""
    if period.get("startDate") or period.get("endDate"):
        period_str = (
            f" ({_fmt_date(period.get('startDate'))} → "
            f"{_fmt_date(period.get('endDate'))})"
        )
    subject = f"{title} — {party_name}{period_str}"
    body = (
        f"Hi,\n\nPlease find attached the {title.lower()} for "
        f"{party_name}{period_str}.\n\n"
        f"— JK Products · Factory Order Management"
    )

    await asyncio.to_thread(
        _send_pdf_via_gmail,
        settings,
        recipient_email.strip(),
        pdf_bytes,
        filename,
        subject,
        body,
    )
    return {
        "ok": True,
        "sent_to": recipient_email.strip(),
        "filename": filename,
        "size_bytes": len(pdf_bytes),
    }


# ---------------------------------------------------------- WhatsApp
_PHONE_RE = re.compile(r"[^0-9]+")


def _normalize_phone(phone: str) -> str:
    """Meta expects an E.164-ish number WITHOUT the leading '+'.
    Accepts inputs like '+91 97800 00592', '9780000592', '919780000592'."""
    if not phone:
        raise ValueError("Phone number is required")
    digits = _PHONE_RE.sub("", str(phone))
    if not digits:
        raise ValueError("Please enter a valid phone number")
    # If user typed a 10-digit Indian mobile, prepend country code 91
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) < 10 or len(digits) > 15:
        raise ValueError("Phone number looks invalid (10–15 digits with country code)")
    return digits


def _upload_pdf_to_meta(
    token: str,
    phone_number_id: str,
    pdf_bytes: bytes,
    filename: str,
) -> str:
    """Upload the PDF as a media object and return the media_id.
    Meta's media upload accepts multipart/form-data."""
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{phone_number_id}/media"
    files = {
        "file": (filename, pdf_bytes, "application/pdf"),
    }
    data = {
        "messaging_product": "whatsapp",
        "type": "application/pdf",
    }
    resp = requests.post(
        url,
        headers={"Authorization": f"Bearer {token}"},
        files=files,
        data=data,
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Meta media upload failed ({resp.status_code}): {resp.text[:400]}"
        )
    j = resp.json()
    media_id = j.get("id")
    if not media_id:
        raise RuntimeError(f"Meta did not return a media id: {j}")
    return media_id


def _send_whatsapp_document(
    token: str,
    phone_number_id: str,
    to_number: str,
    media_id: str,
    filename: str,
    caption: str,
) -> Dict[str, Any]:
    """Send the uploaded document. This will succeed only inside the
    24-hour customer service window unless a pre-approved template is
    used. For messaging outside the window, we first fire a template
    (`hello_world`) to open the session."""
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{phone_number_id}/messages"
    body = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_number,
        "type": "document",
        "document": {
            "id": media_id,
            "filename": filename,
            "caption": caption[:1024] if caption else "",
        },
    }
    resp = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Meta send-document failed ({resp.status_code}): {resp.text[:400]}"
        )
    return resp.json()


def _send_whatsapp_template(
    token: str,
    phone_number_id: str,
    to_number: str,
    template_name: str = "hello_world",
    lang_code: str = "en_US",
) -> None:
    """Fire a pre-approved template to open the 24h session if needed."""
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{phone_number_id}/messages"
    body = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": lang_code},
        },
    }
    try:
        requests.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=30,
        )
    except Exception:
        # Best-effort — even if template fails we still try to send the
        # document. Some numbers already inside the 24h window won't
        # need this step at all.
        logger.warning("hello_world template send failed (non-fatal)")


async def share_ledger_whatsapp(
    payload: Dict[str, Any],
    recipient_phone: str,
) -> Dict[str, Any]:
    """Render the ledger PDF and deliver it via Meta WhatsApp Cloud API
    as a document message. Uses env vars META_WHATSAPP_TOKEN and
    META_PHONE_NUMBER_ID."""
    token = os.environ.get("META_WHATSAPP_TOKEN") or ""
    phone_number_id = os.environ.get("META_PHONE_NUMBER_ID") or ""
    if not token or not phone_number_id:
        raise RuntimeError(
            "WhatsApp is not configured. Ask an admin to fill "
            "META_WHATSAPP_TOKEN and META_PHONE_NUMBER_ID."
        )
    to_number = _normalize_phone(recipient_phone)
    pdf_bytes = render_ledger_pdf(payload)

    party_name = (payload.get("party") or {}).get("name") or "ledger"
    safe_party = re.sub(r"[^A-Za-z0-9_-]+", "-", party_name).strip("-") or "ledger"
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    filename = f"{safe_party}-ledger-{stamp}.pdf"

    title = payload.get("title") or "Ledger"
    period = payload.get("period") or {}
    period_str = ""
    if period.get("startDate") or period.get("endDate"):
        period_str = (
            f" ({_fmt_date(period.get('startDate'))} → "
            f"{_fmt_date(period.get('endDate'))})"
        )
    caption = f"{title} — {party_name}{period_str}"

    # 1) Open 24h session (best-effort)
    await asyncio.to_thread(
        _send_whatsapp_template,
        token,
        phone_number_id,
        to_number,
    )
    # 2) Upload PDF to Meta media
    media_id = await asyncio.to_thread(
        _upload_pdf_to_meta,
        token,
        phone_number_id,
        pdf_bytes,
        filename,
    )
    # 3) Send document
    result = await asyncio.to_thread(
        _send_whatsapp_document,
        token,
        phone_number_id,
        to_number,
        media_id,
        filename,
        caption,
    )
    return {
        "ok": True,
        "sent_to": to_number,
        "filename": filename,
        "size_bytes": len(pdf_bytes),
        "media_id": media_id,
        "wa_response": result,
    }


# =====================================================================
# Dispatch Slip PDF + share helpers
# =====================================================================
def _slip_page_border(canvas, doc):
    """Thick black border around the whole A5 page, 3mm in from the edge."""
    w, h = doc.pagesize
    canvas.saveState()
    canvas.setStrokeColor(colors.black)
    canvas.setLineWidth(1.5)
    canvas.rect(3 * mm, 3 * mm, w - 6 * mm, h - 6 * mm)
    canvas.restoreState()


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")


def number_to_words_in(num: Any) -> str:
    """Indian-system words: 10400 -> 'Ten Thousand Four Hundred'."""
    n = int(round(abs(float(num or 0))))
    if n == 0:
        return "Zero"
    parts: List[str] = []
    crore, n = divmod(n, 10000000)
    lakh, n = divmod(n, 100000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append(f"{number_to_words_in(crore)} Crore")
    if lakh:
        parts.append(f"{_two_words(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two_words(thousand)} Thousand")
    if n:
        h, r = divmod(n, 100)
        parts.append(" ".join(x for x in [f"{_ONES[h]} Hundred" if h else "", _two_words(r) if r else ""] if x))
    return " ".join(parts)


def render_slip_pdf(payload: Dict[str, Any]) -> bytes:
    """Build a print-friendly A5 PDF for a Dispatch Slip in the
    'ESTIMATE (S)' format. Mirrors SlipPreviewDialog.jsx.

    payload keys:
      slip_no, date, gr_number, gr_date, party (dict), transport_name,
      items (list), bill_amount, cash_amount, line_amount, grand_total,
      total_pcs, gst, private_mark, mark_label, bag_count, notes
    """
    import re as _re
    slip_no = str(payload.get("slip_no") or "—")
    date = payload.get("date")
    gr_number = payload.get("gr_number") or ""
    gr_date = payload.get("gr_date") or ""
    party = payload.get("party") or {}
    # Ludhiana parties skip GR number, private mark, and no. of bags.
    _hay = " | ".join([str(party.get(k) or "") for k in ("city", "location", "address")]).lower()
    _is_ludhiana = bool(_re.search(r"\bludhiana\b", _hay))
    transport_name = payload.get("transport_name") or ""
    items: List[Dict[str, Any]] = payload.get("items") or []
    bill_required = payload.get("bill_amount_required") is not False
    bill_amount = float(payload.get("bill_amount") or 0)
    cash_amount = float(payload.get("cash_amount") or 0)
    grand_total = float(payload.get("grand_total") or 0)
    gst = float(payload.get("gst") or 0)
    private_mark = payload.get("private_mark") or ""
    mark_label = payload.get("mark_label") or "Pvt.Mark"
    bag_count = payload.get("bag_count") or 0
    if _is_ludhiana:
        gr_number, gr_date, private_mark, bag_count = "", "", "", 0
    notes = payload.get("notes") or ""
    line_amount = float(payload.get("line_amount") or 0)
    esc = lambda v: html.escape(str(v))  # noqa: E731
    money = lambda v: f"{float(v or 0):,.2f}"  # noqa: E731

    buf = io.BytesIO()
    margin = 5 * mm
    doc = SimpleDocTemplate(
        buf, pagesize=A5,
        leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin,
        title=f"Dispatch Slip {slip_no}",
    )
    # Frame has 6pt padding on every side.
    W = A5[0] - 2 * margin - 12
    H = A5[1] - 2 * margin - 12 - 3  # small safety so the form never spills to page 2

    base = getSampleStyleSheet()["Normal"]

    def st(name, size=9, bold=False, align=0, leading=None):
        return ParagraphStyle(name, parent=base, fontName=DEFAULT_FONT_BOLD if bold else DEFAULT_FONT,
                              fontSize=size, leading=leading or size + 2.5, alignment=align, textColor=colors.black)

    s_title = st("e_title", 15, True)
    s_dup = st("e_dup", 8, True, 2)
    s_party = st("e_party", 11, True)
    s_bold = st("e_bold", 9, True)
    s_norm = st("e_norm", 8.5)
    s_head = st("e_head", 8.5, True, 1)
    s_cell = st("e_cell", 8.5)
    s_cell_b = st("e_cell_b", 8.5, True)
    s_cell_r = st("e_cell_r", 8.5, False, 2)
    s_cell_rb = st("e_cell_rb", 8.5, True, 2)
    s_cell_c = st("e_cell_c", 8.5, False, 1)
    s_big = st("e_big", 12, True)
    s_tot = st("e_tot", 9.5, True)
    s_tot_r = st("e_tot_r", 9.5, True, 2)
    s_gt = st("e_gt", 9.5, True)
    s_gt_r = st("e_gt_r", 10.5, True, 2)
    pad = [("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    LW = 1.2

    # ---- Title ----
    t_title = Table([[Paragraph("ESTIMATE (S)", s_title), Paragraph("Duplicate Copy", s_dup)]], colWidths=[W * 0.6, W * 0.4])
    t_title.setStyle(TableStyle(pad + [("BOX", (0, 0), (-1, -1), LW, colors.black), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))

    # ---- Party / Date ----
    party_cell = [Paragraph(f"M/S {esc(party.get('name') or '—').upper()}", s_party)]
    city = ", ".join([x for x in [party.get("city"), party.get("location")] if x])
    if city:
        party_cell.append(Paragraph(esc(city).upper(), s_bold))
    if party.get("address"):
        party_cell.append(Paragraph(esc(party.get("address")), s_norm))
    if party.get("phone"):
        party_cell.append(Paragraph(f"Ph: {esc(party.get('phone'))}", s_norm))
    date_cell = [Paragraph(f"Date: <font size='11.5'><b>{_fmt_date(date) if date else '—'}</b></font>", s_norm),
                 Paragraph(f"Slip No.: <b>{esc(slip_no)}</b>", s_norm)]
    t_party = Table([[party_cell, date_cell]], colWidths=[W - 48 * mm, 48 * mm])
    t_party.setStyle(TableStyle(pad + [("BOX", (0, 0), (-1, -1), LW, colors.black),
                                       ("LINEBEFORE", (1, 0), (1, 0), LW, colors.black),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP")]))

    # ---- Items ----
    cw = [11 * mm, None, 13 * mm, 15 * mm, 10 * mm, 22 * mm]
    cw[1] = W - sum(c for c in cw if c)
    rows: List[List[Any]] = [[Paragraph(h, s_head if h != "S.No." else st("e_sno", 7.5, True, 1)) for h in ("S.No.", "ITEM'S", "QTY.", "Rate", "Per", "AMT.")]]
    for i, it in enumerate(items, 1):
        qty = float(it.get("quantity") or 0)
        net = float(it.get("net_unit_price") or it.get("unit_price") or 0)
        line = float(it.get("line_value") or (net * qty))
        code = str(it.get("item_code") or "").strip()
        nm = esc(it.get("item_name") or "—")
        name_cell = [Paragraph(f"[{esc(code)}] {nm}" if code else nm, s_cell_b)]
        if it.get("description"):
            name_cell.append(Paragraph(esc(it.get("description")).upper(), s_cell_b))
        rows.append([Paragraph(str(i), s_cell_c), name_cell, Paragraph(f"<b>{_fmt_num(qty)}</b>", s_cell_rb),
                     Paragraph(f"{net:.2f}", s_cell_rb), Paragraph("PCS", st("e_cell_cb", 8.5, True, 1)), Paragraph(f"{line:.2f}", s_cell_rb)])

    def items_table(filler_h: float) -> Table:
        data = rows + ([["", "", "", "", "", ""]] if filler_h > 0 else [])
        heights = [None] * len(rows) + ([filler_h] if filler_h > 0 else [])
        t = Table(data, colWidths=cw, rowHeights=heights, repeatRows=1)
        t.setStyle(TableStyle(pad + [
            ("BOX", (0, 0), (-1, -1), LW, colors.black),
            ("LINEBELOW", (0, 0), (-1, 0), LW, colors.black),
            ("INNERGRID", (0, 0), (-1, 0), 0.6, colors.black),
            *[("LINEAFTER", (c, 0), (c, -1), 0.6, colors.black) for c in range(5)],
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (0, -1), 1), ("RIGHTPADDING", (0, 0), (0, -1), 1),
        ]))
        return t

    # ---- Footer: GR / transport / mark / bags + bill/cash | totals ----
    right_w = 47 * mm
    left_lines: List[Any] = []
    if not _is_ludhiana:
        gr_txt = esc(gr_number) if gr_number else "—"
        if gr_date:
            gr_txt += f"&nbsp;&nbsp;/&nbsp;&nbsp;{_fmt_date(gr_date)}"
        left_lines.append(Paragraph(f"G.R.No.&nbsp;&nbsp;{gr_txt}", s_norm))
    left_lines.append(Paragraph(f"Transport&nbsp;&nbsp;<b>{esc(transport_name or '—').upper()}</b>", s_norm))
    if not _is_ludhiana:
        left_lines.append(Paragraph(f"{esc(mark_label)}&nbsp;&nbsp;<font size='12'><b>{esc(private_mark or '—')}</b></font>", st("e_mark", 8.5, leading=15)))
        left_lines.append(Paragraph(f"Bags&nbsp;&nbsp;<b>{_fmt_num(bag_count) if bag_count else '—'}</b>", s_norm))
    left_rows: List[List[Any]] = [[left_lines]]
    if bill_required:
        bc = [[Paragraph("BILL AMOUNT", s_tot), Paragraph(money(bill_amount), s_tot_r)]]
        if cash_amount > 2:
            bc.append([Paragraph("CASH AMOUNT", s_tot), Paragraph(money(cash_amount), s_tot_r)])
        bct = Table(bc, colWidths=[(W - right_w) * 0.55, (W - right_w) * 0.45 - 10])
        bct.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                 ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        left_rows.append([bct])
    left_t = Table(left_rows, colWidths=[W - right_w])
    left_t.setStyle(TableStyle(pad + ([("LINEABOVE", (0, 1), (-1, 1), LW, colors.black)] if bill_required else [])))

    # No GST line when the party's price list does not need a bill amount.
    tot_rows = [[Paragraph("TOTAL", s_tot), Paragraph(money(line_amount), s_tot_r)]]
    if bill_required:
        tot_rows.append([Paragraph("GST", s_tot), Paragraph(money(gst), s_tot_r)])
    tot_rows.append([Paragraph("G.&nbsp;TOTAL", s_gt), Paragraph(money(grand_total), s_gt_r)])
    right_t = Table(tot_rows, colWidths=[right_w * 0.48, right_w * 0.52])
    right_t.setStyle(TableStyle(pad + [("LINEABOVE", (0, -1), (-1, -1), LW, colors.black)]))

    t_foot = Table([[left_t, right_t]], colWidths=[W - right_w, right_w])
    t_foot.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), LW, colors.black),
                                ("LINEBEFORE", (1, 0), (1, 0), LW, colors.black),
                                ("VALIGN", (0, 0), (0, 0), "TOP"), ("VALIGN", (1, 0), (1, 0), "BOTTOM"),
                                ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))

    words = [[Paragraph(f"Rs.{number_to_words_in(grand_total)} Only", s_cell)]]
    if notes:
        words.append([Paragraph(f"<b>Notes:</b> <i>{esc(notes)}</i>", s_norm)])
    t_words = Table(words, colWidths=[W])
    t_words.setStyle(TableStyle(pad + [("BOX", (0, 0), (-1, -1), LW, colors.black),
                                       ("LINEBELOW", (0, 0), (-1, -2), 0.6, colors.black)]))

    # Stretch the item columns so the form fills the A5 page (like the printed pad).
    used = sum(t.wrap(W, H)[1] for t in (t_title, t_party, t_foot, t_words))
    items_h = items_table(0).wrap(W, H)[1]
    filler = H - used - items_h
    story: List[Any] = [t_title, t_party, items_table(filler if filler > 4 else 0), t_foot, t_words]
    doc.build(story)
    return buf.getvalue()


async def share_slip_email(
    db,
    payload: Dict[str, Any],
    recipient_email: str,
) -> Dict[str, Any]:
    if not recipient_email or not _EMAIL_RE.match(recipient_email.strip()):
        raise ValueError("Please enter a valid email address")
    settings = await db.app_backup_settings.find_one(
        {"id": "default"}, {"_id": 0}
    )
    if not settings or not settings.get("gmail_user") or not settings.get(
        "gmail_app_password"
    ):
        raise RuntimeError(
            "Gmail credentials are not configured. Ask an admin to fill "
            "them in Admin Settings → Backup & Restore first."
        )

    pdf_bytes = render_slip_pdf(payload)
    party_name = (payload.get("party") or {}).get("name") or "party"
    safe_party = re.sub(r"[^A-Za-z0-9_-]+", "-", party_name).strip("-") or "party"
    slip_no = str(payload.get("slip_no") or "slip")
    safe_slip = re.sub(r"[^A-Za-z0-9_-]+", "-", slip_no).strip("-") or "slip"
    filename = f"dispatch-slip-{safe_slip}-{safe_party}.pdf"

    subject = f"Dispatch Slip #{slip_no} — {party_name}"
    body = (
        f"Hi,\n\nPlease find attached the dispatch slip #{slip_no} for "
        f"{party_name}.\n\n"
        f"— JK Products · Factory Order Management"
    )

    await asyncio.to_thread(
        _send_pdf_via_gmail,
        settings,
        recipient_email.strip(),
        pdf_bytes,
        filename,
        subject,
        body,
    )
    return {
        "ok": True,
        "sent_to": recipient_email.strip(),
        "filename": filename,
        "size_bytes": len(pdf_bytes),
    }


async def share_slip_whatsapp(
    payload: Dict[str, Any],
    recipient_phone: str,
) -> Dict[str, Any]:
    token = os.environ.get("META_WHATSAPP_TOKEN") or ""
    phone_number_id = os.environ.get("META_PHONE_NUMBER_ID") or ""
    if not token or not phone_number_id:
        raise RuntimeError(
            "WhatsApp is not configured. Ask an admin to fill "
            "META_WHATSAPP_TOKEN and META_PHONE_NUMBER_ID."
        )
    to_number = _normalize_phone(recipient_phone)
    pdf_bytes = render_slip_pdf(payload)

    party_name = (payload.get("party") or {}).get("name") or "party"
    safe_party = re.sub(r"[^A-Za-z0-9_-]+", "-", party_name).strip("-") or "party"
    slip_no = str(payload.get("slip_no") or "slip")
    safe_slip = re.sub(r"[^A-Za-z0-9_-]+", "-", slip_no).strip("-") or "slip"
    filename = f"dispatch-slip-{safe_slip}-{safe_party}.pdf"

    caption = f"Dispatch Slip #{slip_no} — {party_name}"

    await asyncio.to_thread(
        _send_whatsapp_template,
        token,
        phone_number_id,
        to_number,
    )
    media_id = await asyncio.to_thread(
        _upload_pdf_to_meta,
        token,
        phone_number_id,
        pdf_bytes,
        filename,
    )
    result = await asyncio.to_thread(
        _send_whatsapp_document,
        token,
        phone_number_id,
        to_number,
        media_id,
        filename,
        caption,
    )
    return {
        "ok": True,
        "sent_to": to_number,
        "filename": filename,
        "size_bytes": len(pdf_bytes),
        "media_id": media_id,
        "wa_response": result,
    }

