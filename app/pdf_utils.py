from datetime import date
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BANK_NAME = "FAST API"


def money(value):
    return f"{value:,.2f}"


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.drawString(15 * mm, 10 * mm, "This is a computer-generated statement.")
    canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_statement_pdf(
    user, from_date, to_date, opening, closing, total_credit, total_debit, transactions
):
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=18 * mm,
        title=f"{BANK_NAME} Account Statement",
    )
    styles = getSampleStyleSheet()
    bank_style = ParagraphStyle("bank", parent=styles["Title"], fontSize=24, alignment=0)
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=8, leading=10)

    story = [
        Paragraph(BANK_NAME, bank_style),
        Paragraph("Account Statement", styles["Heading2"]),
        Spacer(1, 6),
    ]

    details = Table(
        [
            ["Account holder", user.name],
            ["Address", Paragraph(user.address, styles["Normal"])],
            ["Account number", user.account_number],
            ["Statement period", f"{from_date:%d %b %Y} to {to_date:%d %b %Y}"],
            ["Generated on", f"{date.today():%d %b %Y}"],
        ],
        colWidths=[40 * mm, 140 * mm],
    )
    details.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story += [details, Spacer(1, 10)]

    summary = Table(
        [
            ["Opening balance", "Total credits", "Total debits", "Closing balance"],
            [money(opening), money(total_credit), money(total_debit), money(closing)],
        ],
        colWidths=[45 * mm] * 4,
    )
    summary.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1c3f6e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ]
        )
    )
    story += [summary, Spacer(1, 12)]

    rows = [["Date", "Description", "Type", "Amount (INR)", "Balance (INR)"]]
    for t in transactions:
        rows.append(
            [
                f"{t.created_at:%d %b %Y}",
                Paragraph(t.description or "-", small),
                t.type.value.title(),
                money(t.amount),
                money(t.balance_after),
            ]
        )
    if not transactions:
        rows.append(["", "No transactions in this period", "", "", ""])

    table = Table(
        rows,
        colWidths=[25 * mm, 65 * mm, 22 * mm, 34 * mm, 34 * mm],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1c3f6e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (3, 0), (4, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f3f6fa")],
                ),
            ]
        )
    )
    story.append(table)

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()