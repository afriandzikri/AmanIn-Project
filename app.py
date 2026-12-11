"""Server Flask dan rute untuk AmanIn."""

import argparse
from calendar import monthrange
import csv
from datetime import date, datetime
from functools import lru_cache
import gzip
import hmac
import io
import os
from pathlib import Path
import secrets
import sqlite3
from zoneinfo import ZoneInfo

from flask import (
    Flask, abort, flash, g, jsonify, redirect, render_template, request,
    send_file, session, url_for,
)
from openpyxl import Workbook
from plotly.offline import get_plotlyjs
from waitress import serve

import charts
import demo
import finance
import storage

PAGES = {
    "dashboard": ("Ringkasan", "squares-four"),
    "transactions": ("Transaksi", "arrows-left-right"),
    "analysis": ("Analisis", "chart-bar"),
    "forecast": ("Proyeksi", "trend-up"),
    "settings": ("Pengaturan", "gear-six"),
}
EARLIEST_YEAR = 1900
LAST_YEAR = 2100
FONT_ICONS = {
    "activity": "wave-sine", "wallet": "wallet", "shield": "shield-check",
    "plus": "plus", "calendar": "calendar-blank", "chevron": "caret-down",
    "up": "arrow-up-right", "down": "arrow-down-left", "target": "target",
    "gauge": "gauge", "arrow": "arrow-up-right", "clock": "clock",
    "food": "fork-knife", "car": "car", "receipt": "receipt",
    "bag": "shopping-bag", "sparkle": "sparkle", "heart": "heart", "book": "book-open",
    "dots": "dots-three", "briefcase": "briefcase", "trend": "trend-up", "gift": "gift",
    "edit": "pencil-simple", "delete": "trash", "download": "download-simple",
    "close": "x", "menu": "list", "check": "check", "info": "info",
    "sliders": "sliders-horizontal", "flask": "flask", "database": "database",
    "arrow-right": "arrow-right", "warning": "warning-circle", "chart": "chart-line-up",
}


@lru_cache(maxsize=1)
def compressed_plotly():
    """Kompres aset Plotly sekali untuk browser yang mendukung gzip."""
    return gzip.compress(get_plotlyjs().encode("utf-8"), compresslevel=6, mtime=0)


def setting(name, default=None):
    """Utamakan pengaturan AmanIn dan terima nama lama untuk instalasi yang sudah ada."""
    return os.getenv(f"AMANIN_{name}", os.getenv(f"ARUS_{name}", default))


def valid_month(value):
    try:
        item = date.fromisoformat(f"{value}-01")
    except ValueError:
        return False
    return EARLIEST_YEAR <= item.year <= LAST_YEAR and item.strftime("%Y-%m") == value


def transaction_fields(form, today):
    try:
        item = date.fromisoformat(form.get("date", ""))
    except ValueError:
        raise ValueError("Pilih tanggal transaksi yang valid.") from None
    if item > today or item.year < EARLIEST_YEAR:
        raise ValueError(f"Pilih tanggal antara 1 Januari {EARLIEST_YEAR} dan hari ini.")
    kind = form.get("kind")
    category = form.get("category")
    if category not in finance.CATEGORIES.get(kind, ()):
        raise ValueError("Pilih kategori yang sesuai dengan tipe transaksi.")
    amount = finance.parse_amount(form.get("amount", ""))
    note = form.get("note", "").strip()
    if len(note) > 240:
        raise ValueError("Catatan maksimal 240 karakter.")
    return item.isoformat(), kind, category, amount, note


def export_table(rows, fmt, month):
    columns = ("Tanggal", "Tipe", "Kategori", "Nominal (Rp)", "Catatan")
    entries = [[row[key] for key in ("date", "kind", "category", "amount", "note")] for row in rows]
    if fmt == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(columns)
        for entry in entries:
            if entry[-1].lstrip().startswith(("=", "+", "-", "@")) or entry[-1].startswith(("\t", "\r", "\n")):
                entry[-1] = "'" + entry[-1]
            writer.writerow(entry)
        data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
        mime = "text/csv; charset=utf-8"
    elif fmt == "xlsx":
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Transaksi"
        sheet.append(columns)
        for entry in entries:
            sheet.append(entry)
            sheet.cell(sheet.max_row, 5).data_type = "s"
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for col, width in zip("ABCDE", (15, 16, 17, 19, 38)):
            sheet.column_dimensions[col].width = width
        data = io.BytesIO()
        workbook.save(data)
        data.seek(0)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        abort(404)
    return send_file(data, mimetype=mime, as_attachment=True, download_name=f"amanin-transaksi-{month}.{fmt}")


def create_app(*, data_dir=None, start_demo=False, today_override=None):
    app = Flask(__name__)
    directory = Path(data_dir or setting("DATA_DIR", Path(__file__).parent / "runtime"))
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    secret_path = directory / ".secret"
    try:
        with secret_path.open("x") as secret_file:
            secret_file.write(secrets.token_hex(32))
        secret_path.chmod(0o600)
    except FileExistsError:
        pass
    app.secret_key = setting("SECRET_KEY") or secret_path.read_text()
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=setting("SECURE_COOKIE") == "1",
                      MAX_CONTENT_LENGTH=24_000)
    personal_db = directory / "keuangan.db"
    demo_db = directory / "demo.db"
    storage.init(personal_db)
    storage.init(demo_db)
    timezone = ZoneInfo(setting("TIMEZONE", "Asia/Jakarta"))
    app.jinja_env.filters.update(rupiah=finance.rupiah, number=finance.number, id_date=finance.id_date)

    @app.before_request
    def prepare_request():
        if request.endpoint in {"static", "plotly_js", "download"}:
            return
        g.today = today_override or datetime.now(timezone).date()
        g.current_month = g.today.strftime("%Y-%m")
        raw_month = request.form.get("month") if request.method == "POST" else request.args.get("month")
        g.month = raw_month if raw_month and valid_month(raw_month) else g.current_month
        g.demo = session.get("demo", start_demo)
        g.database = demo_db if g.demo else personal_db
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        if request.method == "POST" and not hmac.compare_digest(
            request.form.get("csrf", "").encode(), session["csrf"].encode()
        ):
            abort(400, "Muat ulang halaman sebelum menyimpan perubahan.")
        if g.demo:
            with storage.connect(g.database) as db:
                ready = db.execute("SELECT 1 FROM metadata WHERE key = 'demo_seeded'").fetchone()
                if not ready:
                    demo.seed(db, g.today)

    @app.after_request
    def set_headers(response):
        if request.endpoint not in {"static", "plotly_js", "download"}:
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def go(page, **options):
        if page == "transactions":
            kind, category, _ = filters({
                "type": request.form.get("filter_type", ""),
                "category": request.form.get("filter_category", ""),
            })
            if kind:
                options["type"] = kind
            if category:
                options["category"] = category
        return redirect(url_for(page if page in PAGES else "dashboard", month=g.month, **options), code=303)

    def filters(values=None):
        values = request.args if values is None else values
        kind = values.get("type", "")
        if kind not in finance.CATEGORIES:
            kind = ""
        category = values.get("category", "")
        allowed = finance.CATEGORIES.get(kind, tuple(dict.fromkeys(
            category for values in finance.CATEGORIES.values() for category in values
        )))
        return kind, category if category in allowed else "", allowed

    def display(page):
        with storage.connect(g.database) as db:
            db.execute("BEGIN")
            all_rows = storage.get_transactions(db) if page in {"dashboard", "analysis", "forecast"} else []
            kind, category, allowed = filters()
            if page == "transactions":
                selected = storage.get_transactions(db, g.month, kind, category)
            else:
                selected = [row for row in all_rows if row["date"].startswith(g.month)]
            bills = storage.get_bills(db, g.month) if page in {"dashboard", "analysis", "settings"} else []
            target = storage.monthly_target(db, g.month) if page in {"dashboard", "analysis", "settings"} else 0
            dates = db.execute("SELECT min(date), max(date) FROM transactions").fetchone()
            edit = db.execute(
                "SELECT * FROM transactions WHERE id = ?", (request.args.get("edit", type=int),)
            ).fetchone() if request.args.get("edit") else None

        years = {g.today.year + offset for offset in range(-5, 6)}
        years.add(int(g.month[:4]))
        if dates[0]:
            years.update(range(int(dates[0][:4]), int(dates[1][:4]) + 1))
        years = sorted(years.intersection(range(EARLIEST_YEAR, LAST_YEAR + 1)), reverse=True)
        context = {
            "page": page, "pages": PAGES, "icons": FONT_ICONS, "today": g.today.isoformat(),
            "month": g.month, "current_month": g.current_month, "month_name": finance.month_label(g.month),
            "months": finance.MONTHS, "years": years, "is_demo": g.demo, "csrf": session["csrf"],
            "transaction_categories": finance.CATEGORIES, "category_style": finance.CATEGORY_STYLE,
            "selected": selected, "bills": bills, "target": target, "edit": edit,
            "open_add": request.args.get("add") == "1",
            "filter_kind": kind, "filter_category": category, "filter_categories": allowed,
            "download_available": bool(setting("DOWNLOAD")),
        }
        if page in {"dashboard", "analysis"}:
            monthly = finance.monthly_frame(all_rows)
            comparison = finance.comparison(monthly, g.month)
            breakdown = finance.spending_breakdown(selected)
            summary = finance.safe_summary(selected, g.month, g.today, target, bills)
            context.update(
                summary=summary,
                month_chart=charts.monthly_bars(comparison) if comparison.to_numpy().any() else None,
                donut_chart=charts.donut(breakdown) if breakdown else None,
                daily_chart=charts.daily_line(selected, g.month) if breakdown else None,
                legend=[(name, value, charts.COLORS[index], round(value * 100 / summary["spending"]))
                        for index, (name, value) in enumerate(breakdown)],
            )
        if page == "forecast":
            data = finance.projection(finance.monthly_frame(all_rows), g.today)
            context.update(forecast=data, forecast_chart=charts.forecast_line(data))
        return render_template(f"{page}.html", **context)

    @app.get("/")
    def dashboard():
        return display("dashboard")

    @app.get("/transaksi")
    def transactions():
        return display("transactions")

    @app.get("/analisis")
    def analysis():
        return display("analysis")

    @app.get("/proyeksi")
    def forecast():
        return display("forecast")

    @app.get("/pengaturan")
    def settings():
        return display("settings")

    @app.post("/mode")
    def toggle_mode():
        session["demo"] = not g.demo
        return go("dashboard")

    @app.post("/transaksi/simpan")
    @app.post("/transaksi/<int:transaction_id>/simpan")
    def save_transaction(transaction_id=None):
        destination = request.form.get("page", "transactions")
        try:
            fields = transaction_fields(request.form, g.today)
            with storage.connect(g.database) as db:
                if transaction_id is None:
                    storage.add_transaction(db, fields)
                else:
                    db.execute("BEGIN IMMEDIATE")
                    payment = db.execute(
                        "SELECT month FROM bill_payments WHERE transaction_id = ?", (transaction_id,)
                    ).fetchone()
                    if payment and (fields[0][:7] != payment["month"] or fields[1:3] != ("Pengeluaran", "Tagihan")):
                        raise ValueError("Transaksi tagihan harus tetap pada bulan yang sama dan kategori Tagihan.")
                    result = db.execute(
                        """UPDATE transactions SET date = ?, kind = ?, category = ?, amount = ?, note = ?
                           WHERE id = ?""", (*fields, transaction_id)
                    )
                    if not result.rowcount:
                        raise ValueError("Transaksi sudah tidak tersedia.")
        except ValueError as error:
            flash(str(error), "error")
            return go(destination, **({"edit": transaction_id} if transaction_id else {"add": 1}))
        flash("Perubahan transaksi disimpan." if transaction_id else "Transaksi ditambahkan.", "success")
        return go(destination)

    @app.post("/transaksi/<int:transaction_id>/hapus")
    def delete_transaction(transaction_id):
        with storage.connect(g.database) as db:
            result = db.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        if result.rowcount:
            flash("Transaksi dihapus.", "success")
        return go("transactions")

    @app.get("/transaksi/ekspor/<fmt>")
    def export_transactions(fmt):
        kind, category, _ = filters()
        with storage.connect(g.database) as db:
            rows = storage.get_transactions(db, g.month, kind, category)
        return export_table(rows, fmt, g.month)

    @app.post("/pengaturan/target")
    def save_target():
        try:
            amount = finance.parse_amount(request.form.get("amount", ""), allow_zero=True)
            with storage.connect(g.database) as db:
                storage.save_target(db, g.month, amount)
            flash("Target tabungan disimpan.", "success")
        except ValueError as error:
            flash(str(error), "error")
        return go("settings")

    @app.post("/pengaturan/tagihan")
    def add_bill():
        try:
            name = request.form.get("name", "").strip()
            if not 1 <= len(name) <= 80:
                raise ValueError("Nama tagihan harus berisi 1–80 karakter.")
            amount = finance.parse_amount(request.form.get("amount", ""))
            with storage.connect(g.database) as db:
                db.execute("INSERT INTO bills(name, amount, start_month) VALUES (?, ?, ?)",
                           (name, amount, g.month))
            flash("Tagihan rutin ditambahkan.", "success")
        except ValueError as error:
            flash(str(error), "error")
        return go("settings")

    @app.post("/pengaturan/tagihan/<int:bill_id>/bayar")
    def pay_bill(bill_id):
        try:
            if g.month > g.current_month:
                raise ValueError("Pembayaran bisa dicatat setelah periode tagihan dimulai.")
            if g.month == g.current_month:
                payment_date = g.today.isoformat()
            else:
                payment_date = (date.fromisoformat(f"{g.month}-01").replace(
                    day=monthrange(*map(int, g.month.split("-")))[1])).isoformat()
            with storage.connect(g.database) as db:
                storage.pay_bill(db, bill_id, g.month, payment_date)
            flash("Pembayaran tagihan dicatat sebagai pengeluaran.", "success")
        except ValueError as error:
            flash(str(error), "error")
        return go("settings")

    @app.post("/pengaturan/tagihan/<int:bill_id>/hentikan")
    def stop_bill(bill_id):
        with storage.connect(g.database) as db:
            storage.stop_bill(db, bill_id, g.month)
        flash("Tagihan rutin dihentikan mulai periode ini.", "success")
        return go("settings")

    @app.get("/api/proyeksi")
    def forecast_api():
        change = request.args.get("change", 0, type=int)
        if not -100 <= change <= 100:
            return jsonify(error="Perubahan pengeluaran harus antara −100% dan +100%."), 422
        try:
            extra = finance.parse_amount(request.args.get("extra", "0"), allow_zero=True)
        except ValueError as error:
            return jsonify(error=str(error)), 422
        with storage.connect(g.database) as db:
            data = finance.projection(finance.monthly_frame(storage.get_transactions(db)), g.today, change, extra)
        return jsonify(
            figure=charts.forecast_line(data),
            end=finance.rupiah(data["scenario"][-1]), baseline_end=finance.rupiah(data["base"][-1]),
            delta=finance.rupiah(data["scenario"][-1] - data["base"][-1]),
            surplus=finance.rupiah(data["scenario_surplus"]),
        )

    @app.get("/assets/plotly.js")
    def plotly_js():
        headers = {"Cache-Control": "public, max-age=86400", "Vary": "Accept-Encoding"}
        if request.accept_encodings["gzip"] > 0:
            headers["Content-Encoding"] = "gzip"
            script = compressed_plotly()
        else:
            script = get_plotlyjs()
        return app.response_class(script, mimetype="application/javascript", headers=headers)

    @app.get("/unduh")
    def download():
        path = setting("DOWNLOAD")
        if not path or not Path(path).is_file():
            abort(404)
        return send_file(path, as_attachment=True, download_name="AmanIn.zip")

    @app.errorhandler(sqlite3.OperationalError)
    def connection_problem(error):
        app.logger.error("Operasi SQLite gagal: %s", error)
        return "Penyimpanan sedang sibuk. Silakan coba lagi.", 503

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Jalankan aplikasi AmanIn.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--demo", action="store_true", help="Mulai dengan contoh transaksi.")
    args = parser.parse_args()
    application = create_app(start_demo=args.demo)
    print(f"AmanIn berjalan di http://{args.host}:{args.port}", flush=True)
    serve(application, host=args.host, port=args.port)
