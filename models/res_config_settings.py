# Copyright 2026 PT Aston Graphindo Indonesia
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

from odoo import _, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    stock_aging_telegram_enabled = fields.Boolean(
        string="Aktifkan Notifikasi Telegram Stock Aging",
        config_parameter="stock_aging_telegram_notify.enabled",
        default=True,
    )
    stock_aging_telegram_bot_token = fields.Char(
        string="Telegram Bot Token",
        config_parameter="stock_aging_telegram_notify.bot_token",
        help="Token bot dari @BotFather (misal untuk @asisten_inventory_bot).",
    )
    stock_aging_telegram_chat_id = fields.Char(
        string="Telegram Chat ID",
        config_parameter="stock_aging_telegram_notify.chat_id",
        help="Chat ID user atau grup Telegram tujuan (grup diawali tanda minus, misal -100xxxx).",
    )
    stock_aging_warn_months = fields.Integer(
        string="Batas Peringatan (Bulan)",
        config_parameter="stock_aging_telegram_notify.warn_months",
        default=6,
    )
    stock_aging_critical_months = fields.Integer(
        string="Batas Kritis (Bulan)",
        config_parameter="stock_aging_telegram_notify.critical_months",
        default=12,
    )
    stock_aging_product_code_prefixes = fields.Char(
        string="Filter Awalan Kode Produk",
        config_parameter="stock_aging_telegram_notify.product_code_prefixes",
        default="MX-,ORI-",
        help="Pisahkan dengan koma (misal: MX-,ORI-). Kosongkan untuk semua produk.",
    )

    def action_test_send_stock_aging_1y(self):
        """Test kirim laporan stok berumur > 1 tahun ke Telegram dari Settings."""
        self.ensure_one()
        self.execute()
        ok, msg = self.env["stock.quant"].send_stock_aging_telegram(
            include_warning=False,
            send_if_empty=True,
            token=self.stock_aging_telegram_bot_token,
            chat_id=self.stock_aging_telegram_chat_id,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Test Telegram Stock Aging (> 1 Tahun)"),
                "message": msg,
                "type": "success" if ok else "danger",
                "sticky": False,
            },
        }
