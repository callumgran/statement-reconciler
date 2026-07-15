from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(slots=True)
class PdfWord:
    text: str
    x0: float
    x1: float
    top: float

    @property
    def center(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass(slots=True)
class BankHeaderColumns:
    ut_av_konto_x: float
    inn_pa_konto_x: float

    @property
    def amount_midpoint(self) -> float:
        return (self.ut_av_konto_x + self.inn_pa_konto_x) / 2


@dataclass(slots=True)
class LedgerColumns:
    konto_x: float
    kontobeskrivelse_x: float
    bilagsdato_x: float
    bilagsnr_x: float
    bilagstype_x: float
    beskrivelse_x: float
    debet_x: float
    kredit_x: float
    content_right_x: float

    @property
    def ordered(self) -> list[tuple[str, float]]:
        return [
            ("konto", self.konto_x),
            ("kontobeskrivelse", self.kontobeskrivelse_x),
            ("bilagsdato", self.bilagsdato_x),
            ("bilagsnr", self.bilagsnr_x),
            ("bilagstype", self.bilagstype_x),
            ("beskrivelse", self.beskrivelse_x),
            ("debet", self.debet_x),
            ("kredit", self.kredit_x),
        ]


@dataclass(slots=True)
class BankTransferRow:
    page: int
    line: int
    forklaring: str
    rentedato: str
    ut_av_konto: str
    inn_pa_konto: str
    bokfort: str
    referanse_1: str
    referanse_2: str


@dataclass(slots=True)
class LedgerRow:
    page: int
    line: int
    konto: str
    kontobeskrivelse: str
    bilagsdato: str
    bilagsnr: str
    bilagstype: str
    beskrivelse: str
    debet: str
    kredit: str


@dataclass(slots=True)
class Transaction:
    source: str
    date: str
    amount: Decimal
    description: str
    reference: str
    raw: BankTransferRow | LedgerRow


@dataclass(slots=True)
class ReconciliationMatch:
    direction: str
    amount: Decimal
    ledger_row: LedgerRow
    bank_row: BankTransferRow


@dataclass(slots=True)
class ReconciliationResult:
    matched: list[ReconciliationMatch]
    ledger_without_bank_match: list[LedgerRow]
    bank_without_ledger_match: list[BankTransferRow]
