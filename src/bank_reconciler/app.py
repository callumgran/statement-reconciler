from __future__ import annotations

import os
import subprocess
import sys
import traceback
from pathlib import Path
from tkinter import Tk, StringVar, filedialog, messagebox
from tkinter import ttk

from bank_reconciler.export import write_reconciliation_pdf
from bank_reconciler.parsers.bank_pdf import iter_bank_transfer_rows
from bank_reconciler.parsers.ledger_pdf import iter_ledger_rows
from bank_reconciler.reconcile import reconcile_rows


class BankReconcilerApp:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title("Bank Reconciler")
        self.root.geometry("680x260")
        self.root.minsize(620, 240)

        self.bank_pdf = StringVar()
        self.ledger_pdf = StringVar()
        self.status = StringVar(value="Choose a bank PDF and a ledger PDF.")

        self._build_ui()

    def _build_ui(self) -> None:
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill="both", expand=True)

        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Bank PDF").grid(row=0, column=0, sticky="w", pady=6)
        ttk.Entry(frame, textvariable=self.bank_pdf).grid(
            row=0, column=1, sticky="ew", padx=8, pady=6
        )
        ttk.Button(frame, text="Choose...", command=self._choose_bank_pdf).grid(
            row=0, column=2, pady=6
        )

        ttk.Label(frame, text="Ledger PDF").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(frame, textvariable=self.ledger_pdf).grid(
            row=1, column=1, sticky="ew", padx=8, pady=6
        )
        ttk.Button(frame, text="Choose...", command=self._choose_ledger_pdf).grid(
            row=1, column=2, pady=6
        )

        ttk.Separator(frame).grid(row=2, column=0, columnspan=3, sticky="ew", pady=14)

        ttk.Button(
            frame,
            text="Create Missing Rows PDF",
            command=self._create_report,
        ).grid(row=3, column=0, columnspan=3, sticky="ew", pady=8)

        ttk.Label(frame, textvariable=self.status, wraplength=620).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=10
        )

    def _choose_bank_pdf(self) -> None:
        path = filedialog.askopenfilename(
            title="Choose bank PDF",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )

        if path:
            self.bank_pdf.set(path)

    def _choose_ledger_pdf(self) -> None:
        path = filedialog.askopenfilename(
            title="Choose ledger PDF",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )

        if path:
            self.ledger_pdf.set(path)

    def _create_report(self) -> None:
        try:
            bank_path = Path(self.bank_pdf.get()).expanduser()
            ledger_path = Path(self.ledger_pdf.get()).expanduser()

            if not bank_path.exists():
                messagebox.showerror("Missing bank PDF", "Please choose a valid bank PDF.")
                return

            if not ledger_path.exists():
                messagebox.showerror(
                    "Missing ledger PDF",
                    "Please choose a valid ledger PDF.",
                )
                return

            output_path = filedialog.asksaveasfilename(
                title="Save missing rows PDF",
                defaultextension=".pdf",
                filetypes=[("PDF files", "*.pdf")],
                initialfile="missing_rows.pdf",
            )

            if not output_path:
                return

            output_pdf = Path(output_path).expanduser()

            self.status.set("Reading PDFs...")
            self.root.update_idletasks()

            bank_rows = list(iter_bank_transfer_rows(bank_path))
            ledger_rows = list(iter_ledger_rows(ledger_path))

            self.status.set("Matching rows...")
            self.root.update_idletasks()

            result = reconcile_rows(bank_rows, ledger_rows)

            self.status.set("Creating PDF...")
            self.root.update_idletasks()

            write_reconciliation_pdf(output_pdf, result)
            open_file(output_pdf)

            self.status.set(
                "Done. "
                f"Matched {len(result.matched)} rows. "
                f"{len(result.ledger_without_bank_match)} missing from bank. "
                f"{len(result.bank_without_ledger_match)} missing from ledger."
            )

        except Exception as error:
            traceback.print_exc()
            messagebox.showerror("Something went wrong", str(error))
            self.status.set("Failed. See the error message for details.")


def open_file(path: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def main() -> int:
    root = Tk()
    BankReconcilerApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())