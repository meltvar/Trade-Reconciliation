"""
setup_db.py
-----------
Creates the SQLite database and initialises the three tables used throughout
the reconciliation workflow:

  internal_trades      -- the firm's own record of every executed trade
  broker_confirmations -- the records sent back by brokers / counterparties
  breaks               -- mismatches detected by the reconciliation engine
"""

import sqlite3


def init_database(db_path="recon.db"):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    c.executescript("""
        CREATE TABLE IF NOT EXISTS internal_trades (
            trade_id        TEXT PRIMARY KEY,
            trade_date      TEXT NOT NULL,
            settle_date     TEXT NOT NULL,   -- T+1 business day after trade_date
            ticker          TEXT NOT NULL,
            cusip           TEXT NOT NULL,
            side            TEXT NOT NULL,   -- BUY or SELL
            quantity        INTEGER NOT NULL,
            price           REAL NOT NULL,
            notional        REAL NOT NULL,   -- quantity * price
            venue           TEXT NOT NULL,
            counterparty    TEXT NOT NULL,
            status          TEXT DEFAULT 'PENDING'  -- PENDING / MATCHED / BREAK
        );

        CREATE TABLE IF NOT EXISTS broker_confirmations (
            confirm_id      TEXT PRIMARY KEY,
            trade_id        TEXT,            -- references internal_trades.trade_id
            confirm_date    TEXT NOT NULL,
            settle_date     TEXT NOT NULL,
            ticker          TEXT NOT NULL,
            cusip           TEXT NOT NULL,
            side            TEXT NOT NULL,
            quantity        INTEGER NOT NULL,
            price           REAL NOT NULL,
            notional        REAL NOT NULL,
            counterparty    TEXT NOT NULL,
            status          TEXT DEFAULT 'PENDING'
        );

        CREATE TABLE IF NOT EXISTS breaks (
            break_id        TEXT PRIMARY KEY,
            trade_id        TEXT,
            confirm_id      TEXT,
            break_type      TEXT NOT NULL,   -- see reconcile.py for types
            field_name      TEXT,            -- which field caused the break
            internal_value  TEXT,
            external_value  TEXT,
            detected_date   TEXT NOT NULL,
            age_days        INTEGER DEFAULT 0,
            resolved        INTEGER DEFAULT 0   -- 0 = open, 1 = resolved
        );
    """)

    conn.commit()
    conn.close()
    print("Database initialised: recon.db")


if __name__ == "__main__":
    init_database()
