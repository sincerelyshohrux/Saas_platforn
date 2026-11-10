"""A5 PDF receipt (reportlab). Fonts must cover Uzbek Latin (oʻ, gʻ) and Cyrillic."""

from __future__ import annotations

import io
import logging
import os
from decimal import Decimal

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.core.dates import TASHKENT

from .models import Order

logger = logging.getLogger(__name__)

FONT_CANDIDATES = [
    (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
]
_FONTS: tuple[str, str] | None = None
UNITS = {
    "dona": "dona",
    "quti": "quti",
    "blok": "blok",
    "pachka": "pachka",
    "kg": "kg",
    "litr": "l",
    "metr": "m",
}


def _fonts() -> tuple[str, str]:
    global _FONTS
    if _FONTS:
        return _FONTS
    candidates = []
    regular, bold = getattr(settings, "RECEIPT_FONT_REGULAR", ""), getattr(settings, "RECEIPT_FONT_BOLD", "")
    if regular:
        candidates.append((regular, bold or regular))
    candidates += FONT_CANDIDATES
    for regular_path, bold_path in candidates:
        if os.path.exists(regular_path) and os.path.exists(bold_path):
            pdfmetrics.registerFont(TTFont("Receipt", regular_path))
            pdfmetrics.registerFont(TTFont("Receipt-Bold", bold_path))
            _FONTS = ("Receipt", "Receipt-Bold")
            return _FONTS
    logger.warning("No TTF font for receipts found; falling back to Helvetica (Uzbek letters may break)")
    _FONTS = ("Helvetica", "Helvetica-Bold")
    return _FONTS


def money(value: Decimal) -> str:
    sign = "−" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    grouped = f"{int(whole):,}".replace(",", " ")
    return f"{sign}{grouped}{'' if frac == '00' else ',' + frac} so'm"


def quantity(value: Decimal, unit: str) -> str:
    text = f"{value:f}".rstrip("0").rstrip(".") if "." in f"{value:f}" else f"{value:f}"
    return f"{text.replace('.', ',')} {UNITS.get(unit, unit)}"


def build_receipt(order: Order) -> bytes:
    regular, bold = _fonts()
    shop = order.shop
    customer = order.customer
    styles = {
        "title": ParagraphStyle("t", fontName=bold, fontSize=13, leading=16),
        "text": ParagraphStyle("x", fontName=regular, fontSize=8.5, leading=11),
        "small": ParagraphStyle("s", fontName=regular, fontSize=7.5, leading=9, textColor=colors.grey),
        "cell": ParagraphStyle("c", fontName=regular, fontSize=8, leading=10),
    }
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A5,
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=f"Buyurtma #{order.number}",
    )
    created = timezone.localtime(order.created_at, TASHKENT).strftime("%d.%m.%Y %H:%M")
    story = [
        Paragraph(shop.name, styles["title"]),
        Paragraph(
            " · ".join(part for part in (shop.address, shop.phone) if part) or "&nbsp;", styles["text"]
        ),
        Spacer(1, 4 * mm),
        Paragraph(f"<b>Buyurtma #{order.number}</b> &nbsp; {created}", styles["text"]),
        Paragraph(
            f"Mijoz: {customer.name}{' · ' + customer.phone if customer.phone else ''}", styles["text"]
        ),
        Spacer(1, 3 * mm),
    ]
    rows = [["Kod", "Nomi", "Miqdor", "Narx", "Summa"]]
    for item in order.items.all():
        name = item.product_name + (" (Bonus)" if item.is_bonus else "")
        rows.append(
            [
                item.product_code,
                Paragraph(name, styles["cell"]),
                quantity(item.quantity, item.unit),
                "Bonus" if item.is_bonus else money(item.unit_price),
                "0" if item.is_bonus else money(item.line_total),
            ]
        )
    table = Table(rows, colWidths=[18 * mm, 46 * mm, 20 * mm, 22 * mm, 22 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, 0), bold, 8),
                ("FONT", (0, 1), (-1, -1), regular, 8),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.lightgrey),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story += [table, Spacer(1, 3 * mm)]
    totals = [
        ["Jami:", money(order.total)],
        ["To'landi:", money(order.paid_amount)],
        ["Shu buyurtma qarzi:", money(order.debt_amount)],
    ]
    returns = list(order.returns.all())
    for order_return in returns:
        totals.append(
            [
                f"Qaytarish {order_return.number}:",
                money(-(order_return.total_value - order_return.charged_bonus_value)),
            ]
        )
    balance_label = "Yangi umumiy qarz:" if order.new_balance >= 0 else "Avans:"
    balance_value = order.new_balance if order.new_balance >= 0 else -order.new_balance
    totals += [
        ["Oldingi balans:", money(order.previous_balance)],
        [balance_label, money(balance_value)],
    ]
    totals_table = Table(totals, colWidths=[90 * mm, 38 * mm])
    totals_table.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, -1), regular, 9),
                ("FONT", (0, 0), (-1, 0), bold, 10),
                ("FONT", (0, len(totals) - 1), (-1, len(totals) - 1), bold, 10),
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                ("LINEABOVE", (0, len(totals) - 2), (-1, len(totals) - 2), 0.6, colors.black),
            ]
        )
    )
    story += [totals_table, Spacer(1, 6 * mm), Paragraph("Fiskal chek emas", styles["small"])]
    if order.status == "cancelled":
        story.insert(4, Paragraph("<b>BEKOR QILINGAN</b>", styles["text"]))
    doc.build(story)
    return buffer.getvalue()
