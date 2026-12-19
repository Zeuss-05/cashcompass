"""Turn one bank / card SMS into a transaction dict, or None when it is not a payment."""
import re
from datetime import datetime, date

AMT = r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d{1,2})?)"
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

IGNORE = [r"\botp\b", r"one time password", r"will be debited", r"has requested", r"collect request",
          r"payment of .* received towards your .* credit card"]


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _date(text: str, fallback: date) -> date:
    t = text.lower()
    m = re.search(r"\b(\d{2})-(\d{2})-(\d{2,4})\b", t)
    if m:
        y = int(m[3]); y += 2000 if y < 100 else 0
        return date(y, int(m[2]), int(m[1]))
    m = re.search(r"\b(\d{1,2})-?([a-z]{3})-?(\d{2,4})\b", t)
    if m and m[2] in MONTHS:
        y = int(m[3]); y += 2000 if y < 100 else 0
        return date(y, MONTHS[m[2]], int(m[1]))
    return fallback


def mask(text: str) -> str:
    """Hide long digit runs (UPI refs, phone numbers) before storing the SMS."""
    return re.sub(r"\d{6,}", lambda m: "X" * (len(m[0]) - 4) + m[0][-4:], text)


def parse(body: str, received_at: datetime | None = None) -> dict | None:
    received_at = received_at or datetime.now()
    t = " ".join(body.split())
    low = t.lower()
    if any(re.search(p, low) for p in IGNORE):
        return None
    debit = bool(re.search(r"\b(debited|spent|paid|withdrawn|sent)\b", low))
    credit = bool(re.search(r"\b(credited|received|deposited)\b", low))
    if not (debit or credit):
        return None
    # ICICI style "debited ... ; X credited": the account side is the debit.
    direction = "debit" if debit else "credit"

    m = re.search(AMT, low) or re.search(r"(?:debited|credited) by\s*([\d,]+(?:\.\d{1,2})?)", low)
    if not m:
        return None
    amount = _num(m[1])

    card = re.search(r"card\s*(?:no\.?\s*)?(?:xx|x+|\*+)(\d{4})", low)
    is_card_spend = bool(card) and "spent" in low
    is_card_bill = "credit card" in low and debit and not is_card_spend

    vpa = re.search(r"([a-z0-9.\-_]+@[a-z]+)\b", low)
    payee = None
    for pat in [r"\bat ([a-z0-9 .&'\-]+?) on \d", r"towards (?:nach|ecs/nach|ecs)\s+(.+?)(?:\.|$| avl)",
                r"trf to (.+?) ref", r"; (.+?) credited", r"\bby (.+?)\. avl", r"\bto ([a-z .]+?) on \d"]:
        pm = re.search(pat, low)
        if pm:
            payee = pm[1].strip()
            break
    if vpa and not payee:
        payee = vpa[1].split("@")[0]
    if is_card_bill:
        payee = "credit card bill"
    payee = payee or "unknown"

    bal = re.search(r"avl\.?\s*bal(?:ance)?\.?\s*(?:is\s*)?:?\s*(?:rs\.?|inr)?\s*([\d,]+(?:\.\d{1,2})?)", low)
    lim = re.search(r"avl\.?\s*limit\s*:?\s*(?:inr|rs\.?)?\s*([\d,]+(?:\.\d{1,2})?)", low)
    ref = re.search(r"(?:upi\s*ref(?:\s*no)?|refno|ref no|upi:)\s*:?\s*(\d{6,})", low)

    return {
        "date": _date(t, received_at.date()).isoformat(),
        "amount": amount,
        "direction": direction,
        "account": "card" if is_card_spend else "bank",
        "card_last4": card[1] if card else None,
        "payee": payee,
        "vpa": vpa[1] if vpa else None,
        "ref": ref[1] if ref else None,
        "balance": _num(bal[1]) if bal and not is_card_spend else None,
        "avail_limit": _num(lim[1]) if lim else None,
        "is_card_bill": is_card_bill,
        "raw": mask(t),
    }
