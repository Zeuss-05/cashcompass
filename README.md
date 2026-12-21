# CashCompass

**Privacy-first AI cash-flow copilot.** It reads the bank and credit-card SMS your phone already receives, shows where the money went, forecasts the next 90 days and warns you before you run short.

Team FSociety · TechFiesta'27 · Problem statement FT-05 (AI-based personal financial health and cash-flow copilot)

## Prototype video

[![CashCompass prototype video](media/demo-poster.jpg)](media/cashcompass-demo.mp4)

**▶ [Watch the 24-second prototype video](https://github.com/Zeuss-05/cashcompass/blob/main/media/cashcompass-demo.mp4)**. The app was recorded live while being used, with synthetic demo data.

| Home | Card, flipped | Forecast | Health | What-if | Ask | Add data |
|---|---|---|---|---|---|---|
| ![](media/screens/1_home.png) | ![](media/screens/2_card_back.png) | ![](media/screens/3_forecast.png) | ![](media/screens/4_health.png) | ![](media/screens/5_whatif.png) | ![](media/screens/6_ask.png) | ![](media/screens/7_add.png) |

## What it does

- **Reads payment SMS automatically.** The Android app forwards bank and card SMS as they arrive. Personal messages and OTPs never leave the phone. Old statements can be uploaded as CSV.
- **Categorises spending.** Keyword rules first, then an ML suggestion you confirm once per payee. Every category has its own colour on the card.
- **Finds regular payments.** Rent, EMIs, SIPs and subscriptions, including price rises (Netflix ₹499 → ₹649 in the demo).
- **Forecasts 90 days.** Known payments go on their dates, the credit-card bill on its due date, and everyday spending is sampled from your own last 90 days in 1,000 simulated futures.
- **Scores financial health.** Six open measures, each shown with its value and target.
- **Raises alerts.** Cash crunch ahead, card bill shortfall, high card use, price rises, unusual spending, late salary.
- **Runs what-ifs.** Stop a payment, add an EMI or a purchase, delay salary, change income. Results update as you go.
- **Answers plain-English questions.** The question only picks a fixed calculation; every number comes from code and links to its source transactions.

## Run it

```powershell
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```
Open http://127.0.0.1:8765. On first start it builds six months of synthetic SMS for the demo persona "Riya".

Tests: `python -m pytest -q`

### Android app

```powershell
cd android; .\gradlew.bat assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
adb reverse tcp:8765 tcp:8765
```
Start the backend first, open CashCompass on the phone and allow SMS access. New bank SMS are sent to the backend automatically. Add data → This phone → Import my bank SMS replaces the demo data with the phone's last 6 months of bank and card SMS.

## How it's built

| Stage | File | What it does |
|---|---|---|
| Input | `app/sms.py` | Parses HDFC, SBI and ICICI-style UPI, NACH, salary and card SMS. Ignores OTPs, mandate notices, card-payment receipts and promos. Masks long digit runs. |
| | `app/ingest.py` | Stores SMS (one per UPI reference) and CSV statements (skips rows already read from SMS). |
| Categorise | `app/categorise.py` | Your label, then a keyword rule, then an ML suggestion (TF-IDF + logistic regression). |
| Engine | `app/engine.py` | Regular payments, card cycle, Monte-Carlo forecast, health score, alerts, what-if. |
| Ask | `app/ask.py` | Routes the question to one calculation. Uses a local Ollama model if `CASHCOMPASS_OLLAMA` is set, otherwise a keyword router. |
| API | `app/main.py` | FastAPI on localhost. |
| UI | `web/` | Dashboard in HTML, CSS and JavaScript. |
| Phone | `android/` | Kotlin app: SMS receiver, inbox import, dashboard view. |

Stack: Python, FastAPI, SQLite, pandas, NumPy, scikit-learn, plain HTML/CSS/JS, Kotlin (Android).

## Accuracy

Measured on synthetic data with `python eval.py`:

| What | Result | How |
|---|---|---|
| Forecast | Real balance 30 days on was inside the P10–P90 range in 137 of 160 back-tests (86%); median miss ₹3,393 | 40 simulated users, 4 start dates each, last 30 days hidden. These users were never used while tuning. |
| Categoriser | 55% right first guess on 310 merchant names it never saw | 5-fold cross-validation on `app/merchants.py`. The user confirms each guess with one tap. |
| SMS parser | 7,241 of 7,241 payment SMS read with the right amount; 217 of 217 OTPs ignored | 20 simulated users. Real bank SMS vary more than this. |

The forecast adds rare big expenses (trips, gadgets, hospital bills) at the rate they appear in your own history, so the range stays honest.

## Assumptions and limits

- Demo data is synthetic: one persona, six months, about 350 SMS; tests use 60 random variants of it. No real customer data.
- The last 90 days of spending stand in for the near future; one-off payments over ₹5,000 are simulated as rare events, not habits.
- The card statement closes on the 20th and is due on the 5th.
- The phone reaches the backend over USB (`adb reverse`); the backend has no login yet, so it isn't exposed to Wi-Fi.
- Statements are CSV only. Bank SMS formats outside the covered patterns may be missed.
- Google Play restricts SMS access, so the app is shared as an APK. iPhones can't read SMS; they would use statement upload.
- Not investment advice: buy or sell calls only from a SEBI-registered adviser.

Music in the video: Sascha Ende, ende.app (CC BY 4.0).
