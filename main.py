"""
main.py
-------
Entry point. Runs the full reconciliation pipeline:

  1. Initialise the database (creates recon.db if it doesn't exist)
  2. Generate synthetic trades and broker confirmations
  3. Run the reconciliation engine
  4. Print the morning break report
  5. Export open breaks to open_breaks.csv

Re-running will reset the database each time so results are reproducible.
"""

import os
import sqlite3
from setup_db       import init_database
from generate_data  import generate_and_insert
from reconcile      import run_reconciliation
from report         import print_morning_report, export_breaks_csv

DB_PATH = "recon.db"


def reset_database(db_path):
    """Drop existing database so each run starts clean."""
    if os.path.exists(db_path):
        os.remove(db_path)


if __name__ == "__main__":
    print("=" * 65)
    print("  TRADE RECONCILIATION PIPELINE")
    print("=" * 65)

    print("\n[1/4] Initialising database...")
    reset_database(DB_PATH)
    init_database(DB_PATH)

    print("\n[2/4] Generating synthetic trade data...")
    generate_and_insert(db_path=DB_PATH, num_trades=200, seed=42)

    print("\n[3/4] Running reconciliation engine...")
    run_reconciliation(db_path=DB_PATH)

    print("\n[4/4] Generating morning report...")
    print_morning_report(db_path=DB_PATH)
    export_breaks_csv(db_path=DB_PATH, output_path="open_breaks.csv")
