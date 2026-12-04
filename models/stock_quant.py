# Copyright 2026 PT Aston Graphindo Indonesia
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

import html
import io
import logging
from dateutil.relativedelta import relativedelta

try:
    import requests
except ImportError:
    requests = None

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

TELEGRAM_MAX_LEN = 4096
MAX_LINES_PER_SECTION = 25


class StockQuant(models.Model):
    _inherit = "stock.quant"

    @api.model
    def _get_stock_aging_telegram_config(self):
        icp = self.env["ir.config_parameter"].sudo()
        enabled_raw = icp.get_param("stock_aging_telegram_notify.enabled", "True")
        enabled = str(enabled_raw).lower() in ("1", "true", "yes")
        token = (icp.get_param("stock_aging_telegram_notify.bot_token") or "").strip()
        chat_id = (icp.get_param("stock_aging_telegram_notify.chat_id") or "").strip()
        try:
            warn_months = max(1, int(icp.get_param("stock_aging_telegram_notify.warn_months", 6)))
        except (TypeError, ValueError):
            warn_months = 6
        try:
            critical_months = max(
                warn_months + 1,
                int(icp.get_param("stock_aging_telegram_notify.critical_months", 12)),
            )
        except (TypeError, ValueError):
            critical_months = 12
        prefixes_raw = icp.get_param(
            "stock_aging_telegram_notify.product_code_prefixes",
            "MX-,ORI-",
        )
        prefixes = [p.strip() for p in (prefixes_raw or "").split(",") if p.strip()]
        return {
            "enabled": enabled,
            "token": token,
            "chat_id": chat_id,
            "warn_months": warn_months,
            "critical_months": critical_months,
            "prefixes": prefixes,
        }

    @api.model
    def _find_aged_quants(self, cutoff_dt, upper_dt=None, prefixes=None):
        domain = [
            ("location_id.usage", "=", "internal"),
            ("quantity", ">", 0),
            ("in_date", "<=", cutoff_dt),
        ]
        if upper_dt:
            domain.append(("in_date", ">", upper_dt))
        if prefixes:
            if len(prefixes) == 1:
                domain.append(("product_id.default_code", "=ilike", f"{prefixes[0]}%"))
            else:
                domain.extend(["|"] * (len(prefixes) - 1))
                for prefix in prefixes:
                    domain.append(("product_id.default_code", "=ilike", f"{prefix}%"))
        return self.search(domain, order="in_date asc")

    @api.model
    def _format_quant_line(self, quant):
        product = html.escape(quant.product_id.display_name or "-")
        location = html.escape(quant.location_id.complete_name or "-")
        lot_str = f" | Lot: {html.escape(quant.lot_id.name)}" if quant.lot_id else ""
        in_date = quant.in_date.strftime("%d-%m-%Y") if quant.in_date else "-"
        qty_str = f"{quant.quantity:g}"
        uom = html.escape(quant.product_uom_id.name or "")
        return f"• <b>{product}</b>{lot_str}\n  Lok: {location} | Qty: <b>{qty_str} {uom}</b> | Masuk: {in_date}"

    @api.model
    def _split_telegram_chunks(self, text, limit=TELEGRAM_MAX_LEN):
        if len(text) <= limit:
            return [text]
        chunks = []
        current = []
        current_len = 0
        for line in text.splitlines(keepends=True):
            if current_len + len(line) > limit and current:
                chunks.append("".join(current))
                current = [line]
                current_len = len(line)
            else:
                current.append(line)
                current_len += len(line)
        if current:
            chunks.append("".join(current))
        return chunks

    @api.model
    def _format_aging_message(
        self,
        quants_critical,
        quants_warning,
        critical_months,
        warn_months,
        include_warning=True,
    ):
        lines = ["<b>📦 LAPORAN STOK AGING ODOO</b>", ""]
        if quants_critical:
            lines.append(
                f"🔴 <b>Umur &gt; {critical_months} Bulan ({len(quants_critical)} item):</b>"
            )
            for q in quants_critical[:MAX_LINES_PER_SECTION]:
                lines.append(self._format_quant_line(q))
            if len(quants_critical) > MAX_LINES_PER_SECTION:
                lines.append(
                    f"<i>...dan {len(quants_critical) - MAX_LINES_PER_SECTION} item lainnya (lihat lampiran Excel).</i>"
                )
            lines.append("")

        if include_warning and quants_warning:
            lines.append(
                f"🟡 <b>Umur {warn_months} - {critical_months} Bulan ({len(quants_warning)} item):</b>"
            )
            for q in quants_warning[:MAX_LINES_PER_SECTION]:
                lines.append(self._format_quant_line(q))
            if len(quants_warning) > MAX_LINES_PER_SECTION:
                lines.append(
                    f"<i>...dan {len(quants_warning) - MAX_LINES_PER_SECTION} item lainnya (lihat lampiran Excel).</i>"
                )
            lines.append("")

        return "\n".join(lines).strip()

    @api.model
    def _build_aging_xlsx(self, quants_critical, quants_warning, critical_months, warn_months):
        if xlsxwriter is None:
            raise UserError("Library python 'xlsxwriter' tidak tersedia di server.")
        buf = io.BytesIO()
        workbook = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = workbook.add_worksheet("Stock Aging")

        header_fmt = workbook.add_format({
            "bold": True,
            "font_color": "#FFFFFF",
            "bg_color": "#1F4E78",
            "border": 1,
            "align": "center",
            "valign": "vcenter",
        })
        text_fmt = workbook.add_format({"border": 1, "valign": "vcenter"})
        qty_fmt = workbook.add_format({"border": 1, "num_format": "#,##0.##", "valign": "vcenter"})
        money_fmt = workbook.add_format({"border": 1, "num_format": "#,##0", "valign": "vcenter"})
        int_fmt = workbook.add_format({"border": 1, "num_format": "#,##0", "align": "right", "valign": "vcenter"})
        total_label_fmt = workbook.add_format({
            "bold": True,
            "bg_color": "#D9E1F2",
            "border": 1,
            "align": "right",
            "valign": "vcenter",
        })
        total_qty_fmt = workbook.add_format({
            "bold": True,
            "bg_color": "#D9E1F2",
            "border": 1,
            "num_format": "#,##0.##",
            "valign": "vcenter",
        })
        total_money_fmt = workbook.add_format({
            "bold": True,
            "bg_color": "#D9E1F2",
            "border": 1,
            "num_format": "#,##0",
            "valign": "vcenter",
        })

        headers = [
            "Kategori Umur",
            "Kode Produk",
            "Nama Produk",
            "Lot/Serial",
            "Lokasi",
            "Qty",
            "Satuan",
            "HPP Satuan",
            "Total Nilai HPP",
            "Tanggal Masuk",
            "Umur (Hari)",
        ]
        col_widths = [len(h) + 2 for h in headers]

        for col, h in enumerate(headers):
            ws.write(0, col, h, header_fmt)
        ws.set_row(0, 24)
        ws.freeze_panes(1, 0)

        now = fields.Datetime.now()
        groups = [
            (f"> {critical_months} Bulan", quants_critical),
            (f"{warn_months} - {critical_months} Bulan", quants_warning),
        ]

        row_idx = 1
        for label, quants in groups:
            for q in quants:
                days = (now - q.in_date).days if q.in_date else 0
                hpp = q.product_id.with_company(q.company_id).standard_price or 0.0
                total_hpp = (q.quantity or 0.0) * hpp
                in_date_str = q.in_date.strftime("%Y-%m-%d") if q.in_date else ""

                vals = [
                    (label, text_fmt),
                    (q.product_id.default_code or "", text_fmt),
                    (q.product_id.name or "", text_fmt),
                    (q.lot_id.name or "", text_fmt),
                    (q.location_id.complete_name or "", text_fmt),
                    (q.quantity or 0.0, qty_fmt),
                    (q.product_uom_id.name or "", text_fmt),
                    (hpp, money_fmt),
                    (total_hpp, money_fmt),
                    (in_date_str, text_fmt),
                    (days, int_fmt),
                ]
                for col, (val, fmt) in enumerate(vals):
                    ws.write(row_idx, col, val, fmt)
                    display_len = len(f"{val:,.0f}" if isinstance(val, (int, float)) else str(val)) + 2
                    if display_len > col_widths[col]:
                        col_widths[col] = min(display_len, 45)
                row_idx += 1

        if row_idx > 1:
            ws.merge_range(row_idx, 0, row_idx, 4, "GRAND TOTAL", total_label_fmt)
            ws.write_formula(row_idx, 5, f"=SUM(F2:F{row_idx})", total_qty_fmt)
            ws.write(row_idx, 6, "", total_label_fmt)
            ws.write(row_idx, 7, "", total_label_fmt)
            ws.write_formula(row_idx, 8, f"=SUM(I2:I{row_idx})", total_money_fmt)
            ws.write(row_idx, 9, "", total_label_fmt)
            ws.write(row_idx, 10, "", total_label_fmt)

        for col, width in enumerate(col_widths):
            ws.set_column(col, col, width)

        workbook.close()
        return buf.getvalue()

    @api.model
    def _send_telegram_message(self, token, chat_id, text):
        if requests is None:
            return False, "Library python 'requests' tidak tersedia."
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        for chunk in self._split_telegram_chunks(text):
            try:
                resp = requests.post(
                    url,
                    json={
                        "chat_id": chat_id,
                        "text": chunk,
                        "parse_mode": "HTML",
                    },
                    timeout=15,
                )
                data = resp.json() if resp.content else {}
                if resp.status_code != 200 or not data.get("ok"):
                    err_desc = data.get("description") or resp.text[:200]
                    _logger.error("Telegram sendMessage error: %s", err_desc)
                    return False, f"Telegram API error: {err_desc}"
            except Exception as exc:
                _logger.exception("Gagal kirim pesan Telegram stock aging")
                return False, f"Gagal koneksi ke Telegram: {exc}"
        return True, "OK"

    @api.model
    def _send_telegram_document(
        self,
        token,
        chat_id,
        filename,
        content_bytes,
        caption="",
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ):
        if requests is None:
            return False, "Library python 'requests' tidak tersedia."
        url = f"https://api.telegram.org/bot{token}/sendDocument"
        try:
            resp = requests.post(
                url,
                data={"chat_id": chat_id, "caption": caption[:1024]},
                files={"document": (filename, content_bytes, mime_type)},
                timeout=20,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code != 200 or not data.get("ok"):
                err_desc = data.get("description") or resp.text[:200]
                _logger.error("Telegram sendDocument error: %s", err_desc)
                return False, f"Telegram sendDocument error: {err_desc}"
        except Exception as exc:
            _logger.exception("Gagal kirim dokumen Excel Telegram stock aging")
            return False, f"Gagal kirim Excel ke Telegram: {exc}"
        return True, "OK"

    @api.model
    def send_stock_aging_telegram(
        self,
        include_warning=True,
        send_if_empty=False,
        token=None,
        chat_id=None,
    ):
        cfg = self._get_stock_aging_telegram_config()
        bot_token = (token or cfg["token"]).strip()
        target_chat = (chat_id or cfg["chat_id"]).strip()

        if not bot_token or not target_chat:
            return False, "Telegram Bot Token atau Chat ID belum diisi."

        now = fields.Datetime.now()
        limit_critical = now - relativedelta(months=cfg["critical_months"])
        limit_warn = now - relativedelta(months=cfg["warn_months"])

        quants_critical = self._find_aged_quants(
            limit_critical, prefixes=cfg["prefixes"]
        )
        quants_warning = (
            self._find_aged_quants(
                limit_warn, upper_dt=limit_critical, prefixes=cfg["prefixes"]
            )
            if include_warning
            else self.browse()
        )

        if not quants_critical and not quants_warning:
            if not send_if_empty:
                return True, "Tidak ada stok aging yang memenuhi kriteria."
            ok, err = self._send_telegram_message(
                bot_token,
                target_chat,
                f"✅ <b>Info Stok Aging</b>\nTidak ada stok internal yang berumur &gt; {cfg['critical_months']} bulan saat ini.",
            )
            return ok, ("Pesan info kosong terkirim ke Telegram." if ok else err)

        message = self._format_aging_message(
            quants_critical,
            quants_warning,
            cfg["critical_months"],
            cfg["warn_months"],
            include_warning=include_warning,
        )
        ok, err = self._send_telegram_message(bot_token, target_chat, message)
        if not ok:
            return False, err

        xlsx_bytes = self._build_aging_xlsx(
            quants_critical,
            quants_warning,
            cfg["critical_months"],
            cfg["warn_months"],
        )
        doc_ok, doc_err = self._send_telegram_document(
            bot_token,
            target_chat,
            f"stock_aging_{now.strftime('%Y%m%d')}.xlsx",
            xlsx_bytes,
            caption="Lampiran lengkap daftar stok aging + HPP (Excel).",
        )
        if not doc_ok:
            return False, doc_err

        total = len(quants_critical) + len(quants_warning)
        return True, f"Berhasil mengirim {total} item stok aging ke Telegram."

    @api.model
    def _cron_notify_stock_aging(self):
        cfg = self._get_stock_aging_telegram_config()
        if not cfg["enabled"]:
            _logger.info("Notifikasi Telegram stock aging nonaktif, cron dilewati.")
            return
        ok, msg = self.send_stock_aging_telegram(include_warning=True, send_if_empty=False)
        if not ok:
            _logger.warning("Cron stock aging Telegram gagal: %s", msg)
        else:
            _logger.info("Cron stock aging Telegram: %s", msg)
