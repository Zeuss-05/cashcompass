"""Category = user label > keyword rule > ML suggestion (which the user must confirm)."""
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union

from .merchants import PAIRS

RULES = [
    ("Card bill payment", ["credit card bill"]),
    ("Income", ["salary"]),
    ("Rent", ["rent ", "landlord"]),
    ("Loan EMI", ["emi", "bajaj finance", "loan"]),
    ("Investments", ["zerodha", "groww", "sip", "mutual fund"]),
    ("Food & Dining", ["swiggy", "zomato", "dominos", "mcdonald", "starbucks", "cafe", "restaurant", "eatsure"]),
    ("Groceries", ["bigbasket", "blinkit", "zepto", "dmart", "jiomart", "grocer", "kirana", "supermarket"]),
    ("Shopping", ["amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho", "decathlon", "croma"]),
    ("Travel", ["uber", "olacabs", "ola ", "rapido", "irctc", "makemytrip", "indigo", "metro ", "redbus"]),
    ("Fuel", ["petrol", "hpcl", "iocl", "bpcl", "indianoil", "shell"]),
    ("Bills & Utilities", ["electricity", "msedcl", "bescom", "airtel", "jio", "vodafone", "broadband", "billpay"]),
    ("Entertainment & Subscriptions", ["netflix", "spotify", "hotstar", "primevideo", "bookmyshow", "youtube"]),
    ("Health & Fitness", ["apollo", "pharmeasy", "1mg", "cult", "hospital", "clinic", "pharmacy"]),
    ("Cash", ["atm", "cash withdrawal"]),
]
CATEGORIES = [c for c, _ in RULES] + ["Transfers", "Other"]


def _pattern(kw: str) -> str:
    """Keyword must start a word ("emi" not in "premium"); a trailing space means whole word ("rent" not "rental")."""
    return r"\b" + re.escape(kw.strip()) + (r"\b" if kw.endswith(" ") else "")

# Small labelled set so the model can suggest a category for merchants no rule knows.
_TRAIN = [(kw, c) for c, kws in RULES for kw in kws] + [
    ("annapurna kirana stores", "Groceries"), ("sharma general store", "Groceries"), ("fresh mart", "Groceries"),
    ("veg vendor", "Groceries"), ("milk dairy", "Groceries"), ("chai point", "Food & Dining"),
    ("biryani house", "Food & Dining"), ("pizza hut", "Food & Dining"), ("medplus", "Health & Fitness"),
    ("gym", "Health & Fitness"), ("auto rickshaw", "Travel"), ("parking", "Travel"),
    ("croma", "Shopping"), ("reliance trends", "Shopping"), ("tata power", "Bills & Utilities"),
    ("gas agency", "Bills & Utilities"), ("pvr cinemas", "Entertainment & Subscriptions"),
]


def build_model(pairs):
    """Character pieces catch brand spellings; whole words catch "medical", "fuels", "restaurant"."""
    feats = make_union(TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True),
                       TfidfVectorizer(analyzer="word", ngram_range=(1, 2)))
    m = make_pipeline(feats, LogisticRegression(max_iter=3000, C=10, class_weight="balanced"))
    return m.fit([x for x, _ in pairs], [y for _, y in pairs])


_model = build_model(_TRAIN + PAIRS)


def categorise(txn: dict, labels: dict[str, str]) -> tuple[str, bool, str | None]:
    """Return (category, needs_review, suggestion)."""
    key = txn["payee"].lower()
    if key in labels:
        return labels[key], False, None
    text = f"{key} {txn.get('vpa') or ''}"
    if txn.get("is_card_bill"):
        return "Card bill payment", False, None
    for cat, kws in RULES:
        if any(re.search(_pattern(k), text) for k in kws):
            return cat, False, None
    if txn["direction"] == "credit":
        return "Transfers", False, None
    return "Other", True, _model.predict([key])[0]
