from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pdfplumber

from bank_reconciler.constants import (
    LEDGER_HEADER_WORDS,
    LEDGER_ROW_START_KONTO,
    LEDGER_STOP_RE,
    PAGE_MARKER_RE,
)
from bank_reconciler.helpers import group_words_into_lines, line_text
from bank_reconciler.models import LedgerColumns, LedgerRow, PdfWord
from bank_reconciler.normalise import (
    append_text,
    collapse_whitespace,
    normalise_amount,
    normalise_for_matching,
    normalise_word,
)


def is_header(line: str) -> bool:
    key = normalise_for_matching(line)

    has_required_words = all(word in key for word in LEDGER_HEADER_WORDS)
    has_description = "beskrivels" in key or "beskrivelse" in key

    return has_required_words and has_description


def is_page_marker(line: str) -> bool:
    return bool(PAGE_MARKER_RE.fullmatch(line.strip()))


def is_stop(line: str) -> bool:
    return bool(LEDGER_STOP_RE.search(line.strip()))


def find_header_word(words: list[PdfWord], expected: str) -> PdfWord | None:
    expected = normalise_word(expected).replace("/", "")

    return next(
        (
            word
            for word in words
            if normalise_word(word.text).replace("/", "") == expected
        ),
        None,
    )


def detect_ledger_columns(words: list[PdfWord]) -> LedgerColumns | None:
    konto = find_header_word(words, "konto")
    kontobeskrivelse = find_header_word(words, "kontobeskrivelse")
    bilagsdato = find_header_word(words, "bilagsdato")
    bilagsnr = find_header_word(words, "bilagsnr")
    bilagstype = find_header_word(words, "bilagstype")
    debet = find_header_word(words, "debet")
    kredit = find_header_word(words, "kredit")
    prosjekt_ordre = find_header_word(words, "prosjekt/ordre")

    beskrivelse = next(
        (
            word
            for word in words
            if normalise_word(word.text).startswith("beskrivels")
        ),
        None,
    )

    required = [
        konto,
        kontobeskrivelse,
        bilagsdato,
        bilagsnr,
        bilagstype,
        beskrivelse,
        debet,
        kredit,
    ]

    if any(word is None for word in required):
        return None

    if prosjekt_ordre is not None:
        content_right_x = (kredit.center + prosjekt_ordre.center) / 2
    else:
        content_right_x = float("inf")

    return LedgerColumns(
        konto_x=konto.center,
        kontobeskrivelse_x=kontobeskrivelse.center,
        bilagsdato_x=bilagsdato.center,
        bilagsnr_x=bilagsnr.center,
        bilagstype_x=bilagstype.center,
        beskrivelse_x=beskrivelse.center,
        debet_x=debet.center,
        kredit_x=kredit.center,
        content_right_x=content_right_x,
    )


def build_column_boundaries(columns: LedgerColumns) -> list[tuple[str, float, float]]:
    ordered = columns.ordered
    boundaries: list[tuple[str, float, float]] = []

    for index, (name, center) in enumerate(ordered):
        if index == 0:
            left = float("-inf")
        else:
            left = (ordered[index - 1][1] + center) / 2

        if index == len(ordered) - 1:
            right = columns.content_right_x
        else:
            right = (center + ordered[index + 1][1]) / 2

        boundaries.append((name, left, right))

    return boundaries


def column_for_word(word: PdfWord, columns: LedgerColumns) -> str | None:
    for name, left, right in build_column_boundaries(columns):
        if left <= word.center < right:
            return name

    return None


def parse_ledger_physical_line(
    words: list[PdfWord],
    *,
    page: int,
    line_number: int,
    columns: LedgerColumns,
) -> LedgerRow | None:
    values = {
        "konto": [],
        "kontobeskrivelse": [],
        "bilagsdato": [],
        "bilagsnr": [],
        "bilagstype": [],
        "beskrivelse": [],
        "debet": [],
        "kredit": [],
    }

    for word in words:
        column = column_for_word(word, columns)
        if column is not None:
            values[column].append(word.text)

    collapsed = {
        key: collapse_whitespace(" ".join(value))
        for key, value in values.items()
    }

    if not any(collapsed.values()):
        return None

    return LedgerRow(
        page=page,
        line=line_number,
        konto=collapsed["konto"],
        kontobeskrivelse=collapsed["kontobeskrivelse"],
        bilagsdato=collapsed["bilagsdato"],
        bilagsnr=collapsed["bilagsnr"],
        bilagstype=collapsed["bilagstype"],
        beskrivelse=collapsed["beskrivelse"],
        debet=normalise_amount(collapsed["debet"]),
        kredit=normalise_amount(collapsed["kredit"], remove_negative=True),
    )


def is_new_ledger_row(row: LedgerRow) -> bool:
    return row.konto == LEDGER_ROW_START_KONTO


def merge_continuation_row(current: LedgerRow, continuation: LedgerRow) -> LedgerRow:
    kontobeskrivelse_extra = continuation.kontobeskrivelse

    if continuation.konto and continuation.konto != LEDGER_ROW_START_KONTO:
        kontobeskrivelse_extra = append_text(
            kontobeskrivelse_extra,
            continuation.konto,
        )

    return LedgerRow(
        page=current.page,
        line=current.line,
        konto=current.konto,
        kontobeskrivelse=append_text(
            current.kontobeskrivelse,
            kontobeskrivelse_extra,
        ),
        bilagsdato=append_text(current.bilagsdato, continuation.bilagsdato),
        bilagsnr=append_text(current.bilagsnr, continuation.bilagsnr),
        bilagstype=append_text(current.bilagstype, continuation.bilagstype),
        beskrivelse=append_text(current.beskrivelse, continuation.beskrivelse),
        debet=normalise_amount(
            append_text(current.debet, continuation.debet),
        ),
        kredit=normalise_amount(
            append_text(current.kredit, continuation.kredit),
            remove_negative=True,
        ),
    )


def iter_ledger_rows(pdf_path: Path, *, debug: bool = False):
    columns: LedgerColumns | None = None
    current_row: LedgerRow | None = None

    with pdfplumber.open(pdf_path) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            raw_words = page.extract_words()
            lines = group_words_into_lines(raw_words)

            if not lines:
                if debug:
                    print(f"DEBUG page={page_index}: empty page skipped")
                continue

            page_is_active = False

            for line_number, words in enumerate(lines, start=1):
                line = line_text(words)

                if not line:
                    continue

                if is_page_marker(line):
                    continue

                if is_header(line):
                    detected_columns = detect_ledger_columns(words)

                    if detected_columns is None:
                        page_is_active = False

                        if debug:
                            print(
                                f"DEBUG page={page_index} line={line_number}: "
                                f"header found but columns could not be detected"
                            )

                        continue

                    columns = detected_columns
                    page_is_active = True

                    if debug:
                        print(f"DEBUG page={page_index} line={line_number}: header")
                        print(f"DEBUG columns: {columns}")

                    continue

                if not page_is_active:
                    if debug:
                        print(
                            f"DEBUG page={page_index} line={line_number}: "
                            f"skipped because page has no full ledger header: {line!r}"
                        )
                    continue

                if is_stop(line):
                    page_is_active = False

                    if current_row is not None:
                        yield current_row
                        current_row = None

                    if debug:
                        print(f"DEBUG page={page_index} line={line_number}: stop")

                    continue

                if columns is None:
                    continue

                physical_row = parse_ledger_physical_line(
                    words,
                    page=page_index,
                    line_number=line_number,
                    columns=columns,
                )

                if physical_row is None:
                    continue

                if is_new_ledger_row(physical_row):
                    if current_row is not None:
                        yield current_row

                    current_row = physical_row

                elif current_row is not None:
                    current_row = merge_continuation_row(current_row, physical_row)

                elif debug:
                    print(
                        f"DEBUG page={page_index} line={line_number}: "
                        f"continuation before first row: {line!r}"
                    )

        if current_row is not None:
            yield current_row


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Parse internal ledger rows from a PDF.")
    parser.add_argument("pdf", type=Path, help="Path to the internal ledger PDF")
    parser.add_argument(
        "--mode",
        choices=("both",),
        default="both",
        help="Kept as the default mode from the bank parser.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print parser decisions while reading the PDF.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    pdf_path = args.pdf.expanduser().resolve()

    if not pdf_path.exists():
        print(f"PDF not found: {pdf_path}", file=sys.stderr)
        return 1

    rows = list(iter_ledger_rows(pdf_path, debug=args.debug))

    print(f"Parsed {len(rows)} rows from {pdf_path}:")

    for row in rows:
        print(row)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

