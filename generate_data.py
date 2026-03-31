"""
generate_data.py
----------------
Generates synthetic internal trades and broker confirmations, then inserts
them into the SQLite database.

The data is designed to reflect a plausible single day of activity for a
market-making firm: a mix of equities and ETFs across several US venues and
counterparties.

After generating clean matching records, a small number of discrepancies are
deliberately injected to simulate the kinds of breaks a trading operations
team encounters on a typical morning:

  - Quantity mismatches   (broker reports a different share count)
  - Price mismatches      (broker reports a slightly different execution price)
  - Missing confirmations (broker never sent a confirm for these trades)
  - CUSIP mismatch        (broker references the wrong security identifier)
  - Orphan confirmations  (broker sent a confirm with no matching internal trade)
"""

import sqlite3
import random
import uuid
from datetime import date, timedelta


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

TICKERS = {
    "AAPL": "037833100",
    "MSFT": "594918104",
    "NVDA": "67066G104",
    "AMZN": "023135106",
    "JPM":  "46625H100",
    "BAC":  "060505104",
    "SPY":  "78462F103",   # S&P 500 ETF
    "QQQ":  "46090E103",   # Nasdaq-100 ETF
    "IWM":  "464287655",   # Russell 2000 ETF
    "GLD":  "78463V107",   # Gold ETF
}

PRICE_RANGES = {
    "AAPL": (170, 200),
    "MSFT": (380, 420),
    "NVDA": (800, 950),
    "AMZN": (175, 200),
    "JPM":  (190, 215),
    "BAC":  (35,  45),
    "SPY":  (490, 540),
    "QQQ":  (420, 470),
    "IWM":  (190, 215),
    "GLD":  (180, 210),
}

VENUES = ["NYSE", "NASDAQ", "BATS", "ARCA", "IEX"]

COUNTERPARTIES = ["GS", "MS", "JPMC", "BARC", "CITI"]

QTY_OPTIONS = [100, 200, 300, 500, 1000, 2000, 5000]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _next_business_day(d):
    d = d + timedelta(days=1)
    while d.weekday() >= 5:
        d = d + timedelta(days=1)
    return d


def _prev_business_day(d, n):
    result = d
    for _ in range(n):
        result = result - timedelta(days=1)
        while result.weekday() >= 5:
            result = result - timedelta(days=1)
    return result


def _new_trade_id():
    return "TRD-" + str(uuid.uuid4())[:8].upper()


def _new_confirm_id():
    return "CNF-" + str(uuid.uuid4())[:8].upper()


# ---------------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------------

def generate_and_insert(db_path="recon.db", num_trades=200, seed=42):
    random.seed(seed)

    today = date(2026, 3, 31)

    # Spread trades across the last 5 business days so the aging report
    # shows a realistic mix of fresh and older open breaks.
    trade_dates = [_prev_business_day(today, i) for i in range(5)]

    trades        = []
    confirmations = []

    # --- Build clean matching records ---
    for _ in range(num_trades):
        ticker       = random.choice(list(TICKERS.keys()))
        cusip        = TICKERS[ticker]
        side         = random.choice(["BUY", "SELL"])
        quantity     = random.choice(QTY_OPTIONS)
        lo, hi       = PRICE_RANGES[ticker]
        price        = round(random.uniform(lo, hi), 2)
        notional     = round(quantity * price, 2)
        venue        = random.choice(VENUES)
        counterparty = random.choice(COUNTERPARTIES)
        trade_date   = random.choice(trade_dates)
        settle_date  = _next_business_day(trade_date)
        trade_id     = _new_trade_id()
        confirm_id   = _new_confirm_id()

        trades.append({
            "trade_id":    trade_id,
            "trade_date":  str(trade_date),
            "settle_date": str(settle_date),
            "ticker":      ticker,
            "cusip":       cusip,
            "side":        side,
            "quantity":    quantity,
            "price":       price,
            "notional":    notional,
            "venue":       venue,
            "counterparty": counterparty,
            "status":      "PENDING",
        })

        confirmations.append({
            "confirm_id":  confirm_id,
            "trade_id":    trade_id,
            "confirm_date": str(trade_date),
            "settle_date": str(settle_date),
            "ticker":      ticker,
            "cusip":       cusip,
            "side":        side,
            "quantity":    quantity,
            "price":       price,
            "notional":    notional,
            "counterparty": counterparty,
            "status":      "PENDING",
        })

    # --- Inject breaks ---

    used_indices = set()

    # 1. Quantity mismatches
    qty_indices = random.sample(range(num_trades), 4)
    for i in qty_indices:
        delta = random.choice([-200, -100, 100, 200])
        confirmations[i]["quantity"] += delta
        confirmations[i]["notional"] = round(
            confirmations[i]["quantity"] * confirmations[i]["price"], 2
        )
    used_indices.update(qty_indices)

    # 2. Price mismatches
    available     = [i for i in range(num_trades) if i not in used_indices]
    price_indices = random.sample(available, 3)
    for i in price_indices:
        delta = random.choice([-0.10, -0.05, 0.05, 0.10])
        confirmations[i]["price"]   = round(confirmations[i]["price"] + delta, 2)
        confirmations[i]["notional"] = round(
            confirmations[i]["quantity"] * confirmations[i]["price"], 2
        )
    used_indices.update(price_indices)

    # 3. CUSIP mismatch (1 trade)
    available = [i for i in range(num_trades) if i not in used_indices]
    cusip_idx = random.choice(available)
    confirmations[cusip_idx]["cusip"] = "XXXXXXXXX"
    used_indices.add(cusip_idx)

    # 4. Missing confirmations — simply skip inserting these
    available       = [i for i in range(num_trades) if i not in used_indices]
    missing_indices = set(random.sample(available, 4))

    # 5. Orphan confirmations — broker sent records with no internal trade
    orphan_confirms = []
    for _ in range(3):
        ticker = random.choice(list(TICKERS.keys()))
        qty    = random.choice(QTY_OPTIONS)
        price  = round(random.uniform(*PRICE_RANGES[ticker]), 2)
        orphan_confirms.append({
            "confirm_id":  _new_confirm_id(),
            "trade_id":    "TRD-ORPHAN",
            "confirm_date": str(today),
            "settle_date": str(_next_business_day(today)),
            "ticker":      ticker,
            "cusip":       TICKERS[ticker],
            "side":        random.choice(["BUY", "SELL"]),
            "quantity":    qty,
            "price":       price,
            "notional":    round(qty * price, 2),
            "counterparty": random.choice(COUNTERPARTIES),
            "status":      "PENDING",
        })

    # --- Persist to database ---
    conn = sqlite3.connect(db_path)
    c    = conn.cursor()

    for t in trades:
        c.execute("""
            INSERT INTO internal_trades
            VALUES (:trade_id, :trade_date, :settle_date, :ticker, :cusip,
                    :side, :quantity, :price, :notional, :venue,
                    :counterparty, :status)
        """, t)

    inserted_confirms = 0
    for i, conf in enumerate(confirmations):
        if i in missing_indices:
            continue
        c.execute("""
            INSERT INTO broker_confirmations
            VALUES (:confirm_id, :trade_id, :confirm_date, :settle_date,
                    :ticker, :cusip, :side, :quantity, :price, :notional,
                    :counterparty, :status)
        """, conf)
        inserted_confirms += 1

    for conf in orphan_confirms:
        c.execute("""
            INSERT INTO broker_confirmations
            VALUES (:confirm_id, :trade_id, :confirm_date, :settle_date,
                    :ticker, :cusip, :side, :quantity, :price, :notional,
                    :counterparty, :status)
        """, conf)

    conn.commit()
    conn.close()

    print(f"Inserted {num_trades} internal trades.")
    print(f"Inserted {inserted_confirms + len(orphan_confirms)} broker confirmations.")
    print(
        f"Breaks injected: "
        f"{len(qty_indices)} qty mismatches, "
        f"{len(price_indices)} price mismatches, "
        f"1 CUSIP mismatch, "
        f"{len(missing_indices)} missing confirmations, "
        f"{len(orphan_confirms)} orphan confirmations."
    )


if __name__ == "__main__":
    from setup_db import init_database
    init_database()
    generate_and_insert()
