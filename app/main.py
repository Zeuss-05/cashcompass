"""CashCompass API + dashboard. Run: python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"""
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import engine as E
from .ask import ask
from .categorise import CATEGORIES
from .db import connect
from .ingest import ingest_sms, ingest_statement_csv, load_demo, set_category

WEB = Path(__file__).resolve().parent.parent / "web"
app = FastAPI(title="CashCompass")
con = connect()
if not con.execute("SELECT 1 FROM txns LIMIT 1").fetchone():
    load_demo(con)


class Sms(BaseModel):
    body: str = Field(min_length=5, max_length=1000)
    sender: str | None = Field(default=None, max_length=40)
    received_at: datetime | None = None


class Label(BaseModel):
    category: str


class Purchase(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)
    date: str | None = None
    card: bool = False


class WhatIf(BaseModel):
    cancel: list[str] = []
    new_emi: float | None = Field(default=None, ge=0, le=1_000_000)
    purchase: Purchase | None = None
    salary_delay_days: int = Field(default=0, ge=0, le=60)
    income_change_pct: float = Field(default=0, ge=-100, le=200)


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=300)


def _df():
    return E.frame(con)


@app.post("/api/sms")
def post_sms(sms: Sms):
    return ingest_sms(con, sms.body, sms.received_at)


@app.post("/api/statement")
async def post_statement(file: UploadFile):
    data = await file.read()
    if len(data) > 2_000_000:
        raise HTTPException(413, "File too large")
    return ingest_statement_csv(con, data.decode("utf-8-sig", errors="replace"))


@app.get("/api/transactions")
def transactions(limit: int = 50, review: bool = False):
    q = "SELECT * FROM txns" + (" WHERE needs_review=1" if review else "") + " ORDER BY date DESC, id DESC LIMIT ?"
    rows = [dict(r) for r in con.execute(q, (min(limit, 500),))]
    for r in rows:
        r["name"] = E.nice(r["payee"])
    return rows


@app.patch("/api/transactions/{txn_id}")
def label(txn_id: int, body: Label):
    if body.category not in CATEGORIES:
        raise HTTPException(400, "Unknown category")
    n = set_category(con, txn_id, body.category)
    if not n:
        raise HTTPException(404, "No such transaction")
    return {"updated": n}


@app.get("/api/summary")
def summary():
    df = _df()
    fc = E.forecast(df)
    t = E.today_of(df)
    first = t.replace(day=1)
    return {
        "today": t.isoformat(), "balance": E.bank_balance(df), "card": E.card_state(df),
        "this_month": E.spend_by_category(df, first, t + timedelta(days=1)),
        "last_month": E.spend_by_category(df, E._add_months(first, -1, 1), first),
        "recurring": E.recurring(df), "health": E.health(df, fc), "alerts": E.alerts(df, fc),
        "forecast": fc, "categories": CATEGORIES,
    }


@app.post("/api/whatif")
def whatif(w: WhatIf):
    return E.whatif(_df(), w.model_dump())


@app.post("/api/ask")
def post_ask(q: Question):
    return ask(_df(), q.question)


@app.post("/api/clear")
def clear():
    """Start empty before importing the user's own SMS from the phone."""
    con.execute("DELETE FROM txns")
    con.execute("DELETE FROM labels")
    con.commit()
    return {"cleared": True}


@app.post("/api/demo/reset")
def reset():
    return load_demo(con)


@app.middleware("http")
async def no_stale_pages(request, call_next):
    # the phone must always fetch the current page and scripts, never an old cached copy
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")
