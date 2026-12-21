"""Labelled Indian merchant names (as they appear in UPI / card SMS) for the category model.

Hand-labelled, fictional local shops plus well-known brands. Used for training and, with
cross-validation in eval.py, for measuring accuracy on names the model has not seen.
"""
MERCHANTS = {
    "Food & Dining": [
        "kfc", "haldiram", "burger king", "subway", "dosa corner", "bakery", "third wave coffee", "juice centre",
        "sai krupa restaurant", "hotel annapoorna", "punjabi dhaba", "biryani blues", "behrouz biryani",
        "faasos", "box8", "wow momo", "chaayos", "barbeque nation", "mainland china", "sagar ratna",
        "udupi cafe", "shree krishna sweets", "anand bhavan", "tea stall", "pav bhaji centre", "shawarma point",
        "chinese corner", "ice cream parlour", "food court", "canteen", "mess", "tiffin service",
        "pizza express", "cake shop", "vada pav stall", "lassi house", "kebab corner", "thali restaurant",
    ],
    "Groceries": [
        "more supermarket", "nature basket", "vegetable market", "dairy farm", "ratnadeep", "star bazaar",
        "spencers", "reliance fresh", "big bazaar", "easyday", "vishal mega mart", "balaji provision store",
        "shree ganesh kirana", "mahalaxmi general stores", "fruit vendor", "sabzi wala", "amul parlour",
        "mother dairy", "nandini milk", "country delight", "milkbasket", "flour mill", "rice traders",
        "provision stores", "departmental store", "mini mart", "daily needs", "organic store", "egg centre",
        "chicken centre", "fish market", "meat shop", "dryfruits house", "masala store",
    ],
    "Shopping": [
        "lifestyle", "westside", "vijay sales", "shoppers stop", "zara", "bata", "pantaloons", "max fashion",
        "h&m", "uniqlo", "reliance digital", "poorvika mobiles", "sangeetha mobiles", "lenskart", "tanishq",
        "caratlane", "firstcry", "hamleys", "ikea", "pepperfry", "urban ladder", "home centre", "puma",
        "adidas", "nike", "levis", "raymond", "manyavar", "fabindia", "biba", "w for woman",
        "sai fashion", "new collection garments", "footwear house", "electronics world", "gift gallery",
        "book depot", "stationery mart", "toy shop", "watch centre", "optical shop", "tailor",
    ],
    "Travel": [
        "blablacar", "goibibo", "air india", "toll plaza", "bus ticket", "taxi", "vistara", "spicejet",
        "akasa air", "cleartrip", "yatra", "ixigo", "abhibus", "zoomcar", "meru cabs", "bluesmart",
        "namma yatri", "auto stand", "fastag", "parking fee", "railway station", "msrtc", "ksrtc",
        "best bus", "dmrc", "bmrcl", "travels", "tours and travels", "car rental", "bike rental",
        "oyo rooms", "treebo", "fabhotels", "airbnb", "hotel stay", "lodge", "airport",
    ],
    "Fuel": [
        "bharat petroleum", "nayara energy", "fuel station", "hindustan petroleum", "indian oil", "reliance bp",
        "balaji fuels", "sai service station", "filling station", "petroleum agency", "cng station",
        "jio-bp", "essar petrol", "highway fuels", "auto fuel point", "gas station", "diesel pump",
        "shree petroleum", "fuel point", "ev charging", "tata power ez charge", "statiq charging",
    ],
    "Bills & Utilities": [
        "mahanagar gas", "act fibernet", "water bill", "bsnl", "adani electricity", "tata play", "dish tv",
        "airtel dth", "hathway", "excitel", "you broadband", "tneb", "kseb", "uppcl", "torrent power",
        "bses rajdhani", "cesc", "indane gas", "hp gas", "bharatgas", "municipal corporation",
        "property tax", "society maintenance", "postpaid bill", "mobile recharge", "dth recharge",
        "electricity board", "water supply", "piped gas", "lpg booking", "landline bill", "internet bill",
    ],
    "Entertainment & Subscriptions": [
        "sonyliv", "inox", "zee5", "gaana", "jiocinema", "disney hotstar", "amazon prime", "apple music",
        "youtube premium", "wynk", "audible", "kindle unlimited", "steam", "playstation store", "xbox",
        "cinepolis", "carnival cinemas", "pvr inox", "paytm insider", "district", "wonderla",
        "imagicaa", "bowling alley", "gaming zone", "concert tickets", "chatgpt plus", "google one",
        "icloud storage", "linkedin premium", "tinder", "bumble", "dream11", "comedy show",
    ],
    "Health & Fitness": [
        "netmeds", "dental care", "diagnostics lab", "fitness first", "yoga studio", "medplus", "wellness forever",
        "dr lal pathlabs", "thyrocare", "metropolis", "manipal hospital", "fortis", "max healthcare",
        "narayana health", "aster", "practo", "tata 1mg", "cult fit", "gold's gym", "anytime fitness",
        "shree medical", "sai medical stores", "chemist", "eye hospital", "physiotherapy", "nursing home",
        "skin clinic", "ayurvedic store", "homeopathy", "blood bank", "dentist", "health checkup",
    ],
    "Loan EMI": [
        "hdfc bank loan", "icici home loan", "sbi personal loan", "tata capital", "home credit", "kreditbee",
        "moneyview", "navi loan", "fullerton", "capital first", "idfc first loan", "muthoot finance",
        "manappuram", "lic housing finance", "pnb housing", "consumer durable loan", "two wheeler loan",
        "car loan emi", "education loan", "gold loan",
    ],
    "Investments": [
        "groww", "upstox", "angel one", "kuvera", "paytm money", "coin by zerodha", "et money", "smallcase",
        "hdfc mutual fund", "sbi mutual fund", "axis mutual fund", "icici prudential mf", "nippon india mf",
        "ppf deposit", "nps contribution", "recurring deposit", "fixed deposit", "sovereign gold bond",
        "digital gold", "lic premium",
    ],
}

PAIRS = [(name, cat) for cat, names in MERCHANTS.items() for name in names]
