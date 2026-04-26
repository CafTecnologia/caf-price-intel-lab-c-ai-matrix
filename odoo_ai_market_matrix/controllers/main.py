from odoo import http


class AiMarketMatrixController(http.Controller):
    @http.route("/ai_market_matrix/ping", type="json", auth="user")
    def ping(self):
        return {"ok": True}
