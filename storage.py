"""Penyimpanan SQLite untuk transaksi, target, dan tagihan rutin."""

from contextlib import contextmanager
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('Pendapatan', 'Pengeluaran')),
    category TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS transactions_date ON transactions(date);
CREATE TABLE IF NOT EXISTS savings_targets (
    month TEXT PRIMARY KEY,
    amount INTEGER NOT NULL CHECK (amount >= 0)
);
CREATE TABLE IF NOT EXISTS bills (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    start_month TEXT NOT NULL,
    end_month TEXT
);
CREATE TABLE IF NOT EXISTS bill_payments (
    bill_id INTEGER NOT NULL REFERENCES bills(id),
    month TEXT NOT NULL,
    transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id) ON DELETE CASCADE,
    PRIMARY KEY (bill_id, month)
);
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@contextmanager
def connect(path):
    """Buat koneksi per operasi dan batalkan perubahan jika terjadi kesalahan."""
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def init(path):
    with connect(path) as db:
        db.executescript(SCHEMA)


def add_transaction(db, fields):
    return db.execute(
        "INSERT INTO transactions(date, kind, category, amount, note) VALUES (?, ?, ?, ?, ?)",
        fields,
    ).lastrowid


def get_transactions(db, month=None, kind=None, category=None):
    clauses, values = [], []
    for column, value in (("substr(date, 1, 7)", month), ("kind", kind), ("category", category)):
        if value:
            clauses.append(f"{column} = ?")
            values.append(value)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return db.execute(
        f"SELECT * FROM transactions{where} ORDER BY date DESC, id DESC", values
    ).fetchall()


def monthly_target(db, month):
    """Gunakan target terbaru yang mulai berlaku pada atau sebelum bulan ini."""
    row = db.execute(
        "SELECT amount FROM savings_targets WHERE month <= ? ORDER BY month DESC LIMIT 1",
        (month,),
    ).fetchone()
    return row["amount"] if row else 0


def save_target(db, month, amount):
    db.execute(
        """INSERT INTO savings_targets(month, amount) VALUES (?, ?)
           ON CONFLICT(month) DO UPDATE SET amount = excluded.amount""",
        (month, amount),
    )


def get_bills(db, month):
    """Sertakan status pembayaran pada bulan tersebut dan simpan tagihan historis."""
    return db.execute(
        """SELECT b.*, p.transaction_id
           FROM bills b LEFT JOIN bill_payments p ON p.bill_id = b.id AND p.month = ?
           WHERE (b.start_month <= ? AND (b.end_month IS NULL OR b.end_month > ?))
              OR p.transaction_id IS NOT NULL
           ORDER BY b.id""",
        (month,) * 3,
    ).fetchall()


def pay_bill(db, bill_id, month, date):
    """Catat transaksi dan hubungannya secara atomik untuk mencegah pencatatan ganda."""
    db.execute("BEGIN IMMEDIATE")
    bill = next((item for item in get_bills(db, month) if item["id"] == bill_id), None)
    if bill is None or bill["transaction_id"] is not None:
        raise ValueError("Tagihan sudah dibayar atau tidak berlaku pada periode ini.")
    transaction_id = add_transaction(
        db, (date, "Pengeluaran", "Tagihan", bill["amount"], bill["name"])
    )
    db.execute("INSERT INTO bill_payments VALUES (?, ?, ?)", (bill_id, month, transaction_id))


def stop_bill(db, bill_id, month):
    db.execute(
        """UPDATE bills SET end_month = max(start_month, ?)
           WHERE id = ? AND (end_month IS NULL OR end_month > ?)""",
        (month, bill_id, month),
    )
