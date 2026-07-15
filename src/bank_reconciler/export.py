from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from bank_reconciler.models import BankTransferRow, LedgerRow, ReconciliationResult
from bank_reconciler.normalise import amount_to_decimal


def write_reconciliation_csv(path: Path, result: ReconciliationResult) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as output:
        writer = csv.writer(output)
        writer.writerow(
            [
                "missing_from",
                "direction",
                "amount",
                "page",
                "line",
                "date",
                "description",
                "reference",
                "raw_row",
            ]
        )

        for row in result.ledger_without_bank_match:
            writer.writerow(_ledger_missing_row(row))

        for row in result.bank_without_ledger_match:
            writer.writerow(_bank_missing_row(row))


def write_reconciliation_pdf(path: Path, result: ReconciliationResult) -> None:
    document = SimpleDocTemplate(
        str(path),
        pagesize=landscape(A4),
        rightMargin=24,
        leftMargin=24,
        topMargin=24,
        bottomMargin=24,
    )

    styles = getSampleStyleSheet()
    title_style = styles["Heading1"]
    section_style = styles["Heading2"]
    cell_style = styles["BodyText"]
    cell_style.fontSize = 7
    cell_style.leading = 8

    story = [
        Paragraph("Avstemming bank mot hovedbok", title_style),
        Spacer(1, 12),
        Paragraph("Poster i hovedbok som mangler i bank", section_style),
        _ledger_missing_table(result.ledger_without_bank_match, cell_style),
        PageBreak(),
        Paragraph("Poster i bank som mangler i hovedbok", section_style),
        _bank_missing_table(result.bank_without_ledger_match, cell_style),
    ]

    document.build(story)


def _ledger_missing_table(rows: list[LedgerRow], cell_style) -> Table:
    data = [
        [
            "Konto",
            "Kontobeskrivelse",
            "Bilagsdato",
            "Bilagsnr",
            "Bilagstype",
            "Beskrivelse",
            "Debet",
            "Kredit",
        ]
    ]

    for row in rows:
        data.append(
            [
                _cell(row.konto, cell_style),
                _cell(row.kontobeskrivelse, cell_style),
                _cell(row.bilagsdato, cell_style),
                _cell(row.bilagsnr, cell_style),
                _cell(row.bilagstype, cell_style),
                _cell(row.beskrivelse, cell_style),
                _cell(row.debet, cell_style),
                _cell(row.kredit, cell_style),
            ]
        )

    return _styled_table(
        data,
        col_widths=[42, 110, 58, 52, 54, 300, 70, 70],
    )


def _bank_missing_table(rows: list[BankTransferRow], cell_style) -> Table:
    data = [
        [
            "Forklaring",
            "Rentedato",
            "Ut av konto",
            "Inn på konto",
            "Bokført",
            "Referanse",
        ]
    ]

    for row in rows:
        data.append(
            [
                _cell(row.forklaring, cell_style),
                _cell(row.rentedato, cell_style),
                _cell(row.ut_av_konto, cell_style),
                _cell(row.inn_pa_konto, cell_style),
                _cell(row.bokfort, cell_style),
                _cell(_bank_reference(row), cell_style),
            ]
        )

    return _styled_table(
        data,
        col_widths=[330, 60, 80, 80, 60, 130],
    )


def _styled_table(data: list[list[object]], col_widths: list[int]) -> Table:
    table = Table(data, colWidths=col_widths, repeatRows=1)

    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )

    return table


def _cell(value: str, cell_style) -> Paragraph:
    safe_value = value if value else ""
    return Paragraph(safe_value, cell_style)


def _bank_reference(row: BankTransferRow) -> str:
    return " ".join(
        reference
        for reference in [row.referanse_1, row.referanse_2]
        if reference
    )


def _ledger_missing_row(row: LedgerRow) -> list[str]:
    direction = "debet" if row.debet else "kredit"
    amount = amount_to_decimal(row.debet or row.kredit)

    return [
        "bank",
        direction,
        _format_decimal(amount),
        str(row.page),
        str(row.line),
        row.bilagsdato,
        row.beskrivelse,
        row.bilagsnr,
        repr(row),
    ]


def _bank_missing_row(row: BankTransferRow) -> list[str]:
    direction = "inn_pa_konto" if row.inn_pa_konto else "ut_av_konto"
    amount = amount_to_decimal(row.inn_pa_konto or row.ut_av_konto)

    return [
        "ledger",
        direction,
        _format_decimal(amount),
        str(row.page),
        str(row.line),
        row.rentedato,
        row.forklaring,
        _bank_reference(row),
        repr(row),
    ]


def _format_decimal(value: Decimal | None) -> str:
    if value is None:
        return ""

    return str(value).replace(".", ",")