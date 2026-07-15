from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re


def collapse_whitespace(value: object) -> str:
    if value is None:
        return ""
    return " ".join(str(value).replace("\n", " ").split())


def normalise_for_matching(value: str) -> str:
    return (
        value.lower()
        .replace("å", "a")
        .replace("ø", "o")
        .replace("æ", "ae")
        .replace(" ", "")
        .replace(":", "")
        .strip()
    )


def normalise_word(value: str) -> str:
    return (
        value.lower()
        .replace("å", "a")
        .replace("ø", "o")
        .replace("æ", "ae")
        .replace(":", "")
        .strip()
    )


def normalise_amount(value: str, *, remove_negative: bool = False) -> str:
    amount = re.sub(r"\s+", "", value)
    amount = amount.replace("−", "-")

    if remove_negative and amount.startswith("-"):
        amount = amount[1:]

    return amount


def amount_to_decimal(value: str) -> Decimal | None:
    amount = normalise_amount(value)

    if not amount:
        return None

    amount = amount.replace(".", "").replace(",", ".")

    try:
        return Decimal(amount)
    except InvalidOperation:
        return None


def append_text(existing: str, extra: str) -> str:
    if not extra:
        return existing
    if not existing:
        return extra
    return collapse_whitespace(f"{existing} {extra}")
