import csv
import io
import re
import sqlite3
from datetime import datetime, date

from . import data_gen
from .categorise import categorise
from .sms import parse

COLS = ["date", "amount", "direction", "account", "card_last4", "payee", "vpa", "ref", "balance",
        "avail_limit", "category", "needs_review", "suggestion", "source", "raw"]


def labels(con: sqlite3.Connection) -> dict[str, str]:
    return {r["payee"]: r["category"] for r in con.execute("SELECT payee, category FROM labels")}


def _store(con, txn: dict, source: str) -> int | None:
    cat, review, sugg = categorise(txn, labels(con))
    row = {**txn, "category": cat, "needs_review": int(review), "suggestion": sugg, "source": source}
    try:
        cur = con.execute(f"INSERT INTO txns ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                          [row.get(c) for c in COLS])
    except sqlite3.IntegrityError:  # same UPI ref already stored
        return None
    return cur.lastrowid


def ingest_sms(con, body: str, received_at: datetime | None = None) -> dict:
    txn = parse(body, received_at)
    if not txn:
        return {"stored": False, "reason": "not a payment SMS"}
    tid = _store(con, txn, "sms")
    con.commit()
    if tid is None:
        return {"stored": False, "reason": "duplicate"}
    return {"stored": True, "txn": dict(con.execute("SELECT * FROM txns WHERE id=?", (tid,)).fetchone())}


def ingest_statement_csv(con, text: str) -> dict:
    """CSV columns: Date (dd/mm/yy or yyyy-mm-dd), Narration, Debit, Credit, Balance."""
    added = skipped = 0
    for r in csv.DictReader(io.StringIO(text)):
        r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
        d = r.get("date", "")
        try:
            day = date.fromisoformat(d) if "-" in d and len(d) == 10 else datetime.strptime(d, "%d/%m/%y").date()
        except ValueError:
            skipped += 1
            continue
        debit, credit = (float((r.get(k) or "0").replace(",", "") or 0) for k in ("debit", "credit"))
        if not (debit or credit):
            skipped += 1
            continue
        amt, direction = (debit, "debit") if debit else (credit, "credit")
        if con.execute("SELECT 1 FROM txns WHERE date=? AND amount=? AND direction=?",
                       (day.isoformat(), amt, direction)).fetchone():
            skipped += 1  # already captured from SMS
            continue
        narr = r.get("narration", "")
        vpa = re.search(r"([a-z0-9.\-_]+@[a-z]+)", narr.lower())
        payee = vpa[1].split("@")[0] if vpa else re.sub(r"^(upi|neft|imps|nach|pos)[-/ ]*", "", narr.lower())[:40]
        bal = r.get("balance", "").replace(",", "")
        txn = {"date": day.isoformat(), "amount": amt, "direction": direction, "account": "bank",
               "payee": payee or "unknown", "vpa": vpa[1] if vpa else None, "ref": None,
               "balance": float(bal) if bal else None, "is_card_bill": "credit card" in narr.lower(),
               "raw": narr}
        _store(con, txn, "statement")
        added += 1
    con.commit()
    return {"added": added, "skipped": skipped}


def set_category(con, txn_id: int, category: str) -> int:
    """Label a payee; every transaction to that payee follows. Returns rows updated."""
    row = con.execute("SELECT payee FROM txns WHERE id=?", (txn_id,)).fetchone()
    if not row:
        return 0
    payee = row["payee"].lower()
    con.execute("INSERT OR REPLACE INTO labels(payee, category) VALUES (?,?)", (payee, category))
    n = con.execute("UPDATE txns SET category=?, needs_review=0, suggestion=NULL WHERE lower(payee)=?",
                    (category, payee)).rowcount
    con.commit()
    return n


def load_demo(con, end: date | None = None) -> dict:
    con.execute("DELETE FROM txns")
    con.execute("DELETE FROM labels")
    stats = {"sms": 0, "stored": 0, "ignored": 0}
    for _sender, body, at in data_gen.generate(end):
        stats["sms"] += 1
        txn = parse(body, at)
        if txn and _store(con, txn, "sms"):
            stats["stored"] += 1
        else:
            stats["ignored"] += 1
    con.commit()
    return stats
