"""Recurring detection, Monte-Carlo forecast, health score, alerts and what-if.

All numbers shown to the user come from here (never from the LLM).
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

BUFFER = 3000.0            # balance the user wants to keep
PATHS, HORIZON = 1000, 90
CLOSE_DAY, DUE_DAY = 20, 5  # credit-card statement closes on the 20th, due on the 5th
NOT_SPEND = {"Income", "Transfers", "Card bill payment", "Investments"}


_DROP = [r"^neft from ", r"^upi[-/ ]", r"\b(pvt|private) ltd\b", r"\bltd\b", r"\.com$", r"\.billpay$",
         r"payments$", r"\b(salary|emi|sip)\b"]


def nice(payee: str) -> str:
    """Readable payee name: 'neft from acme technologies pvt ltd salary' -> 'Acme Technologies'."""
    import re
    p = payee
    for pat in _DROP:
        p = re.sub(pat, "", p).strip()
    return re.sub(r"[._]+", " ", p).strip().title() or payee.title()


def frame(con) -> pd.DataFrame:
    df = pd.read_sql("SELECT * FROM txns", con)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def today_of(df: pd.DataFrame) -> date:
    # shortcut: "today" = latest transaction date, so results are reproducible; use the device clock in the app.
    return df["date"].max() if len(df) else date.today()


def _add_months(d: date, n: int, day: int | None = None) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(day or d.day, last))


# ---------------- recurring ----------------
def recurring(df: pd.DataFrame) -> list[dict]:
    out = []
    t = today_of(df)
    for (payee, direction), g in df[df.category != "Card bill payment"].groupby(["payee", "direction"]):
        if len(g) < 3:
            continue
        g = g.sort_values("date")
        gaps = np.diff([d.toordinal() for d in g["date"]])
        gap = float(np.median(gaps))
        if not (25 <= gap <= 35 or 6 <= gap <= 8):
            continue
        if np.mean(np.abs(gaps - gap) <= 3) < 0.8:      # dates must be regular
            continue
        amts = g["amount"].to_numpy()
        if np.mean(np.abs(amts - np.median(amts)) <= 0.1 * np.median(amts)) < 0.5:  # mostly ±10% amount
            continue
        last = g.iloc[-1]
        monthly = 25 <= gap <= 35
        nxt = _add_months(last["date"], 1) if monthly else last["date"] + timedelta(days=int(round(gap)))
        if (t - last["date"]).days > gap + 10:           # stopped
            continue
        hike = None
        older = amts[:-1][amts[:-1] != amts[-1]]
        if len(older) and amts[-1] > older[-1] * 1.05 and np.sum(amts == amts[-1]) <= 3:
            hike = {"from": float(older[-1]), "to": float(amts[-1])}
        out.append({
            "id": f"{payee}|{direction}", "payee": payee, "name": nice(payee), "category": last["category"],
            "direction": direction, "account": last["account"], "amount": float(amts[-1]),
            "cadence": "monthly" if monthly else "weekly", "interval_days": round(gap),
            "next_due": nxt.isoformat(), "day_of_month": int(last["date"].day) if monthly else None,
            "count": len(g), "price_hike": hike,
        })
    return sorted(out, key=lambda r: (r["direction"], -r["amount"]))


# ---------------- card state ----------------
def _last_close(t: date) -> date:
    return t.replace(day=CLOSE_DAY) if t.day >= CLOSE_DAY else _add_months(t, -1, CLOSE_DAY)  # closes at end of the 20th


def card_state(df: pd.DataFrame) -> dict:
    t = today_of(df)
    card = df[df.account == "card"]
    if card.empty:
        return {"has_card": False}
    close = _last_close(t)
    prev_close = _add_months(close, -1, CLOSE_DAY)
    billed = card[(card.date > prev_close) & (card.date <= close)].amount.sum()
    paid = df[(df.category == "Card bill payment") & (df.date > close)].amount.sum()
    billed_due = max(0.0, float(billed - paid))
    current = float(card[card.date > close].amount.sum())
    lim_rows = card.dropna(subset=["avail_limit"]).sort_values(["date", "id"])
    avail = float(lim_rows.iloc[-1].avail_limit) if len(lim_rows) else None
    limit = avail + billed_due + current if avail is not None else None
    due = _add_months(close, 1, DUE_DAY) if billed_due > 0 else _add_months(close, 2, DUE_DAY)
    return {"has_card": True, "billed_due": round(billed_due, 2), "due_date": due.isoformat(),
            "current_cycle": round(current, 2), "limit": round(limit, 2) if limit else None,
            "utilisation": round((billed_due + current) / limit, 3) if limit else None,
            "last4": card.iloc[-1].card_last4}


def bank_balance(df: pd.DataFrame) -> float:
    rows = df.dropna(subset=["balance"]).sort_values(["date", "id"])
    return float(rows.iloc[-1].balance) if len(rows) else 0.0


# ---------------- forecast ----------------
def _daily_discretionary(df: pd.DataFrame, rec_ids: set[str], account: str, days: int = 90):
    """Daily habit spend of the last `days` days, plus the rare big one-offs (trip, laptop, hospital)
    as (amounts, chance per day) measured over the whole history: they are rare, so need the long view."""
    t = today_of(df)
    since = t - timedelta(days=days)
    m = ((df.direction == "debit") & (df.account == account) & (df.date <= t)
         & ~df.category.isin(NOT_SPEND - {"Transfers"}) & (df.category != "Card bill payment"))
    d = df[m & ~(df.payee + "|" + df.direction).isin(rec_ids)]
    cap = max(5000.0, 10 * d.amount.median()) if len(d) else 5000.0
    big = d[d.amount > cap].amount.to_numpy()
    span = max(days, (t - df.date.min()).days) if len(df) else days
    habit = d[(d.amount <= cap) & (d.date > since)]
    per_day = habit.groupby("date").amount.sum()
    full = pd.Series(0.0, index=[since + timedelta(days=i + 1) for i in range(days)])
    full.update(per_day)
    return full.to_numpy(), big, len(big) / span


def forecast(df: pd.DataFrame, whatif: dict | None = None, seed: int = 7) -> dict:
    w = whatif or {}
    t = today_of(df)
    rec = [r for r in recurring(df) if r["id"] not in set(w.get("cancel", []))]
    all_rec_ids = {r["id"] for r in recurring(df)}
    cs = card_state(df)
    days = [t + timedelta(days=i + 1) for i in range(HORIZON)]
    idx = {d: i for i, d in enumerate(days)}

    bank_fixed = np.zeros(HORIZON)   # +credit / -debit known in advance
    card_fixed = np.zeros(HORIZON)   # card spend known in advance
    events = []

    def put(d: date, amt: float, label: str, account: str):
        if d in idx:
            (card_fixed if account == "card" else bank_fixed)[idx[d]] += amt if account == "card" else amt
            events.append({"date": d.isoformat(), "label": nice(label), "amount": round(amt, 2), "account": account})

    inc_factor = 1 + w.get("income_change_pct", 0) / 100
    delay = int(w.get("salary_delay_days", 0))
    for r in rec:
        d = date.fromisoformat(r["next_due"])
        while d <= days[-1]:
            if r["direction"] == "credit":
                shift = delay if r["category"] == "Income" else 0
                put(d + timedelta(days=shift), r["amount"] * inc_factor, r["payee"], "bank")
            elif r["account"] == "card":
                put(d, r["amount"], r["payee"] + " (card)", "card")
            else:
                put(d, -r["amount"], r["payee"], "bank")
            d = _add_months(d, 1, r["day_of_month"]) if r["cadence"] == "monthly" else d + timedelta(days=r["interval_days"])

    if w.get("new_emi"):
        d = _add_months(t, 1, 10)
        while d <= days[-1]:
            put(d, -float(w["new_emi"]), "new EMI", "bank")
            d = _add_months(d, 1, 10)
    if w.get("purchase"):
        p = w["purchase"]
        d = date.fromisoformat(p.get("date") or (t + timedelta(days=1)).isoformat())
        if p.get("card"):
            put(d, float(p["amount"]), "planned purchase", "card")
        else:
            put(d, -float(p["amount"]), "planned purchase", "bank")

    rng = np.random.default_rng(seed)
    def draws(account):
        hist, big, rate = _daily_discretionary(df, all_rec_ids, account)
        out = rng.choice(hist, size=(PATHS, HORIZON)) if len(hist) else np.zeros((PATHS, HORIZON))
        if len(big):  # rare big expenses strike at the rate seen so far
            out += (rng.random((PATHS, HORIZON)) < rate) * rng.choice(big, size=(PATHS, HORIZON))
        return out

    bank_draw = draws("bank")
    card_draw = draws("card")

    bal = np.full(PATHS, bank_balance(df))
    cycle = np.full(PATHS, cs.get("current_cycle", 0.0))
    billed = np.full(PATHS, cs.get("billed_due", 0.0))
    paths = np.zeros((PATHS, HORIZON))
    bill_amounts = []
    for i, d in enumerate(days):
        bal += bank_fixed[i] - bank_draw[:, i]
        cycle += card_fixed[i] + card_draw[:, i]
        if cs.get("has_card") and d.day == DUE_DAY:
            bal -= billed
            bill_amounts.append((d, float(np.median(billed))))
            billed = np.zeros(PATHS)
        if cs.get("has_card") and d.day == CLOSE_DAY:
            billed, cycle = cycle.copy(), np.zeros(PATHS)
        paths[:, i] = bal
    for d, amt in bill_amounts:
        if amt > 0:
            events.append({"date": d.isoformat(), "label": "Credit card bill", "amount": -round(amt, 2),
                           "account": "bank"})

    p10, p50, p90 = np.percentile(paths, [10, 50, 90], axis=0)
    below = (paths < BUFFER).any(axis=1)
    first = next((days[i] for i in range(HORIZON) if p10[i] < BUFFER), None)
    return {
        "start_balance": round(bank_balance(df), 2), "today": t.isoformat(), "buffer": BUFFER,
        "days": [d.isoformat() for d in days],
        "p10": np.round(p10).tolist(), "p50": np.round(p50).tolist(), "p90": np.round(p90).tolist(),
        "stress_probability": round(float(below.mean()), 3),
        "first_stress_date": first.isoformat() if first else None,
        "min_p50": round(float(p50.min())), "end_p50": round(float(p50[-1])),
        "events": sorted(events, key=lambda e: e["date"]),
    }


# ---------------- monthly figures ----------------
def monthly(df: pd.DataFrame, months: int = 3) -> dict:
    t = today_of(df)
    first_this = t.replace(day=1)
    start = _add_months(first_this, -months, 1)
    full = df[(df.date >= start) & (df.date < first_this)]
    spend = full[(full.direction == "debit") & ~full.category.isin(NOT_SPEND)].amount.sum() / months
    income = full[full.category == "Income"].amount.sum() / months
    emi = full[full.category == "Loan EMI"].amount.sum() / months
    inc_by_month = [full[(full.category == "Income") & (full.date >= _add_months(start, k, 1))
                         & (full.date < _add_months(start, k + 1, 1))].amount.sum() for k in range(months)]
    return {"income": float(income), "spend": float(spend), "emi": float(emi),
            "income_cv": float(np.std(inc_by_month) / np.mean(inc_by_month)) if np.mean(inc_by_month) else 1.0}


def spend_by_category(df: pd.DataFrame, start: date, end: date) -> dict:
    m = df[(df.date >= start) & (df.date < end) & (df.direction == "debit") & ~df.category.isin(NOT_SPEND)]
    return {k: round(float(v), 2) for k, v in m.groupby("category").amount.sum().sort_values(ascending=False).items()}


# ---------------- health score ----------------
def _lin(x, bad, good):
    return float(np.clip((x - bad) / (good - bad), 0, 1) * 100)


def health(df: pd.DataFrame, fc: dict, adj: dict | None = None) -> dict:
    adj = adj or {}
    m = monthly(df)
    income = m["income"] * adj.get("income_factor", 1)
    spend = m["spend"] + adj.get("spend_delta", 0)
    emi = m["emi"] + adj.get("emi_delta", 0)
    cs = card_state(df)
    spend += adj.get("emi_delta", 0)  # spend already includes current EMIs
    savings_rate = (income - spend) / income if income else 0
    runway = bank_balance(df) / spend if spend else 0
    ind = [
        {"key": "savings_rate", "label": "Savings rate", "value": round(savings_rate, 3),
         "display": f"{savings_rate:.0%} of income", "target": "20% or more", "score": _lin(savings_rate, 0, 0.2)},
        {"key": "emi_ratio", "label": "EMI / income", "value": round(emi / income, 3) if income else None,
         "display": f"{emi / income:.0%}" if income else "n/a", "target": "under 20%",
         "score": _lin(emi / income if income else 1, 0.5, 0.2)},
        {"key": "card_use", "label": "Credit-card use", "value": cs.get("utilisation"),
         "display": f"{cs['utilisation']:.0%} of limit" if cs.get("utilisation") is not None else "no card",
         "target": "under 30%", "score": _lin(cs.get("utilisation") or 0, 0.9, 0.3)},
        {"key": "runway", "label": "Emergency runway", "value": round(runway, 2),
         "display": f"{runway:.1f} months", "target": "3 months or more", "score": _lin(runway, 0, 3)},
        {"key": "income_stability", "label": "Income stability", "value": round(m["income_cv"], 3),
         "display": "steady" if m["income_cv"] < 0.1 else f"varies {m['income_cv']:.0%}", "target": "steady",
         "score": _lin(m["income_cv"], 0.5, 0.05)},
        {"key": "cash_buffer", "label": "Cash-crunch risk (90 days)", "value": fc["stress_probability"],
         "display": f"{fc['stress_probability']:.0%} chance", "target": "under 10%",
         "score": _lin(fc["stress_probability"], 1, 0.1)},
    ]
    score = round(sum(i["score"] for i in ind) / len(ind))
    for i in ind:
        i["score"] = round(i["score"])
    band = "Good" if score >= 70 else "Fair" if score >= 45 else "Needs attention"
    return {"score": score, "band": band, "indicators": ind}


# ---------------- alerts ----------------
def _inr(x: float) -> str:
    return f"{'−' if x < 0 else ''}₹{abs(x):,.0f}"


def alerts(df: pd.DataFrame, fc: dict) -> list[dict]:
    if df.balance.dropna().empty:  # no bank SMS with a balance yet: a forecast would be meaningless
        return [{"level": "low", "title": "Waiting for bank SMS",
                 "body": "Forecasts and alerts start once a bank SMS with your balance arrives."}]
    out = []
    t = today_of(df)
    cs = card_state(df)
    if fc["first_stress_date"]:
        d = date.fromisoformat(fc["first_stress_date"])
        near = [e for e in fc["events"] if abs((date.fromisoformat(e["date"]) - d).days) <= 4 and e["amount"] < 0]
        why = ", ".join(f"{e['label']} {_inr(-e['amount'])}" for e in near[:3])
        pay = next((e for e in fc["events"] if e["amount"] > 0 and date.fromisoformat(e["date"]) >= d), None)
        out.append({"level": "high", "title": f"Cash crunch likely around {d:%d %b}",
                    "body": f"{fc['stress_probability']:.0%} chance your balance drops below {_inr(BUFFER)} in the "
                            f"next 90 days." + (f" Due around then: {why}." if why else "")
                            + (f" Next money in: {pay['label']} {_inr(pay['amount'])} on "
                               f"{date.fromisoformat(pay['date']):%d %b}." if pay else "")})
    bill = next((e for e in fc["events"] if e["label"] == "Credit card bill"), None)
    if bill:
        due, amt = date.fromisoformat(bill["date"]), -bill["amount"]
        i = (due - t).days - 1  # balance the day before it is due
        if 0 <= i < len(fc["p50"]) and fc["p50"][i] - amt < BUFFER:
            out.append({"level": "high", "title": f"Card bill about {_inr(amt)} due {due:%d %b}",
                        "body": f"Your balance is forecast at {_inr(fc['p50'][i])} the day before, which leaves "
                                f"{_inr(fc['p50'][i] - amt)} after paying it."})
    if cs.get("utilisation") and cs["utilisation"] > 0.3:
        out.append({"level": "medium", "title": f"Credit-card use at {cs['utilisation']:.0%}",
                    "body": "Keeping it under 30% of your limit protects your credit score."})
    for r in recurring(df):
        if r["price_hike"]:
            out.append({"level": "medium", "title": f"{r['name']} price went up",
                        "body": f"{_inr(r['price_hike']['from'])} to {_inr(r['price_hike']['to'])} a month."})
    first_this = t.replace(day=1)
    flex = df[~(df.payee + "|" + df.direction).isin({r["id"] for r in recurring(df)})]  # skip fixed bills
    this = spend_by_category(flex, first_this, t + timedelta(days=1))
    prev = [spend_by_category(flex, _add_months(first_this, -k, 1), _add_months(first_this, -k + 1, 1)) for k in (1, 2, 3)]
    for cat, amt in this.items():
        avg = np.mean([p.get(cat, 0) for p in prev])
        if avg > 0 and amt > 1000 and amt > 1.25 * avg:  # already past a usual full month
            out.append({"level": "low", "title": f"{cat} spending is high this month",
                        "body": f"{_inr(amt)} so far vs {_inr(avg)} in a usual month."})
    salary = [r for r in recurring(df) if r["category"] == "Income"]
    for r in salary:
        due = date.fromisoformat(r["next_due"])
        if (t - due).days >= 2:
            out.append({"level": "high", "title": "Salary hasn't arrived",
                        "body": f"Expected on {due:%d %b}. Rent and EMIs are still scheduled."})
    n = int(df.needs_review.sum())
    if n:
        out.append({"level": "low", "title": f"{n} payments need a category",
                    "body": "Tap them once; CashCompass remembers the payee."})
    return out


# ---------------- what-if ----------------
def whatif(df: pd.DataFrame, w: dict) -> dict:
    base_fc = forecast(df)
    fc = forecast(df, w)
    rec = {r["id"]: r for r in recurring(df)}
    cancelled = [rec[c] for c in w.get("cancel", []) if c in rec]
    adj = {"spend_delta": -sum(r["amount"] for r in cancelled if r["direction"] == "debit"
                               and r["category"] not in ("Loan EMI",)),
           "emi_delta": float(w.get("new_emi") or 0) - sum(r["amount"] for r in cancelled if r["category"] == "Loan EMI"),
           "income_factor": 1 + w.get("income_change_pct", 0) / 100}
    base_h, new_h = health(df, base_fc), health(df, fc, adj)
    return {"base": {"score": base_h["score"], "stress_probability": base_fc["stress_probability"],
                     "first_stress_date": base_fc["first_stress_date"], "end_p50": base_fc["end_p50"]},
            "scenario": {"score": new_h["score"], "stress_probability": fc["stress_probability"],
                         "first_stress_date": fc["first_stress_date"], "end_p50": fc["end_p50"]},
            "forecast": fc}
