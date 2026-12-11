"""Contoh transaksi untuk database demo yang terpisah dari data pribadi."""

import pandas as pd

import storage


def seed(db, today):
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT 1 FROM metadata WHERE key = 'demo_seeded'").fetchone():
        return
    periods = pd.period_range(end=today.strftime("%Y-%m"), periods=6, freq="M").astype(str)
    incomes = (7_800_000, 8_900_000, 8_250_000, 9_600_000, 9_100_000, 10_500_000)
    expenses = (4_100_000, 4_850_000, 4_300_000, 5_250_000, 4_700_000, 4_150_000)
    storage.save_target(db, periods[0], 1_500_000)
    bill_ids = []
    for name, amount in (("Sewa kos", 1_350_000), ("Internet rumah", 350_000)):
        bill_ids.append(db.execute(
            "INSERT INTO bills(name, amount, start_month) VALUES (?, ?, ?)",
            (name, amount, periods[0]),
        ).lastrowid)
    for index, month in enumerate(periods):
        latest_day = today.day if index == len(periods) - 1 else 27

        def tx(day, kind, category, amount, note):
            return storage.add_transaction(
                db, (f"{month}-{min(latest_day, day):02d}", kind, category, amount, note)
            )

        tx(1, "Pendapatan", "Gaji", incomes[index] - 1_000_000, "Gaji bulanan")
        tx(5, "Pendapatan", "Freelance", 1_000_000, "Proyek desain")
        for bill_id, name, amount in zip(bill_ids, ("Sewa kos", "Internet rumah"), (1_350_000, 350_000)):
            transaction_id = tx(2, "Pengeluaran", "Tagihan", amount, name)
            db.execute("INSERT INTO bill_payments VALUES (?, ?, ?)", (bill_id, month, transaction_id))
        tx(4, "Pengeluaran", "Makanan", 750_000, "Belanja bahan makanan")
        tx(7, "Pengeluaran", "Makanan", 350_000, "Makan dan kopi")
        tx(8, "Pengeluaran", "Transportasi", 500_000, "Transportasi harian")
        tx(9, "Pengeluaran", "Belanja", 450_000, "Keperluan rumah")
        tx(9 if index == 5 else 19, "Pengeluaran", "Hiburan",
           expenses[index] - 3_750_000, "Hiburan dan langganan")
    db.execute("INSERT INTO metadata VALUES ('demo_seeded', '1')")
