"""A CSV of applicants in, a CSV of scores out. The file is only ever held in memory."""
import csv
import io
import re

import pandas as pd

from loan.data import tidy
from loan.model import CATEGORICAL, NUMERIC

MAX_BYTES = 5_000_000
MAX_ROWS = 20_000
WANTED = NUMERIC + CATEGORICAL
BLANK = {"", "n/a", "na", "nan", "null", "none", "#n/a"}
# The one thing copied from the upload into the results. Nothing a spreadsheet could run as a formula.
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}")


def read(body: bytes) -> list[tuple[int, str, dict | None]]:
    """(spreadsheet row, loan ID, answers) for each applicant.

    The answers are None when the row does not line up with the header.
    Raises ValueError, worded for the user, when the file as a whole cannot be used.
    """
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("The file is not UTF-8 text. Save it as CSV UTF-8") from None
    lines = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows = []
    try:
        header = [name.strip() for name in next(lines, [])]
        absent = [name for name in WANTED if name not in header]
        if absent:
            raise ValueError(f"Columns missing: {', '.join(absent)}. Columns are separated by commas")
        twice = [name for name in WANTED if header.count(name) > 1]
        if twice:
            raise ValueError(f"Columns listed twice: {', '.join(twice)}")
        for number, cells in enumerate(lines, start=2):
            if not any(cell.strip() for cell in cells):
                continue
            if len(rows) == MAX_ROWS:
                raise ValueError(f"The file has more than {MAX_ROWS:,} rows")
            rows.append((number, cells))
    except csv.Error:
        raise ValueError("The file could not be read as CSV. Look for a stray or unclosed quote") from None
    if not rows:
        raise ValueError("The file has no applicants under the header")

    width = len(header)
    fits = [len(cells) >= width and not any(cells[width:]) for _, cells in rows]
    at = [header.index(name) for name in WANTED]
    values = [[None if cells[i].strip().lower() in BLANK else cells[i].strip() for i in at]
              for (_, cells), ok in zip(rows, fits) if ok]
    answers = iter(_answers(pd.DataFrame(values, columns=WANTED, dtype=object)))
    id_at = header.index("Loan ID") if "Loan ID" in header else width

    applicants = []
    for (number, cells), ok in zip(rows, fits):
        loan_id = cells[id_at].strip() if ok and id_at < width else ""
        applicants.append((number, loan_id if SAFE_ID.fullmatch(loan_id) else "",
                           next(answers) if ok else None))
    return applicants


def _answers(df: pd.DataFrame) -> list[dict]:
    """Text cells as the form's values: numbers as numbers, blanks as None, cleaned like the training data."""
    unreadable = {}
    for name in NUMERIC:
        number = pd.to_numeric(df[name], errors="coerce").astype(float)
        unreadable[name] = df[name].notna() & number.isna()
        df[name] = number
    df = tidy(df)
    records = df.astype(object).where(df.notna(), None).to_dict("records")
    for name, bad in unreadable.items():
        for i in bad.to_numpy().nonzero()[0]:
            records[i][name] = "not a number"  # refused by the check, not mistaken for a blank
    return records


def write(results: list[dict], threshold: float) -> str:
    out = io.StringIO()
    sheet = csv.writer(out)
    sheet.writerow(["Row", "Loan ID", "Chance of charge-off (%)", "Risk", "Why not scored"])
    for result in results:
        chance = result.get("probability")
        scored = chance is not None
        # A chance that would print like the threshold gets more decimals, so Risk never looks wrong.
        digits = 4 if scored and f"{chance * 100:.2f}" == f"{threshold * 100:.2f}" else 2
        sheet.writerow([result["row"], result["loan_id"], f"{chance * 100:.{digits}f}" if scored else "",
                        ("Higher" if chance >= threshold else "Lower") if scored else "", result["reason"]])
    return out.getvalue()
