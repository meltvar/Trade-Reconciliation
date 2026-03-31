"""
report.py
---------
Queries the breaks table and prints a morning reconciliation report to the
console. Also exports all open breaks to a CSV file for further review.

The report covers:
  1. Summary — total open breaks by type
  2. Aging breakdown — how long each break has been open (0-1 days, 2-3 days, 4+)
  3. Exposure — estimated dollar value at risk per break type
  4. Counterparty view — which counterparties are involved in the most breaks
  5. Detail table — every open break, sorted by age (oldest first)

Aging matters because unresolved breaks accumulate risk over time.
A one-day-old break is normal. A four-day-old break needs to be escalated.
"""

import sqlite3
import csv
from datetime import date


DIVIDER     = "-" * 65
THICK_DIV   = "=" * 65
TODAY_STR   = "2026-03-31"


def _fetch_breaks(conn):
    return conn.execute("""
        SELECT
            b.break_id,
            b.trade_id,
            b.confirm_id,
            b.break_type,
            b.field_name,
            b.internal_value,
            b.external_value,
            b.detected_date,
            b.age_days,
            COALESCE(t.ticker,      c.ticker)      AS ticker,
            COALESCE(t.counterparty, c.counterparty) AS counterparty,
            COALESCE(t.notional,    c.notional)    AS notional
        FROM breaks b
        LEFT JOIN internal_trades      t ON b.trade_id  = t.trade_id
        LEFT JOIN broker_confirmations c ON b.confirm_id = c.confirm_id
        WHERE b.resolved = 0
        ORDER BY b.age_days DESC
    """).fetchall()


def print_morning_report(db_path="recon.db"):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    breaks = _fetch_breaks(conn)

    if not breaks:
        print("No open breaks. All trades reconciled.")
        conn.close()
        return

    print()
    print(THICK_DIV)
    print(f"  MORNING RECONCILIATION REPORT   {TODAY_STR}")
    print(THICK_DIV)

    # ------------------------------------------------------------------
    # 1. Summary by break type
    # ------------------------------------------------------------------
    type_counts  = {}
    type_exposure = {}

    for row in breaks:
        bt = row["break_type"]
        type_counts[bt]   = type_counts.get(bt, 0) + 1
        notional           = row["notional"] or 0
        type_exposure[bt] = type_exposure.get(bt, 0.0) + notional

    print(f"\n{'BREAK TYPE':<30} {'COUNT':>6}  {'EXPOSURE (USD)':>16}")
    print(DIVIDER)
    for bt, count in sorted(type_counts.items(), key=lambda x: -x[1]):
        print(f"  {bt:<28} {count:>6}  ${type_exposure[bt]:>15,.2f}")
    print(DIVIDER)
    print(f"  {'TOTAL':<28} {len(breaks):>6}  ${sum(type_exposure.values()):>15,.2f}")

    # ------------------------------------------------------------------
    # 2. Aging breakdown
    # ------------------------------------------------------------------
    buckets = {"0-1 days": 0, "2-3 days": 0, "4+ days": 0}
    for row in breaks:
        age = row["age_days"]
        if age <= 1:
            buckets["0-1 days"] += 1
        elif age <= 3:
            buckets["2-3 days"] += 1
        else:
            buckets["4+ days"]  += 1

    print(f"\n  AGING BREAKDOWN")
    print(DIVIDER)
    for bucket, count in buckets.items():
        flag = "  *** ESCALATE ***" if bucket == "4+ days" and count > 0 else ""
        print(f"  {bucket:<12} {count:>4} open breaks{flag}")

    # ------------------------------------------------------------------
    # 3. Counterparty view
    # ------------------------------------------------------------------
    cp_counts = {}
    for row in breaks:
        cp = row["counterparty"] or "UNKNOWN"
        cp_counts[cp] = cp_counts.get(cp, 0) + 1

    print(f"\n  BREAKS BY COUNTERPARTY")
    print(DIVIDER)
    for cp, count in sorted(cp_counts.items(), key=lambda x: -x[1]):
        print(f"  {cp:<20} {count:>4} breaks")

    # ------------------------------------------------------------------
    # 4. Detail table — oldest first
    # ------------------------------------------------------------------
    print(f"\n  OPEN BREAK DETAIL (oldest first)")
    print(DIVIDER)
    header = f"  {'BREAK ID':<14} {'TYPE':<26} {'TICKER':<6} {'AGE':>4}d  {'INTERNAL':<20} {'EXTERNAL'}"
    print(header)
    print(DIVIDER)
    for row in breaks:
        age_flag = " !" if row["age_days"] >= 4 else "  "
        print(
            f"{age_flag} {row['break_id']:<14} "
            f"{row['break_type']:<26} "
            f"{(row['ticker'] or '?'):<6} "
            f"{row['age_days']:>4}d  "
            f"{str(row['internal_value']):<20} "
            f"{str(row['external_value'])}"
        )

    print()
    print(THICK_DIV)

    conn.close()


def export_breaks_csv(db_path="recon.db", output_path="open_breaks.csv"):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    breaks = _fetch_breaks(conn)
    conn.close()

    if not breaks:
        print("No open breaks to export.")
        return

    fieldnames = [
        "break_id", "trade_id", "confirm_id", "break_type", "field_name",
        "internal_value", "external_value", "detected_date", "age_days",
        "ticker", "counterparty", "notional"
    ]

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in breaks:
            writer.writerow({k: row[k] for k in fieldnames})

    print(f"\nExported {len(breaks)} open breaks to {output_path}")


if __name__ == "__main__":
    print_morning_report()
    export_breaks_csv()
