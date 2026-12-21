from datetime import date, datetime

import pytest

from app import engine as E
from app.ask import ask
from app.db import connect
from app.ingest import ingest_sms, ingest_statement_csv, load_demo, set_category
from app.sms import parse

NOW = datetime(2026, 12, 19, 12, 0)


@pytest.mark.parametrize("body,amount,direction,payee,account", [
    ("Rs.450.00 debited from A/c XX1234 on 18-12-26 to VPA swiggy@icici UPI Ref 635212345678. Avl Bal Rs.12,340.50",
     450.0, "debit", "swiggy", "bank"),
    ("INR 2,499.00 spent on HDFC Bank Card XX5678 at AMAZON on 18-12-26. Avl Limit: INR 47,501.00",
     2499.0, "debit", "amazon", "card"),
    ("Dear UPI user A/C X9876 debited by 120.0 on date 18Dec26 trf to RAMU TEA STALL Refno 635212345679. -SBI",
     120.0, "debit", "ramu tea stall", "bank"),
    ("ICICI Bank Acct XX321 debited for Rs 799.00 on 18-Dec-26; ZEPTO credited. UPI:635212345670.",
     799.0, "debit", "zepto", "bank"),
    ("Rs.55,000.00 credited to A/c XX1234 on 01-12-26 by NEFT from ACME TECHNOLOGIES PVT LTD SALARY. Avl Bal Rs.60,000.00",
     55000.0, "credit", "neft from acme technologies pvt ltd salary", "bank"),
])
def test_parse_formats(body, amount, direction, payee, account):
    t = parse(body, NOW)
    assert (t["amount"], t["direction"], t["payee"], t["account"]) == (amount, direction, payee, account)
    assert t["date"] == "2026-12-18" or direction == "credit"


def test_parse_reads_balance_limit_and_masks_ref():
    t = parse("Rs.450.00 debited from A/c XX1234 on 18-12-26 to VPA swiggy@icici UPI Ref 635212345678. "
              "Avl Bal Rs.12,340.50", NOW)
    assert t["balance"] == 12340.5 and t["ref"] == "635212345678"
    assert "635212345678" not in t["raw"] and t["raw"].count("5678") == 1
    c = parse("INR 2,499.00 spent on HDFC Bank Card XX5678 at AMAZON on 18-12-26. Avl Limit: INR 47,501.00", NOW)
    assert c["avail_limit"] == 47501.0 and c["card_last4"] == "5678" and c["balance"] is None


@pytest.mark.parametrize("body", [
    "482913 is your OTP for txn of Rs.1,299.00. Do not share it.",
    "Rs.500 will be debited from your A/c for mandate XYZ on 20-12-26",
    "Payment of INR 12,000 received towards your HDFC Bank Credit Card XX5678.",
    "Get 20% off on your next order! Shop now.",
])
def test_ignores_non_payments(body):
    assert parse(body, NOW) is None


@pytest.fixture
def con(tmp_path):
    c = connect(tmp_path / "t.db")
    load_demo(c, end=date(2026, 12, 19))
    return c


def test_demo_pipeline_and_duplicates(con):
    n = con.execute("SELECT COUNT(*) FROM txns").fetchone()[0]
    assert n > 300
    body = "Rs.10.00 debited from A/c XX1234 on 19-12-26 to VPA chai@ybl UPI Ref 999999999999. Avl Bal Rs.1.00"
    assert ingest_sms(con, body)["stored"] is True
    assert ingest_sms(con, body)["reason"] == "duplicate"


def test_label_is_learned(con):
    tid = con.execute("SELECT id FROM txns WHERE payee='rameshkumar7' LIMIT 1").fetchone()[0]
    assert set_category(con, tid, "Groceries") > 1
    new = ingest_sms(con, "Rs.200.00 debited from A/c XX1234 on 19-12-26 to VPA rameshkumar7@okaxis "
                          "UPI Ref 888888888888. Avl Bal Rs.1.00")
    assert new["txn"]["category"] == "Groceries" and new["txn"]["needs_review"] == 0


def test_recurring_and_price_hike(con):
    rec = {r["payee"]: r for r in E.recurring(E.frame(con))}
    assert rec["landlord.sharma"]["amount"] == 15000 and rec["landlord.sharma"]["next_due"] == "2027-01-05"
    assert rec["netflix.com"]["price_hike"] == {"from": 499.0, "to": 649.0}
    assert "swiggy" not in rec  # irregular spending is not a commitment


def test_forecast_and_whatif(con):
    df = E.frame(con)
    fc = E.forecast(df)
    assert len(fc["days"]) == 90 and all(a <= b <= c for a, b, c in zip(fc["p10"], fc["p50"], fc["p90"]))
    assert any(e["label"] == "Credit card bill" for e in fc["events"])
    worse = E.whatif(df, {"new_emi": 10000})["scenario"]
    better = E.whatif(df, {"cancel": ["landlord.sharma|debit"]})["scenario"]
    assert worse["end_p50"] < fc["end_p50"] < better["end_p50"]
    assert 0 <= E.health(df, fc)["score"] <= 100


def test_statement_skips_sms_duplicates(con):
    row = con.execute("SELECT date, amount FROM txns WHERE payee='swiggy' LIMIT 1").fetchone()
    csv = ("Date,Narration,Debit,Credit,Balance\n"
           f"{row['date']},UPI-SWIGGY-swiggy@icici,{row['amount']},,1000\n"
           "2026-12-19,UPI-CHAI POINT-chaipoint@ybl,80,,920\n")
    assert ingest_statement_csv(con, csv) == {"added": 1, "skipped": 1}


def test_ask_uses_real_numbers(con):
    df = E.frame(con)
    r = ask(df, "How much did I spend on food in November?")
    m = df[(df.category == "Food & Dining") & (df.date >= date(2026, 11, 1)) & (df.date < date(2026, 12, 1))]
    assert f"₹{m.amount.sum():,.0f}" in r["answer"] and len(r["sources"]) == len(m)
    assert ask(df, "Can I afford ₹15,000 on 10 Jan?")["intent"] == "afford"


def test_statement_closing_today_is_billed():
    # the cycle that closes on the 20th must be due on the 5th, even when "today" is the 20th
    assert E._last_close(date(2026, 9, 20)) == date(2026, 9, 20)
    assert E._last_close(date(2026, 9, 19)) == date(2026, 8, 20)


def test_forecast_band_covers_rare_big_expenses(con):
    df = E.frame(con)
    _hist, big, rate = E._daily_discretionary(df, {r["id"] for r in E.recurring(df)}, "bank")
    assert len(big) >= 2 and 0 < rate < 0.05  # trip, laptop, hospital in the demo data
