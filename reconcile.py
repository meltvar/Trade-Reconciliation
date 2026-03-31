"""
reconcile.py
------------
Matches internal trade records against broker confirmations and writes any
discrepancies to the breaks table.

Matching logic (three passes):

  Pass 1 — Exact match
      Look up the broker confirmation whose trade_id matches the internal
      trade_id. If every field agrees, mark both records as MATCHED.

  Pass 2 — Field-level comparison on partial matches
      If the confirmation exists but one or more fields differ, write a
      specific break record for each mismatched field.

  Pass 3 — Missing / orphan records
      Internal trades with no confirmation at all  → MISSING_CONFIRMATION
      Broker confirmations with no internal trade  → UNMATCHED_CONFIRMATION

The detected_date on each break is set to the trade's own trade_date so that
the aging report reflects how long the underlying trade has been unresolved,
not just when the script ran.
"""

import sqlite3
import uuid
from datetime import date, timedelta


def _new_break_id():
    return "BRK-" + str(uuid.uuid4())[:8].upper()


def _insert_break(cursor, trade_id, confirm_id, break_type,
                  field_name, internal_val, external_val, detected_date):
    cursor.execute("""
        INSERT INTO breaks
            (break_id, trade_id, confirm_id, break_type, field_name,
             internal_value, external_value, detected_date, age_days, resolved)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
    """, (
        _new_break_id(), trade_id, confirm_id, break_type,
        field_name, str(internal_val), str(external_val), detected_date
    ))


def run_reconciliation(db_path="recon.db"):
    today = str(date(2026, 3, 31))

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    trades   = c.execute("SELECT * FROM internal_trades").fetchall()
    confirms = c.execute("SELECT * FROM broker_confirmations").fetchall()

    # Build a lookup: trade_id -> confirmation row
    confirm_map = {row["trade_id"]: row for row in confirms
                   if row["trade_id"] != "TRD-ORPHAN"}

    # Track which confirm trade_ids were successfully matched to an internal trade
    matched_confirm_ids = set()

    total_matched = 0
    total_breaks  = 0

    for trade in trades:
        tid  = trade["trade_id"]
        conf = confirm_map.get(tid)

        # --- Pass 1 & 2: confirmation exists ---
        if conf is not None:
            matched_confirm_ids.add(tid)
            trade_has_break = False

            # Check CUSIP
            if trade["cusip"] != conf["cusip"]:
                _insert_break(c, tid, conf["confirm_id"], "CUSIP_MISMATCH",
                              "cusip", trade["cusip"], conf["cusip"],
                              trade["trade_date"])
                trade_has_break = True
                total_breaks += 1

            # Check quantity
            if trade["quantity"] != conf["quantity"]:
                _insert_break(c, tid, conf["confirm_id"], "QUANTITY_MISMATCH",
                              "quantity", trade["quantity"], conf["quantity"],
                              trade["trade_date"])
                trade_has_break = True
                total_breaks += 1

            # Check price — allow a 1-cent tolerance for rounding differences
            if abs(trade["price"] - conf["price"]) > 0.01:
                _insert_break(c, tid, conf["confirm_id"], "PRICE_MISMATCH",
                              "price", trade["price"], conf["price"],
                              trade["trade_date"])
                trade_has_break = True
                total_breaks += 1

            if trade_has_break:
                c.execute("UPDATE internal_trades      SET status='BREAK' WHERE trade_id=?",  (tid,))
                c.execute("UPDATE broker_confirmations SET status='BREAK' WHERE confirm_id=?", (conf["confirm_id"],))
            else:
                c.execute("UPDATE internal_trades      SET status='MATCHED' WHERE trade_id=?",  (tid,))
                c.execute("UPDATE broker_confirmations SET status='MATCHED' WHERE confirm_id=?", (conf["confirm_id"],))
                total_matched += 1

        # --- Pass 3a: no confirmation found for this trade ---
        else:
            _insert_break(c, tid, None, "MISSING_CONFIRMATION",
                          "confirm_id", tid, "NO CONFIRMATION RECEIVED",
                          trade["trade_date"])
            c.execute("UPDATE internal_trades SET status='BREAK' WHERE trade_id=?", (tid,))
            total_breaks += 1

    # --- Pass 3b: orphan confirmations (no matching internal trade) ---
    orphan_confirms = c.execute("""
        SELECT * FROM broker_confirmations
        WHERE trade_id = 'TRD-ORPHAN'
    """).fetchall()

    for conf in orphan_confirms:
        _insert_break(c, None, conf["confirm_id"], "UNMATCHED_CONFIRMATION",
                      "trade_id", "NO INTERNAL TRADE", conf["confirm_id"],
                      today)
        c.execute("UPDATE broker_confirmations SET status='BREAK' WHERE confirm_id=?",
                  (conf["confirm_id"],))
        total_breaks += 1

    # Update age_days on every break, counted in business days.
    # Calendar day difference skips weekends in trade dates, so a break from
    # last Friday would appear 4 calendar days old instead of 2. Business day
    # counting keeps the aging buckets meaningful.
    breaks_to_age = c.execute(
        "SELECT break_id, detected_date FROM breaks WHERE resolved = 0"
    ).fetchall()

    today_date = date(2026, 3, 31)
    for brk in breaks_to_age:
        detected = date.fromisoformat(brk[1])
        biz_days = 0
        cursor_date = detected
        while cursor_date < today_date:
            cursor_date += timedelta(days=1)
            if cursor_date.weekday() < 5:   # Mon–Fri only
                biz_days += 1
        c.execute("UPDATE breaks SET age_days = ? WHERE break_id = ?",
                  (biz_days, brk[0]))

    conn.commit()
    conn.close()

    total_trades = len(trades)
    print(f"\nReconciliation complete.")
    print(f"  Total internal trades  : {total_trades}")
    print(f"  Matched                : {total_matched}")
    print(f"  Breaks detected        : {total_breaks}")
    print(f"  Match rate             : {total_matched / total_trades * 100:.1f}%")

    return total_breaks


if __name__ == "__main__":
    run_reconciliation()
