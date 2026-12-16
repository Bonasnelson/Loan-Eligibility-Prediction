"""Fill an empty client list with samples.  python sample_clients.py

The loan answers are CSV rows the model did not train on. Names, phones and emails are made up.
"""
import pandas as pd

from app import create_app
from loan.data import clean, load
from loan.model import split


def add_samples(app, rows: pd.DataFrame, wanted: int = 25) -> int:
    """Adds through the app, so each client is checked and scored as usual. Returns how many."""
    if app.get("/api/clients").get_json()["clients"]:
        return 0
    added = 0
    for row in rows.to_dict("records"):
        if added == wanted:
            break
        number = added + 1
        reply = app.post("/api/clients", json={
            "name": f"Sample client {number:02d}",
            "phone": f"+1 555 01{number:02d}",  # 555 01xx numbers belong to nobody
            "email": f"client{number:02d}@example.com",
            "answers": {name: None if pd.isna(value) else value for name, value in row.items()},
        })
        if reply.status_code == 503:
            raise SystemExit(reply.get_json()["message"])
        added += reply.status_code == 201  # a row the form would refuse is skipped
    return added


def main() -> None:
    _, unseen, _, _ = split(clean(load())[0])
    added = add_samples(create_app().test_client(), unseen)
    print(f"Added {added} sample clients" if added else "Nothing added: only an empty list is filled")


if __name__ == "__main__":
    main()
