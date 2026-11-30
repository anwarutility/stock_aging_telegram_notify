# Copyright 2026 PT Aston Graphindo Indonesia
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

{
    "name": "Stock Aging Telegram Notification",
    "version": "16.0.1.0.0",
    "summary": "Otomatis kirim informasi stok berumur > 6 bulan dan > 1 tahun ke bot Telegram",
    "category": "Inventory/Inventory",
    "author": "PT Aston Graphindo Indonesia",
    "website": "https://www.astongraphindo.com",
    "depends": ["stock"],
    "data": [
        "data/ir_cron_data.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "auto_install": False,
    "license": "LGPL-3",
}
