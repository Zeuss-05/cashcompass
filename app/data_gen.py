"""Synthetic test data: six months of raw bank and credit-card SMS for persona "Riya".

Everything is fictional. The SMS wording imitates common Indian bank formats so the
same parser that handles real messages builds the demo data.
"""
import random
from datetime import date, datetime, timedelta, time

ACC, CARD = "XX1234", "XX5678"
CARD_LIMIT = 60000.0


def _d(day: date) -> str:
    return day.strftime("%d-%m-%y")


def _r(x: float) -> str:
    return f"{x:,.2f}"


def _month_add(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def generate(end: date | None = None, months: int = 6, seed: int = 42):
    """Return a list of (sender, body, received_at) tuples, oldest first."""
    rnd = random.Random(seed)
    end = end or date.today()
    start = _month_add(end.replace(day=1), -months)
    bal = 11000.0
    card_used = 0.0
    cycle_spend = {}  # statement month key -> amount
    out = []

    def ref():
        return str(rnd.randint(10**11, 10**12 - 1))

    def at(day, hh=None):
        return datetime.combine(day, time(hh if hh is not None else rnd.randint(8, 22), rnd.randint(0, 59)))

    def bank_debit_upi(day, amt, vpa):
        nonlocal bal
        if amt > bal:  # UPI declines a payment the balance can't cover
            return
        bal -= amt
        out.append(("VM-HDFCBK", f"Rs.{_r(amt)} debited from A/c {ACC} on {_d(day)} to VPA {vpa} "
                    f"UPI Ref {ref()}. Avl Bal Rs.{_r(bal)}. Not you? Call 18002586161", at(day)))

    def bank_nach(day, amt, name):
        nonlocal bal
        if amt > bal:  # bounced auto-debit: no money leaves
            return
        bal -= amt
        out.append(("VM-HDFCBK", f"Rs.{_r(amt)} debited from A/c {ACC} on {_d(day)} towards NACH {name}. "
                    f"Avl Bal Rs.{_r(bal)}", at(day, 7)))

    def bank_credit(day, amt, by):
        nonlocal bal
        bal += amt
        out.append(("VM-HDFCBK", f"Rs.{_r(amt)} credited to A/c {ACC} on {_d(day)} by {by}. "
                    f"Avl Bal Rs.{_r(bal)}", at(day, 9)))

    def statement_key(day):  # statement closes on the 20th
        k = day if day.day <= 20 else _month_add(day, 1)
        return (k.year, k.month)

    def card_spend(day, amt, merchant):
        nonlocal card_used
        card_used += amt
        key = statement_key(day)
        cycle_spend[key] = cycle_spend.get(key, 0) + amt
        out.append(("VM-HDFCCC", f"INR {_r(amt)} spent on HDFC Bank Card {CARD} at {merchant} on {_d(day)}. "
                    f"Avl Limit: INR {_r(CARD_LIMIT - card_used)}", at(day)))

    def card_bill(day):
        nonlocal bal, card_used
        prev = _month_add(day.replace(day=1), -1)
        amt = round(cycle_spend.pop((prev.year, prev.month), 0.0), 2)
        if amt <= 0 or amt > bal:  # unpaid bill stays on the card
            return
        bal -= amt
        card_used -= amt
        out.append(("VM-HDFCBK", f"Rs.{_r(amt)} debited from A/c {ACC} on {_d(day)} towards HDFC Bank Credit Card "
                    f"{CARD} payment. Avl Bal Rs.{_r(bal)}", at(day, 10)))

    day = start
    months_seen = 0
    while day <= end:
        if day.day == 1:
            months_seen += 1
            bank_credit(day, 55000.0, "NEFT from ACME TECHNOLOGIES PVT LTD SALARY")
        if day.day == 2:
            card_spend(day, 1500.0, "CULTFIT")
            bank_debit_upi(day, 3000.0, "maa.sharma@oksbi")  # money sent home
        if day.day == 3:
            card_bill(day)
        if day.day == 5:
            bank_debit_upi(day, 15000.0, "landlord.sharma@okhdfcbank")
        if day.day == 8:
            bank_debit_upi(day, 599.0, "airtelpayments@airtel")
        if day.day == 10:
            bank_nach(day, 8500.0, "BAJAJ FINANCE LTD EMI")
        if day.day == 12:
            bank_nach(day, 3000.0, "ZERODHA COIN SIP")
        if day.day == 14:  # price hike two months before the end
            card_spend(day, 649.0 if day >= _month_add(end.replace(day=1), -2) else 499.0, "NETFLIX.COM")
        if day.day == 15:
            bank_debit_upi(day, round(rnd.uniform(1100, 1600), 2), "msedcl.billpay@icici")
        if day.day == 22:
            bank_debit_upi(day, 119.0, "spotify@hdfcbank")

        if (day.month, day.day) == (8, 18):  # one-off trip
            bank_debit_upi(day, 14200.0, "makemytrip@icici")
        if (day.month, day.day) == (10, 22):  # one-off laptop
            bank_debit_upi(day, 12999.0, "croma@hdfcbank")
        if day == end - timedelta(days=12):  # recent hospital visit
            bank_debit_upi(day, 11800.0, "apollohospitals@icici")
        if rnd.random() < 0.45:
            bank_debit_upi(day, round(rnd.uniform(150, 560)), rnd.choice(["swiggy@icici", "zomato@hdfcbank"]))
        if rnd.random() < 0.15:
            bank_debit_upi(day, round(rnd.uniform(300, 1200)), rnd.choice(["blinkit@axisbank", "bigbasket@ybl"]))
        if day.weekday() == 6:
            bank_debit_upi(day, round(rnd.uniform(150, 400)), "rameshkumar7@okaxis")  # local kirana
        if rnd.random() < 0.4:
            bank_debit_upi(day, round(rnd.uniform(80, 350)), rnd.choice(["uber@paytm", "olacabs@ybl", "rapido@axl"]))
        if rnd.random() < 0.06:
            card_spend(day, round(rnd.uniform(500, 4000)), rnd.choice(["AMAZON", "FLIPKART", "MYNTRA"]))
        if day.weekday() == 5:
            card_spend(day, round(rnd.uniform(500, 1000)), "HPCL PETROL PUMP")
        if rnd.random() < 0.03:
            card_spend(day, round(rnd.uniform(300, 900)), "BOOKMYSHOW")
        if rnd.random() < 0.03:
            bank_debit_upi(day, round(rnd.uniform(150, 900)), "apollopharmacy@icici")
        if rnd.random() < 0.02:
            bank_debit_upi(day, round(rnd.uniform(200, 1000)), "sneha.k@oksbi")
        if rnd.random() < 0.05:  # noise the parser must ignore
            out.append(("VM-HDFCBK", f"{rnd.randint(100000, 999999)} is your OTP for txn of Rs.1,299.00. "
                        f"Do not share it with anyone.", at(day)))
        day += timedelta(days=1)
    return out
