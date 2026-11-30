# Copyright 2026 PT Aston Graphindo Indonesia
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

from unittest.mock import MagicMock, patch
from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class TestStockAgingTelegram(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param(
            "stock_aging_telegram_notify.enabled", "True"
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "stock_aging_telegram_notify.bot_token", "123456:TEST_TOKEN"
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "stock_aging_telegram_notify.chat_id", "-100123456789"
        )
        cls.product_mx = cls.env["product.product"].create({
            "name": "Test Produk Aging & <Special>",
            "default_code": "MX-001",
            "type": "product",
        })
        cls.product_ori = cls.env["product.product"].create({
            "name": "Produk ORI Aging",
            "default_code": "ORI-002",
            "type": "product",
        })
        cls.product_other = cls.env["product.product"].create({
            "name": "Produk Lain",
            "default_code": "ABC-999",
            "type": "product",
        })
        cls.location = cls.env.ref("stock.stock_location_stock")

    def test_01_send_aging_over_1_year_only(self):
        now = fields.Datetime.now()
        old_date = now - relativedelta(months=14)
        for prod in (self.product_mx, self.product_ori, self.product_other):
            self.env["stock.quant"].create({
                "product_id": prod.id,
                "location_id": self.location.id,
                "quantity": 10.0,
                "in_date": old_date,
            })
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b'{"ok": true}'
        mock_resp.json.return_value = {"ok": True}

        with patch(
            "odoo.addons.stock_aging_telegram_notify.models.stock_quant.requests.post",
            return_value=mock_resp,
        ) as mock_post:
            ok, msg = self.env["stock.quant"].send_stock_aging_telegram(
                include_warning=False,
                send_if_empty=True,
            )
            self.assertTrue(ok, msg)
            self.assertTrue(mock_post.called)
            payload = mock_post.call_args.kwargs["json"]
            self.assertEqual(payload["chat_id"], "-100123456789")
            self.assertIn("Test Produk Aging &amp; &lt;Special&gt;", payload["text"])
            self.assertIn("Produk ORI Aging", payload["text"])
            self.assertNotIn("Produk Lain", payload["text"])
            self.assertIn("12 Bulan", payload["text"])
