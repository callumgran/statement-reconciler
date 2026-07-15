from __future__ import annotations

import argparse
import sys
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path

from bank_reconciler.export import write_reconciliation_csv, write_reconciliation_pdf
from bank_reconciler.models import (
    BankTransferRow,
    LedgerRow,
    ReconciliationMatch,
    ReconciliationResult,
)
from bank_reconciler.normalise import amount_to_decimal
from bank_reconciler.parsers.bank_pdf import iter_bank_transfer_rows
from bank_reconciler.parsers.ledger_pdf import iter_ledger_rows


BankIndex = dict[Decimal, deque[BankTransferRow]]


def bank_incoming_amount(row: BankTransferRow) -> Decimal | None:
    return amount_to_decimal(row.inn_pa_konto)


def bank_outgoing_amount(row: BankTransferRow) -> Decimal | None:
    return amount_to_decimal(row.ut_av_konto)


def ledger_debet_amount(row: LedgerRow) -> Decimal | None:
    return amount_to_decimal(row.debet)


def ledger_kredit_amount(row: LedgerRow) -> Decimal | None:
    return amount_to_decimal(row.kredit)


def index_bank_rows(bank_rows: list[BankTransferRow]) -> tuple[BankIndex, BankIndex]:
    incoming: BankIndex = defaultdict(deque)
    outgoing: BankIndex = defaultdict(deque)

    for row in bank_rows:
        inn_pa_konto = bank_incoming_amount(row)
        ut_av_konto = bank_outgoing_amount(row)

        if inn_pa_konto is not None:
            incoming[inn_pa_konto].append(row)

        if ut_av_konto is not None:
            outgoing[ut_av_konto].append(row)

    return incoming, outgoing


def reconcile_rows(
    bank_rows: list[BankTransferRow],
    ledger_rows: list[LedgerRow],
) -> ReconciliationResult:
    bank_incoming, bank_outgoing = index_bank_rows(bank_rows)

    matched: list[ReconciliationMatch] = []
    matched_bank_row_ids: set[int] = set()
    ledger_without_bank_match: list[LedgerRow] = []

    for ledger_row in ledger_rows:
        debet = ledger_debet_amount(ledger_row)
        kredit = ledger_kredit_amount(ledger_row)

        if debet is not None:
            bank_match = _pop_match(bank_incoming, debet)
            if bank_match is None:
                ledger_without_bank_match.append(ledger_row)
                continue

            matched_bank_row_ids.add(id(bank_match))
            matched.append(
                ReconciliationMatch(
                    direction="debet",
                    amount=debet,
                    ledger_row=ledger_row,
                    bank_row=bank_match,
                )
            )
            continue

        if kredit is not None:
            bank_match = _pop_match(bank_outgoing, kredit)
            if bank_match is None:
                ledger_without_bank_match.append(ledger_row)
                continue

            matched_bank_row_ids.add(id(bank_match))
            matched.append(
                ReconciliationMatch(
                    direction="kredit",
                    amount=kredit,
                    ledger_row=ledger_row,
                    bank_row=bank_match,
                )
            )
            continue

        ledger_without_bank_match.append(ledger_row)

    bank_without_ledger_match = [
        row for row in bank_rows if id(row) not in matched_bank_row_ids
    ]

    return ReconciliationResult(
        matched=matched,
        ledger_without_bank_match=ledger_without_bank_match,
        bank_without_ledger_match=bank_without_ledger_match,
    )


def _pop_match(index: BankIndex, amount: Decimal) -> BankTransferRow | None:
    candidates = index.get(amount)

    if not candidates:
        return None

    return candidates.popleft()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Match bank rows against ledger rows.")
    parser.add_argument("bank_pdf", type=Path, help="Path to the bank statement PDF")
    parser.add_argument("ledger_pdf", type=Path, help="Path to the internal ledger PDF")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable parser debug output while reading PDFs.",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        help="Optional path for exporting unmatched rows as CSV.",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        help="Optional path for exporting unmatched rows as a PDF report.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    bank_pdf = args.bank_pdf.expanduser().resolve()
    ledger_pdf = args.ledger_pdf.expanduser().resolve()

    if not bank_pdf.exists():
        print(f"Bank PDF not found: {bank_pdf}", file=sys.stderr)
        return 1

    if not ledger_pdf.exists():
        print(f"Ledger PDF not found: {ledger_pdf}", file=sys.stderr)
        return 1

    bank_rows = list(iter_bank_transfer_rows(bank_pdf, debug=args.debug))
    ledger_rows = list(iter_ledger_rows(ledger_pdf, debug=args.debug))
    result = reconcile_rows(bank_rows, ledger_rows)

    print(f"Bank rows: {len(bank_rows)}")
    print(f"Ledger rows: {len(ledger_rows)}")
    print(f"Matched rows: {len(result.matched)}")
    print(f"Ledger rows missing in bank: {len(result.ledger_without_bank_match)}")
    print(f"Bank rows missing in ledger: {len(result.bank_without_ledger_match)}")

    print("\n--- Ledger rows missing in bank ---")
    for row in result.ledger_without_bank_match:
        print(row)

    print("\n--- Bank rows missing in ledger ---")
    for row in result.bank_without_ledger_match:
        print(row)

    if args.csv:
        csv_path = args.csv.expanduser().resolve()
        write_reconciliation_csv(csv_path, result)
        print(f"\nWrote unmatched rows to: {csv_path}")

    if args.pdf:
        pdf_path = args.pdf.expanduser().resolve()
        write_reconciliation_pdf(pdf_path, result)
        print(f"\nWrote unmatched rows to: {pdf_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
