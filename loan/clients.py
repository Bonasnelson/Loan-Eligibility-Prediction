"""Client records in a local SQLite file: contact details, loan answers and the latest score."""
import json
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from pathlib import Path

COLUMNS = ("name", "phone", "email", "answers", "probability", "threshold", "higher_risk", "scored_at")

# AUTOINCREMENT: a deleted id is never reused, so an old browser tab cannot change someone else.
SCHEMA = """CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT NOT NULL, answers TEXT NOT NULL,
    probability REAL NOT NULL, threshold REAL NOT NULL, higher_risk INTEGER NOT NULL,
    scored_at TEXT NOT NULL
)"""


@contextmanager
def connect(path: Path):
    """One connection per request; the changes are committed only if the block succeeds."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute(SCHEMA)
        yield db


def values(client: dict) -> list:
    return [json.dumps(client[c]) if c == "answers" else client[c] for c in COLUMNS]


def every(path: Path) -> list[dict]:
    with connect(path) as db:
        rows = db.execute("SELECT * FROM clients ORDER BY id").fetchall()
    # Sorted here because SQLite only ignores case for A to Z: this keeps "Émile" among the E names.
    rows.sort(key=lambda row: unicodedata.normalize("NFKD", row["name"].casefold()))
    return [dict(row) | {"answers": json.loads(row["answers"]), "higher_risk": bool(row["higher_risk"])}
            for row in rows]


def add(path: Path, client: dict) -> int:
    with connect(path) as db:
        return db.execute(f"INSERT INTO clients ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                          values(client)).lastrowid


def update(path: Path, client_id: int, client: dict) -> bool:
    """False when there is no such client."""
    with connect(path) as db:
        changes = ", ".join(f"{c} = ?" for c in COLUMNS)
        return db.execute(f"UPDATE clients SET {changes} WHERE id = ?", [*values(client), client_id]).rowcount == 1


def delete(path: Path, client_id: int) -> bool:
    with connect(path) as db:
        return db.execute("DELETE FROM clients WHERE id = ?", [client_id]).rowcount == 1
