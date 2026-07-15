from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pdfplumber

from bank_reconciler.constants import (
    AMOUNT_RE,
    BANK_FINAL_STOP_TOKEN,
    BANK_HEADER_TOKEN,
    BANK_IGNORE_TOKEN,
    BANK_PAGE_STOP_TOKEN,
    DATE_RE,
    REFERENCE_RE,
    REFERENCE_WITH_STAR_RE,
)
from bank_reconciler.helpers import (
    find_word_sequence,
    group_words_into_lines,
    line_text,
    sequence_center,
)
from bank_reconciler.models import BankHeaderColumns, BankTransferRow, PdfWord
from bank_reconciler.normalise import collapse_whitespace, normalise_for_matching, normalise_word


def is_header(line: str) -> bool:
    return BANK_HEADER_TOKEN in normalise_for_matching(line)


def is_stop(line: str) -> bool:
    key = normalise_for_matching(line)
    return BANK_PAGE_STOP_TOKEN in key or BANK_FINAL_STOP_TOKEN in key


def is_ignored(line: str) -> bool:
    return BANK_IGNORE_TOKEN in normalise_for_matching(line)


def is_date(value: str) -> bool:
    return bool(DATE_RE.fullmatch(value))


def is_amount(value: str) -> bool:
    return bool(AMOUNT_RE.fullmatch(value))


def is_reference_1(value: str) -> bool:
    return bool(REFERENCE_RE.fullmatch(value))


def is_reference_2(value: str) -> bool:
    return bool(REFERENCE_WITH_STAR_RE.fullmatch(value))


def detect_header_columns(words: list[PdfWord]) -> BankHeaderColumns | None:
    normalised_words = [normalise_word(word.text).replace(" ", "") for word in words]

    ut_match = find_word_sequence(words, ["ut", "av", "konto"])
    inn_match = find_word_sequence(words, ["inn", "pa", "konto"])

    if ut_match is not None:
        ut_start, ut_end = ut_match
        ut_x = sequence_center(words, ut_start, ut_end)
    else:
        ut_index = next(
            (
                index
                for index, word in enumerate(normalised_words)
                if "utavkonto" in word
            ),
            None,
        )
        if ut_index is None:
            return None
        ut_x = words[ut_index].center

    if inn_match is not None:
        inn_start, inn_end = inn_match
        inn_x = sequence_center(words, inn_start, inn_end)
    else:
        inn_index = next(
            (
                index
                for index, word in enumerate(normalised_words)
                if "innpakonto" in word
            ),
            None,
        )
        if inn_index is None:
            return None
        inn_x = words[inn_index].center

    return BankHeaderColumns(
        ut_av_konto_x=ut_x,
        inn_pa_konto_x=inn_x,
    )


def parse_bank_transfer_line(
    words: list[PdfWord],
    *,
    page: int,
    line_number: int,
    header_columns: BankHeaderColumns | None,
) -> BankTransferRow | None:
    cleaned_tokens = [collapse_whitespace(word.text) for word in words if word.text]

    first_date_index = next(
        (index for index, token in enumerate(cleaned_tokens) if is_date(token)),
        None,
    )
    if first_date_index is None:
        return None

    bokfort_index = next(
        (
            index
            for index in range(first_date_index + 1, len(cleaned_tokens))
            if is_date(cleaned_tokens[index])
        ),
        None,
    )
    if bokfort_index is None:
        return None

    forklaring = collapse_whitespace(" ".join(cleaned_tokens[:first_date_index]))
    rentedato = cleaned_tokens[first_date_index]
    bokfort = cleaned_tokens[bokfort_index]

    middle_tokens = cleaned_tokens[first_date_index + 1 : bokfort_index]
    tail_tokens = cleaned_tokens[bokfort_index + 1 :]

    amounts = [token for token in middle_tokens if is_amount(token)]
    if len(amounts) != 1:
        return None

    if len(tail_tokens) < 1:
        return None

    referanse_1 = tail_tokens[0]
    referanse_2 = tail_tokens[1] if len(tail_tokens) > 1 else ""

    if not is_reference_1(referanse_1):
        return None

    if referanse_2 and not is_reference_2(referanse_2):
        return None

    amount = amounts[0]
    amount_word = next((word for word in words if word.text == amount), None)

    if amount_word is None:
        return None

    ut_av_konto = ""
    inn_pa_konto = ""

    if header_columns is None:
        ut_av_konto = amount
    elif amount_word.center < header_columns.amount_midpoint:
        ut_av_konto = amount
    else:
        inn_pa_konto = amount

    return BankTransferRow(
        page=page,
        line=line_number,
        forklaring=forklaring,
        rentedato=rentedato,
        ut_av_konto=ut_av_konto,
        inn_pa_konto=inn_pa_konto,
        bokfort=bokfort,
        referanse_1=referanse_1,
        referanse_2=referanse_2,
    )


def iter_bank_transfer_rows(pdf_path: Path, *, debug: bool = False):
    inside_statement_table = False
    header_columns: BankHeaderColumns | None = None

    with pdfplumber.open(pdf_path) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            raw_words = page.extract_words()
            lines = group_words_into_lines(raw_words)

            for line_number, words in enumerate(lines, start=1):
                line = line_text(words)

                if not line:
                    continue

                if is_header(line):
                    inside_statement_table = True
                    header_columns = detect_header_columns(words)

                    if debug:
                        print(f"DEBUG page={page_index} line={line_number}: header")
                        print(f"DEBUG header columns: {header_columns}")

                    continue

                if is_stop(line):
                    inside_statement_table = False

                    if debug:
                        print(f"DEBUG page={page_index} line={line_number}: stop")

                    continue

                if is_ignored(line):
                    if debug:
                        print(f"DEBUG page={page_index} line={line_number}: ignored")

                    continue

                if not inside_statement_table:
                    continue

                parsed = parse_bank_transfer_line(
                    words,
                    page=page_index,
                    line_number=line_number,
                    header_columns=header_columns,
                )

                if parsed is not None:
                    yield parsed
                elif debug:
                    print(
                        f"DEBUG page={page_index} line={line_number}: "
                        f"could not parse: {line!r}"
                    )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Parse bank statement rows from a PDF.")
    parser.add_argument("pdf", type=Path, help="Path to the bank statement PDF")
    parser.add_argument(
        "--mode",
        choices=("both",),
        default="both",
        help="Kept as the default mode from the exploration script.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print lines inside the statement table that could not be parsed.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    pdf_path = args.pdf.expanduser().resolve()

    if not pdf_path.exists():
        print(f"PDF not found: {pdf_path}", file=sys.stderr)
        return 1

    rows = list(iter_bank_transfer_rows(pdf_path, debug=args.debug))

    print(f"Parsed {len(rows)} rows from {pdf_path}:")

    for row in rows:
        print(row)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

