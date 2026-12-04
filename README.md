# Stock Aging Telegram Notification (Odoo 16)

Modul Odoo 16 untuk mengirimkan laporan stok internal berumur lama (> 6 bulan dan > 1 tahun) secara otomatis maupun manual ke bot Telegram.

## Fitur
- Deteksi stok internal (`location_id.usage == 'internal'`, `quantity > 0`) berdasarkan `in_date` pada `stock.quant`.
- Filter awalan kode produk (default: `MX-,ORI-`).
- Konfigurasi langsung di **Inventory → Configuration → Settings** (Bot Token, Chat ID, batas bulan, filter kode produk).
- Tombol **Test Kirim (> 1 Tahun) ke Telegram** di Settings.
- Scheduled Action (`ir.cron`) otomatis setiap awal bulan (tanggal 1 pukul 08:00 WIB).
- Otomatis memecah pesan jika > 4096 karakter dan melampirkan file Excel (`.xlsx`) lengkap dengan kolom **HPP Satuan** dan **Total Nilai HPP**.

## Instalasi & Konfigurasi
1. Salin modul `stock_aging_telegram_notify` ke folder `custom-addons` Odoo 16 dan install modul.
2. Buka **Inventory → Configuration → Settings** → bagian **Notifikasi Telegram Stock Aging**.
3. Isi **Telegram Bot Token** dan **Telegram Chat ID** (ID user atau ID grup Telegram).
4. Klik **Save**, lalu klik **Test Kirim (> 1 Tahun) ke Telegram** untuk uji coba.

## Deployment & Upgrade per Instansi
Modul ini dipasang di dua instansi Odoo dengan database berbeda:

| Server / Instansi | Database | Perintah Upgrade |
|---|---|---|
| **AGI** (Production PT Aston Graphindo Indonesia) | `agi` | `sudo -u odoo odoo --config /etc/odoo/odoo.conf -d agi -u stock_aging_telegram_notify --stop-after-init` |
| **ASN** | `based` | `sudo -u odoo odoo --config /etc/odoo/odoo.conf -d based -u stock_aging_telegram_notify --stop-after-init` |

Pastikan menjalankan upgrade pada database sesuai instansi (`-d agi` di server AGI, atau `-d based` di server ASN), lalu restart service Odoo (`sudo systemctl restart odoo`).
