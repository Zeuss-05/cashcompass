"""Natural-language questions -> one safe analytics tool -> answer with its source rows.

The router only picks a tool and its arguments. Every number comes from engine/pandas code.
A local LLM (Ollama) is used for routing when CASHCOMPASS_OLLAMA is set; otherwise a
keyword router handles the common questions.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, timedelta

import httpx

from . import engine as E
from .categorise import CATEGORIES

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]
SYN = {
    "Food & Dining": ["food", "eating", "restaurant", "swiggy", "zomato", "dining", "order"],
    "Groceries": ["grocer", "kirana", "vegetable", "blinkit", "bigbasket"],
    "Travel": ["travel", "cab", "uber", "ola", "auto", "taxi", "commute", "trip"],
    "Shopping": ["shopping", "amazon", "flipkart", "clothes", "myntra"],
    "Fuel": ["fuel", "petrol", "diesel"],
    "Bills & Utilities": ["bill", "electricity", "phone", "internet", "utilities", "recharge"],
    "Entertainment & Subscriptions": ["subscription", "netflix", "spotify", "movie", "entertainment", "ott"],
    "Health & Fitness": ["health", "medical", "medicine", "doctor", "hospital", "gym", "fitness", "pharmacy"],
    "Rent": ["rent"],
    "Loan EMI": ["emi", "loan"],
    "Investments": ["invest", "sip", "mutual fund"],
}
INTENTS = ["spend", "top_categories", "balance_on", "afford", "recurring", "score", "income"]


def _inr(x: float) -> str:
    return f"{'−' if x < 0 else ''}₹{abs(x):,.0f}"


def _period(q: str, t: date) -> tuple[date, date, str]:
    """Return [start, end) and a label. Default: this month so far."""
    first = t.replace(day=1)
    if "last month" in q or "previous month" in q:
        s = E._add_months(first, -1, 1)
        return s, first, s.strftime("%B")
    for i, m in enumerate(MONTHS):
        if re.search(rf"\b{m[:3]}\w*\b", q):
            y = t.year if i + 1 <= t.month else t.year - 1
            s = date(y, i + 1, 1)
            return s, E._add_months(s, 1, 1), s.strftime("%B %Y")
    if "last 3 months" in q or "three months" in q:
        s = E._add_months(first, -3, 1)
        return s, first, "the last 3 months"
    return first, t + timedelta(days=1), "this month so far"


def _future_date(q: str, t: date) -> date | None:
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(x[:3] for x in MONTHS) + r")\w*", q)
    if m:
        mo = [x[:3] for x in MONTHS].index(m[2]) + 1
        d = date(t.year, mo, int(m[1]))
        return d if d > t else date(t.year + 1, mo, int(m[1]))
    for i, mname in enumerate(MONTHS):
        if re.search(rf"\b(in|on|by|during)\s+{mname[:3]}\w*\b", q):
            d = date(t.year, i + 1, 15)
            return d if d > t else date(t.year + 1, i + 1, 15)
    if "end of month" in q or "month end" in q:
        return E._add_months(t, 1, 1) - timedelta(days=1)
    if "next week" in q:
        return t + timedelta(days=7)
    if "tomorrow" in q:
        return t + timedelta(days=1)
    return None


def _amount(q: str) -> float | None:
    m = re.search(r"(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lac|l)?\b", q)
    if not m or not re.search(r"\d", m[1]):
        return None
    v = float(m[1].replace(",", ""))
    return v * (1000 if m[2] == "k" else 100000 if m[2] in ("lakh", "lac", "l") else 1)


def route_keywords(q: str, payees: list[str]) -> dict:
    if re.search(r"afford|can i (buy|spend|go)|should i buy", q):
        return {"intent": "afford"}
    if re.search(r"balance (on|by|at|in)|how much will i have|end of (the )?month|forecast", q):
        return {"intent": "balance_on"}
    if re.search(r"subscription|recurring|regular payment|fixed (cost|bill)|commitment", q):
        return {"intent": "recurring"}
    if re.search(r"health|score|how am i doing|financial(ly)? (ok|fine|healthy)", q):
        return {"intent": "score"}
    if re.search(r"earn|income|salary", q):
        return {"intent": "income"}
    if re.search(r"where did|top|breakdown|biggest|most", q):
        return {"intent": "top_categories"}
    for p in sorted(payees, key=len, reverse=True):
        key = p.split(".")[0]
        if len(key) > 3 and re.search(rf"\b{re.escape(key)}\b", q):
            return {"intent": "spend", "payee": p}
    for cat, words in SYN.items():
        if any(w in q for w in words):
            return {"intent": "spend", "category": cat}
    if "spend" in q or "spent" in q:
        return {"intent": "spend"}
    return {"intent": "unknown"}


def route_llm(q: str) -> dict | None:
    url = os.environ.get("CASHCOMPASS_OLLAMA")
    if not url:
        return None
    prompt = (f"Pick one tool for this personal-finance question. Reply with JSON only: "
              f'{{"intent": one of {INTENTS}, "category": one of {CATEGORIES} or null, "payee": string or null}}.\n'
              f"Question: {q}")
    try:
        r = httpx.post(f"{url.rstrip('/')}/api/generate", timeout=20, json={
            "model": os.environ.get("CASHCOMPASS_MODEL", "llama3.1:8b"), "prompt": prompt,
            "format": "json", "stream": False})
        out = json.loads(r.json()["response"])
    except Exception:
        return None
    if out.get("intent") not in INTENTS:  # never trust the model's shape
        return None
    if out.get("category") not in CATEGORIES:
        out["category"] = None
    return out


def ask(df, question: str) -> dict:
    q = question.lower().strip()
    t = E.today_of(df)
    payees = sorted(df.payee.str.lower().unique())
    route = route_llm(q) or route_keywords(q, payees)
    it = route["intent"]

    if it == "spend":
        s, e, label = _period(q, t)
        m = df[(df.date >= s) & (df.date < e) & (df.direction == "debit") & ~df.category.isin(E.NOT_SPEND)]
        what = "in total"
        if route.get("payee") and route["payee"] in payees:
            m = m[m.payee.str.lower() == route["payee"]]
            what = f"at {E.nice(route['payee'])}"
        elif route.get("category"):
            m = m[m.category == route["category"]]
            what = f"on {route['category']}"
        total = float(m.amount.sum())
        top = m.groupby("payee").amount.sum().sort_values(ascending=False).head(3)
        parts = " · ".join(f"{E.nice(p)} {_inr(v)}" for p, v in top.items())
        return {"intent": it, "answer": f"You spent {_inr(total)} {what} in {label}, across {len(m)} payments.",
                "detail": parts, "sources": m.sort_values("date").id.tolist()}

    if it == "top_categories":
        s, e, label = _period(q, t)
        cats = E.spend_by_category(df, s, e)
        lines = [f"{k} {_inr(v)}" for k, v in list(cats.items())[:5]]
        total = sum(cats.values())
        return {"intent": it, "answer": f"In {label} you spent {_inr(total)}. Biggest: " + ", ".join(lines[:3]) + ".",
                "detail": " · ".join(lines), "sources": []}

    if it in ("balance_on", "afford"):
        d = _future_date(q, t) or (E._add_months(t, 1, 1) - timedelta(days=1))
        if it == "afford":
            amt = _amount(q)
            if not amt:
                return {"intent": it, "answer": "How much is it? Try: “Can I afford ₹15,000 on 10 Jan?”", "sources": []}
            w = E.whatif(df, {"purchase": {"amount": amt, "date": d.isoformat(), "card": "card" in q}})
            sc, base = w["scenario"], w["base"]
            fc = w["forecast"]
            low = min(fc["p50"][fc["days"].index(d.isoformat()):] if d.isoformat() in fc["days"] else fc["p50"])
            ok = sc["stress_probability"] - base["stress_probability"] < 0.15 and low > E.BUFFER
            verdict = "Yes, it looks affordable" if ok else "Risky"
            return {"intent": it, "answer": f"{verdict}. Spending {_inr(amt)} on {d:%d %b} moves your cash-crunch "
                    f"risk from {base['stress_probability']:.0%} to {sc['stress_probability']:.0%}; your lowest "
                    f"expected balance afterwards is {_inr(low)}.",
                    "detail": f"Health score {base['score']} → {sc['score']}", "sources": []}
        fc = E.forecast(df)
        if d.isoformat() not in fc["days"]:
            return {"intent": it, "answer": "I can forecast up to 90 days ahead.", "sources": []}
        i = fc["days"].index(d.isoformat())
        return {"intent": it, "answer": f"Expected balance on {d:%d %b}: {_inr(fc['p50'][i])} "
                f"(likely range {_inr(fc['p10'][i])} to {_inr(fc['p90'][i])}).",
                "detail": "Based on 1,000 simulated futures of your own spending habits.", "sources": []}

    if it == "recurring":
        rec = [r for r in E.recurring(df) if r["direction"] == "debit"]
        total = sum(r["amount"] for r in rec if r["cadence"] == "monthly")
        return {"intent": it, "answer": f"{len(rec)} regular payments, about {_inr(total)} a month.",
                "detail": " · ".join(f"{r['name']} {_inr(r['amount'])}" for r in rec), "sources": []}

    if it == "score":
        h = E.health(df, E.forecast(df))
        weak = sorted(h["indicators"], key=lambda i: i["score"])[:2]
        return {"intent": it, "answer": f"Your health score is {h['score']}/100 ({h['band']}). Weakest: "
                + " and ".join(f"{i['label'].lower()} ({i['display']})" for i in weak) + ".", "sources": []}

    if it == "income":
        s, e, label = _period(q, t)
        m = df[(df.date >= s) & (df.date < e) & (df.direction == "credit")]
        return {"intent": it, "answer": f"Money in during {label}: {_inr(m.amount.sum())} from {len(m)} credits.",
                "sources": m.id.tolist()}

    return {"intent": "unknown", "answer": "I can answer things like: “How much did I spend on food in November?”, "
            "“Can I afford ₹15,000 on 10 Jan?”, “What are my subscriptions?”, “Balance at end of month?”",
            "sources": []}
