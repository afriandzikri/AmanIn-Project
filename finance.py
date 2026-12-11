"""Perhitungan arus kas, batas aman, dan proyeksi bulanan."""

from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

import numpy as np
import pandas as pd

MONTHS = (
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)
CATEGORIES = {
    "Pendapatan": ("Gaji", "Freelance", "Usaha", "Investasi", "Bonus", "Lainnya"),
    "Pengeluaran": (
        "Makanan", "Transportasi", "Belanja", "Tagihan", "Hiburan",
        "Kesehatan", "Pendidikan", "Lainnya",
    ),
}
MAX_AMOUNT = 999_999_999_999
CATEGORY_STYLE = {
    "Gaji": ("wallet", "mint"), "Freelance": ("briefcase", "cyan"),
    "Usaha": ("briefcase", "cyan"), "Investasi": ("trend", "mint"),
    "Bonus": ("gift", "pink"), "Makanan": ("food", "violet"),
    "Transportasi": ("car", "cyan"), "Tagihan": ("receipt", "violet"),
    "Belanja": ("bag", "pink"), "Hiburan": ("sparkle", "orange"),
    "Kesehatan": ("heart", "mint"), "Pendidikan": ("book", "cyan"),
    "Lainnya": ("dots", "muted"),
}


def rupiah(amount):
    value = int(amount)
    return f"{'−' if value < 0 else ''}Rp {abs(value):,}".replace(",", ".")


def number(amount):
    return f"{int(amount):,}".replace(",", ".")


def parse_amount(value, *, allow_zero=False):
    """Baca rupiah bulat dengan atau tanpa pemisah ribuan Indonesia."""
    value = re.sub(r"^Rp\s*", "", str(value).strip(), flags=re.IGNORECASE)
    if not re.fullmatch(r"(?:[0-9]{1,12}|[0-9]{1,3}(?:\.[0-9]{3}){1,3})", value):
        raise ValueError("Masukkan nominal rupiah bulat, misalnya 150.000.")
    amount = int(value.replace(".", ""))
    if amount > MAX_AMOUNT or (amount == 0 and not allow_zero):
        raise ValueError("Nominal harus positif." if not allow_zero else "Nominal terlalu besar.")
    return amount


def month_label(period, *, short=False):
    year, month = map(int, period.split("-"))
    name = MONTHS[month - 1]
    return f"{name[:3] if short else name} {year}"


def monthly_frame(rows):
    """Kelompokkan transaksi dan isi bulan kosong di antara awal dan akhir riwayat."""
    if not rows:
        return pd.DataFrame(columns=list(CATEGORIES), index=pd.PeriodIndex([], freq="M"))
    frame = pd.DataFrame([dict(row) for row in rows])
    frame["month"] = pd.to_datetime(frame["date"]).dt.to_period("M")
    grouped = frame.groupby(["month", "kind"])["amount"].sum().unstack(fill_value=0)
    months = pd.period_range(grouped.index.min(), grouped.index.max(), freq="M")
    return grouped.reindex(index=months, columns=list(CATEGORIES), fill_value=0)


def comparison(monthly, month):
    periods = pd.period_range(end=month, periods=6, freq="M")
    return monthly.reindex(periods, fill_value=0)


def safe_summary(rows, month, today, target, bills):
    """Hitung sisa uang dan kurangi hanya cadangan tagihan yang belum tercatat."""
    income = sum(row["amount"] for row in rows if row["kind"] == "Pendapatan")
    spending = sum(row["amount"] for row in rows if row["kind"] == "Pengeluaran")
    reserve = sum(bill["amount"] for bill in bills if bill["transaction_id"] is None)
    base = income - target - spending
    safe = base - reserve
    year, month_number = map(int, month.split("-"))
    days = monthrange(year, month_number)[1]
    today_month = today.strftime("%Y-%m")
    elapsed = days if month < today_month else (today.day - 1 if month == today_month else 0)
    remaining = days - elapsed
    if safe < 0:
        status, tone = "Defisit", "pink"
    elif not rows and not target and not reserve:
        status, tone = "Belum ada data", "muted"
    elif safe * 10 <= income:
        status, tone = "Menipis", "orange"
    else:
        status, tone = "Aman", "mint"
    return {
        "income": income, "spending": spending, "target": target, "reserve": reserve,
        "base": base, "safe": safe, "days": days, "elapsed": elapsed, "remaining": remaining,
        "daily": max(0, safe) // remaining if remaining else None,
        "status": status, "tone": tone,
    }


def spending_breakdown(rows):
    totals = {}
    for row in rows:
        if row["kind"] == "Pengeluaran":
            category = row["category"]
            totals[category] = totals.get(category, 0) + row["amount"]
    return sorted(totals.items(), key=lambda item: item[1], reverse=True)


def cumulative_spending(rows, month):
    year, month_number = map(int, month.split("-"))
    values = np.zeros(monthrange(year, month_number)[1], dtype=np.int64)
    for row in rows:
        if row["kind"] == "Pengeluaran":
            values[int(row["date"][-2:]) - 1] += row["amount"]
    return np.cumsum(values)


def rounded(value):
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def projection(monthly, today, spending_change=0, extra_income=0):
    """Gunakan bulan selesai jika tersedia dan mulai proyeksi pada bulan berikutnya."""
    current = pd.Period(today, freq="M")
    history = monthly.loc[monthly.index < current]
    used_partial = history.empty and current in monthly.index
    if used_partial:
        history = monthly.loc[[current]]
    has_history = not history.empty
    income, spending = (history.mean().tolist() if has_history else (0.0, 0.0))
    opening = monthly.loc[monthly.index <= current].sum().tolist()
    opening_balance = int(opening[0] - opening[1])
    surplus = rounded(income - spending)
    adjusted_spending = spending * (100 + spending_change) / 100
    scenario_surplus = rounded(income + extra_income - adjusted_spending)
    periods = pd.period_range(start=current + 1, periods=12, freq="M")
    steps = np.arange(1, 13, dtype=np.int64)
    return {
        "income": rounded(income), "spending": rounded(spending), "surplus": surplus,
        "opening": opening_balance, "scenario_surplus": scenario_surplus,
        "history_count": len(history), "used_partial": used_partial, "has_history": has_history,
        "months": [str(period) for period in periods],
        "base": (opening_balance + surplus * steps).tolist(),
        "scenario": (opening_balance + scenario_surplus * steps).tolist(),
    }


def id_date(value):
    item = date.fromisoformat(value) if isinstance(value, str) else value
    return f"{item.day:02d} {MONTHS[item.month - 1][:3]} {item.year}"
