# AmanIn

AmanIn adalah aplikasi web berbahasa Indonesia untuk mencatat arus kas pribadi, mengatur target tabungan, dan memperkirakan saldo 12 bulan ke depan. Aplikasi menggunakan Python, Flask, SQLite, Pandas, NumPy, dan Plotly.

## Menjalankan aplikasi

Ekstrak `AmanIn.zip`, buka folder `AmanIn` di terminal, lalu jalankan perintah berikut. Gunakan Python 3.10 atau versi lebih baru.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Pada Windows, aktifkan lingkungan virtual dengan `.venv\Scripts\activate`. Buka `http://127.0.0.1:3000` di browser. Gunakan `python app.py --demo` untuk mulai dengan data contoh, atau `--port 3001` jika port bawaan sedang dipakai.

SQLite membuat `runtime/keuangan.db` otomatis untuk data pribadi. Mode demo memakai `runtime/demo.db`. Tombol **Pakai data saya** berpindah ke ruang pribadi. Untuk mencadangkan data, hentikan aplikasi lalu salin `keuangan.db`. Direktori data bisa diatur dengan variabel lingkungan `AMANIN_DATA_DIR`. Zona waktu bawaan adalah Asia/Jakarta dan dapat diubah dengan `AMANIN_TIMEZONE`.

Aplikasi lokal ini dirancang untuk satu pengguna. Server secara bawaan hanya menerima akses dari perangkat yang menjalankannya.

## Cara perhitungan

- **Uang aman tersisa** = pendapatan − target tabungan − pengeluaran tercatat − cadangan tagihan rutin yang belum dibayar. Tanpa tagihan yang belum dibayar, cadangan bernilai nol. Gunakan **Catat pembayaran** pada daftar tagihan untuk sekaligus mencatat transaksi dan melepas cadangannya. Jika transaksi pembayaran dihapus, cadangan muncul kembali selama tagihan masih aktif.
- **Batas harian aman** menggunakan nilai uang aman minimal nol, dibagi jumlah hari tersisa dan dibulatkan ke bawah ke satu rupiah. Periode berjalan menyertakan hari ini. Periode mendatang memakai semua hari, dan periode yang sudah berakhir menampilkan tanda pisah.
- **Status** defisit untuk hasil negatif, menipis untuk hasil nol sampai 10% dari pendapatan, dan aman di atas ambang itu. Bulan kosong tanpa target maupun cadangan menampilkan status belum ada data.
- **Target tabungan** dan tagihan rutin berlaku mulai periode yang dipilih. Target terakhir diteruskan sampai ada perubahan. Menghentikan tagihan mengakhiri cadangan mulai periode yang dipilih.
- **Proyeksi** dimulai bulan depan. Rata-rata memakai bulan selesai dalam rentang riwayat, termasuk bulan kosong. Jika hanya ada data bulan berjalan, aplikasi memakai bulan tersebut sebagai dasar sementara. Saldo pembuka berasal dari seluruh transaksi yang tercatat. Simulasi menerapkan persentase pengeluaran dan tambahan pendapatan pada setiap bulan proyeksi.
- **Ekspor** CSV dan Excel memakai periode dan filter transaksi yang aktif.

## Struktur kode

- `app.py` menangani rute web, sesi, validasi formulir, dan ekspor.
- `storage.py` menangani skema dan operasi SQLite.
- `finance.py` menangani agregasi, uang aman, dan proyeksi.
- `charts.py` menyiapkan grafik Plotly.
- `demo.py` menyiapkan contoh transaksi di database demo.
- `templates/` dan `static/` memuat antarmuka dan aset.
