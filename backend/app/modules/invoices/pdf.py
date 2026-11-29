"""Snapshot-only, network-free PDF renderer using embedded Cyrillic fonts."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle


@lru_cache(maxsize=1)
def fonts():
    folder = Path(__file__).with_name("fonts")
    pdfmetrics.registerFont(
        TTFont("InvoiceSans", str(folder / "LiberationSans-Regular.ttf"))
    )
    pdfmetrics.registerFont(
        TTFont("InvoiceSansBold", str(folder / "LiberationSans-Bold.ttf"))
    )
    pdfmetrics.registerFontFamily(
        "InvoiceSans", normal="InvoiceSans", bold="InvoiceSansBold"
    )


def render_invoice(invoice):
    fonts()
    out = BytesIO()
    style = ParagraphStyle(
        "body",
        fontName="InvoiceSans",
        fontSize=9,
        leading=13,
        spaceAfter=5,
        wordWrap="CJK",
    )
    title = ParagraphStyle(
        "title",
        parent=style,
        fontName="InvoiceSansBold",
        fontSize=19,
        leading=24,
        spaceAfter=14,
    )
    small = ParagraphStyle("small", parent=style, fontSize=8, leading=11)
    right = ParagraphStyle(
        "right",
        parent=style,
        alignment=TA_RIGHT,
        fontName="InvoiceSansBold",
        fontSize=13,
        leading=18,
    )

    def p(value, chosen=style):
        return Paragraph(escape(str(value or "")).replace("\n", "<br/>"), chosen)

    company = invoice.company_snapshot
    customer = invoice.billing_snapshot
    story = [
        p(f"Счёт № {invoice.invoice_number}", title),
        p(f"Дата выставления: {invoice.issue_date.isoformat()}"),
        p(
            f'Срок оплаты: {invoice.due_date.isoformat() if invoice.due_date else "не указан"}'
        ),
        Spacer(1, 5 * mm),
    ]
    for heading, data in [("Поставщик", company), ("Покупатель", customer)]:
        story.extend(
            [
                p(
                    heading,
                    ParagraphStyle(heading, parent=style, fontName="InvoiceSansBold"),
                ),
                p(
                    data.get("legal_name")
                    or data.get("company_name")
                    or data.get("display_name")
                ),
            ]
        )
        for key, label in [
            ("tax_id", "Налоговый номер"),
            ("address", "Адрес"),
            ("phone", "Телефон"),
            ("email", "Email"),
        ]:
            if data.get(key):
                story.append(p(f"{label}: {data[key]}"))
        if heading == "Поставщик":
            bank = company.get("bank_details") or {}
            bank_labels = {
                "bank_name": "Банк",
                "bic": "БИК",
                "settlement_account": "Расчётный счёт",
                "correspondent_account": "Корреспондентский счёт",
            }
            if any(bank.values()):
                story.append(p("Банковские реквизиты поставщика", small))
            for key, label in bank_labels.items():
                if bank.get(key):
                    story.append(p(f"{label}: {bank[key]}", small))
        story.append(Spacer(1, 3 * mm))
    story.append(Spacer(1, 5 * mm))
    rows = [[p(v, small) for v in ["№", "Наименование", "Кол-во", "Цена", "Сумма"]]]
    for i, item in enumerate(invoice.items, 1):
        rows.append(
            [
                p(str(i), small),
                p(item.description),
                p(format(item.quantity, ".3f"), small),
                p(format(item.unit_price, ".2f"), small),
                p(format(item.line_total, ".2f"), small),
            ]
        )
    table = Table(
        rows,
        colWidths=[10 * mm, 85 * mm, 21 * mm, 29 * mm, 29 * mm],
        repeatRows=1,
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef1")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#ccd5da")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.extend(
        [
            table,
            Spacer(1, 6 * mm),
            p(f"Итого: {invoice.total:.2f} {invoice.currency}", right),
        ]
    )
    if invoice.notes:
        story.extend([Spacer(1, 5 * mm), p(invoice.notes)])

    def footer(canvas, document):
        canvas.setFont("InvoiceSans", 8)
        canvas.setFillColor(colors.HexColor("#52616a"))
        canvas.drawString(18 * mm, 12 * mm, invoice.invoice_number)
        canvas.drawRightString(192 * mm, 12 * mm, f"Страница {document.page}")

    SimpleDocTemplate(
        out,
        pagesize=(210 * mm, 297 * mm),
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=f"Счёт {invoice.invoice_number}",
        author=company["company_name"],
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
