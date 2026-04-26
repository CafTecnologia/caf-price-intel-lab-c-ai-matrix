import base64

from odoo import fields, models
from odoo.exceptions import UserError


ROW_FIELD_MAP = {
    "item": "item",
    "name_description": "name_description",
    "technical_description": "technical_description",
    "quantity": "quantity",
    "sheet_analysis": "sheet_analysis",
    "source_1_price": "source_1_price",
    "source_2_price": "source_2_price",
    "source_3_price": "source_3_price",
    "optimistic_cost": "optimistic_cost",
    "moderate_cost": "moderate_cost",
    "weighted_unit_cost": "weighted_unit_cost",
    "weighted_total_cost": "weighted_total_cost",
    "reference_ceiling_unit_price": "reference_ceiling_unit_price",
    "viability_margin": "viability_margin",
    "source_summary_observations": "source_summary_observations",
}


class AiMarketMatrixJob(models.Model):
    _name = "ai.market.matrix.job"
    _description = "AI Market Matrix Job"
    _order = "create_date desc"

    name = fields.Char(default="Nuevo analisis", required=True)
    service_url = fields.Char(default=lambda self: self._default_service_url(), required=True)
    provider = fields.Selection(
        [
            ("demo", "Demo local"),
            ("openai", "OpenAI"),
            ("anthropic", "Anthropic"),
            ("ollama", "Ollama"),
        ],
        default="demo",
        required=True,
    )
    file_data = fields.Binary(required=True)
    file_name = fields.Char()
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("done", "Procesado"),
            ("error", "Error"),
        ],
        default="draft",
        required=True,
    )
    external_job_id = fields.Char(readonly=True)
    error_message = fields.Text(readonly=True)
    result_json = fields.Text(readonly=True)
    line_ids = fields.One2many("ai.market.matrix.line", "job_id", string="Matriz")

    def _default_service_url(self):
        return self.env["ir.config_parameter"].sudo().get_param(
            "ai_market_matrix.service_url", "http://127.0.0.1:8000"
        )

    def action_process(self):
        self.ensure_one()
        if not self.file_data:
            raise UserError("Carga un archivo antes de procesar.")

        try:
            import requests
        except ImportError as exc:
            raise UserError("El servidor Odoo necesita la libreria Python requests.") from exc

        filename = self.file_name or self.name or "archivo"
        url = f"{self.service_url.rstrip('/')}/api/jobs"
        files = {"file": (filename, base64.b64decode(self.file_data))}
        data = {"provider": self.provider}

        try:
            response = requests.post(url, files=files, data=data, timeout=300)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            self.write({"state": "error", "error_message": str(exc)})
            raise UserError(f"No fue posible procesar el archivo: {exc}") from exc

        self.line_ids.unlink()
        lines = []
        for row in payload.get("rows", []):
            line_values = {target: row.get(source, "") for source, target in ROW_FIELD_MAP.items()}
            lines.append((0, 0, line_values))

        self.write(
            {
                "state": "done",
                "external_job_id": payload.get("id"),
                "error_message": False,
                "result_json": response.text,
                "line_ids": lines,
            }
        )

    def action_open_export(self):
        self.ensure_one()
        if not self.external_job_id:
            raise UserError("Procesa el archivo antes de exportar.")
        return {
            "type": "ir.actions.act_url",
            "target": "new",
            "url": f"{self.service_url.rstrip('/')}/api/jobs/{self.external_job_id}/export.xlsx",
        }


class AiMarketMatrixLine(models.Model):
    _name = "ai.market.matrix.line"
    _description = "AI Market Matrix Line"
    _order = "id asc"

    job_id = fields.Many2one("ai.market.matrix.job", required=True, ondelete="cascade")
    item = fields.Char(string="Item")
    name_description = fields.Text(string="Nombre o descripcion")
    technical_description = fields.Text(string="Descripcion o ficha tecnica")
    quantity = fields.Char(string="Cant")
    sheet_analysis = fields.Text(string="Analisis de Ficha")
    source_1_price = fields.Char(string="Fuente 1 (Precio)")
    source_2_price = fields.Char(string="Fuente 2 (Precio)")
    source_3_price = fields.Char(string="Fuente 3 (Precio)")
    optimistic_cost = fields.Char(string="Costo Optimista")
    moderate_cost = fields.Char(string="Costo Moderado")
    weighted_unit_cost = fields.Char(string="Costo Ponderado Unit")
    weighted_total_cost = fields.Char(string="Costo Ponderado Total")
    reference_ceiling_unit_price = fields.Char(string="Precio Referencia Techo Unit")
    viability_margin = fields.Char(string="Viabilidad / Margen")
    source_summary_observations = fields.Text(string="Resumen de Fuentes y Observaciones")
