# Trade Reconciliation — Post-Trade Operations Simulator

A Python + SQL project that simulates the core reconciliation workflow a trading operations team runs after each trading day.

Built to understand what trading operations at a market-making firm actually involves: comparing the firm's internal trade records against broker confirmations, detecting mismatches (breaks), and tracking how long they remain unresolved.

---

## Background

When a trade executes, two independent records are created: the firm's internal booking and the broker's confirmation. These don't always agree. A quantity might differ by a round lot, a price might be off by a tick, or a confirmation might not arrive at all. Finding and resolving these mismatches — before the trade is due to settle — is what reconciliation is.

In the US, equities settle on a T+1 basis (since May 2024), meaning trades executed today must settle tomorrow. That leaves a narrow window to catch and fix errors.

---

## What It Does

1. **Generates synthetic trade data** — 200 trades across 10 securities (equities + ETFs), 5 venues, and 5 counterparties, spread over the last 5 business days. A realistic set of breaks is injected: quantity mismatches, price mismatches, a CUSIP mismatch, missing confirmations, and orphan confirmations.

2. **Runs a reconciliation engine** — Matches internal trades against broker confirmations in three passes: exact match, field-level comparison, and unmatched/missing record detection. Each break is written to the database with its type and the values that diverged.

3. **Produces a morning break report** — Summarises open breaks by type, dollar exposure, aging (how many days unresolved), and counterparty. Flags breaks older than 4 days for escalation.

4. **Exports to CSV** — All open breaks are written to `open_breaks.csv` for further review.

---

## Project Structure

```
trade-recon/
├── setup_db.py       # SQLite schema (internal_trades, broker_confirmations, breaks)
├── generate_data.py  # Synthetic data generator with injected breaks
├── reconcile.py      # Matching engine — three-pass reconciliation logic
├── report.py         # Morning report (console) + CSV export
├── main.py           # Entry point — runs the full pipeline
└── trade_reconciliation.ipynb  # Walkthrough notebook with commentary
```

---

## How to Run

```bash
python main.py
```

This resets the database, generates fresh data, runs reconciliation, and prints the morning report. The notebook (`trade_reconciliation.ipynb`) walks through each step interactively with explanations.

**Requirements:** Python 3.8+, standard library only (sqlite3, csv, uuid, datetime). The notebook additionally uses `pandas`.

---

## Break Types

| Type | Description |
|---|---|
| `QUANTITY_MISMATCH` | Broker confirmation reports a different share count |
| `PRICE_MISMATCH` | Broker confirmation reports a different execution price |
| `CUSIP_MISMATCH` | Broker references the wrong security identifier |
| `MISSING_CONFIRMATION` | No broker confirmation received for an internal trade |
| `UNMATCHED_CONFIRMATION` | Broker sent a confirmation with no matching internal trade |
