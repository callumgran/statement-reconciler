from __future__ import annotations

import re


BANK_HEADER_TOKEN = "forklaringrentedatoutavkontoinnpakontobokfortreferanse"
BANK_PAGE_STOP_TOKEN = "overforttilnesteside"
BANK_FINAL_STOP_TOKEN = "kostnadervedbrukavbanktjenester"
BANK_IGNORE_TOKEN = "overfortfraforrigeside"

LEDGER_HEADER_WORDS = {
    "konto",
    "kontobeskrivelse",
    "bilagsdato",
    "bilagsnr",
    "bilagstype",
    "debet",
    "kredit",
}

LEDGER_ROW_START_KONTO = "1921"

PAGE_MARKER_RE = re.compile(r"^-\s*side\s+\d+\s*-$", re.IGNORECASE)
LEDGER_STOP_RE = re.compile(r"\bkonto:\s*(?:\d+|x+)", re.IGNORECASE)

DATE_RE = re.compile(r"^\d{4}$")
AMOUNT_RE = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d{2}$|^-?\d+,\d{2}$")
REFERENCE_RE = re.compile(r"^\d+$")
REFERENCE_WITH_STAR_RE = re.compile(r"^[\d*]+$")