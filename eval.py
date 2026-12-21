"""Measure accuracy on synthetic data. Run: python eval.py

1. SMS parser: every payment SMS stored with the right amount; every OTP ignored.
2. Categoriser: ML suggestion and full pipeline on merchant names it never saw in training.
3. Forecast backtest: hide the last 30 days, forecast, compare with the real balance.
"""
import re
import sys
import sqlite3
from datetime import date, timedelta

import numpy as np

from app import data_gen, engine as E
from sklearn.model_selection import StratifiedKFold

from app.categorise import categorise, build_model, _TRAIN
from app.merchants import PAIRS
from app.db import SCHEMA
from app.ingest import _store
from app.sms import parse

SEEDS = range(1, 21)  # 20 simulated users: same persona, different random spending
END = date(2026, 12, 19)

# ---------- 1. parser ----------
ok = bad = otp_ok = otp_n = pay_n = 0
for s in SEEDS:
    for _sender, body, at in data_gen.generate(END, seed=s):
        t = parse(body, at)
        if "OTP" in body:
            otp_n += 1; otp_ok += t is None
            continue
        pay_n += 1
        want = float(re.search(r"(?:Rs\.|INR )([\d,]+\.\d\d)", body)[1].replace(",", ""))
        if t and abs(t["amount"] - want) < 0.01:
            ok += 1
        else:
            bad += 1
print(f"parser: {ok}/{pay_n} payment SMS correct ({ok / pay_n:.1%}); {otp_ok}/{otp_n} OTPs ignored")

# ---------- 2. categoriser: 5-fold cross-validation on labelled merchant names ----------
# Each name is scored by a model trained without it (rule keywords are always in training).
folds = StratifiedKFold(5, shuffle=True, random_state=0)
names = np.array([m for m, _ in PAIRS]); cats = np.array([c for _, c in PAIRS])
ml = full = 0
for tr, te in folds.split(names, cats):
    model = build_model(_TRAIN + [(names[k], cats[k]) for k in tr])
    pred = model.predict(names[te])
    ml += (pred == cats[te]).sum()
    for k, p in zip(te, pred):
        cat, review, _ = categorise({"payee": names[k], "direction": "debit"}, {})
        full += (p if review else cat) == cats[k]
n = len(names)
print(f"categoriser, {n} unseen merchant names, 5-fold CV: ML alone {ml}/{n} ({ml / n:.0%}); "
      f"rules + ML {full}/{n} ({full / n:.0%})")

# ---------- 3. forecast backtest (rolling origin) ----------
# From 4 start dates, hide the next 30 days, forecast, compare with the real balance on day 30.
# Users here are new seeds, never used while tuning the engine.
TEST = range(101, 141) if "--dev" not in sys.argv else SEEDS
errs, inside = [], 0
for s in TEST:
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row; con.executescript(SCHEMA)
    for _sender, body, at in data_gen.generate(END, seed=s):
        if (t := parse(body, at)):
            _store(con, t, "sms")
    df = E.frame(con)
    for back in (120, 90, 60, 30):
        cut = END - timedelta(days=back)
        target = cut + timedelta(days=30)
        fc = E.forecast(df[df.date <= cut])
        actual = E.bank_balance(df[df.date <= target])
        i = fc["days"].index(target.isoformat())
        errs.append(abs(fc["p50"][i] - actual))
        inside += fc["p10"][i] <= actual <= fc["p90"][i]
n = len(errs)
print(f"forecast, 30 days ahead, {n} forecasts ({len(TEST)} users x 4 start dates): "
      f"median abs error Rs.{np.median(errs):,.0f}; actual inside P10-P90 band {inside}/{n} ({inside / n:.0%})")
