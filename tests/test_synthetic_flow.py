import asyncio
from io import BytesIO

import httpx
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from backend.ai_providers import PROVIDERS, ProviderTestResult
from backend.config import settings
from backend.constants import FINAL_HEADERS
from backend.document_parser import ExtractedDocument
from backend.main import app
from backend.normalization import normalize_rows


def _client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_path", tmp_path / "test.sqlite3")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(settings, "upload_dir", upload_dir)
    return TestClient(app)


def _sample_xlsx() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Anexo tecnico"
    sheet.append(["Item", "Nombre o descripcion", "Ficha tecnica", "Cantidad", "Precio techo unit"])
    sheet.append([
        1,
        "Multimetro digital profesional",
        "Rango 600V, True RMS, categoria CAT III, puntas incluidas",
        3,
        350000,
    ])
    sheet.append([
        2,
        "Bomba de vacio HVAC",
        "Capacidad 5 CFM, doble etapa, aceite incluido",
        2,
        820000,
    ])
    sheet.append([
        3,
        "Calibrador pie de rey",
        "Acero inoxidable, precision 0,02 mm, rango 0-150 mm",
        5,
        160000,
    ])
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_upload_xlsx_demo_provider_and_export(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        response = client.post(
            "/api/projects",
            data={"provider": "demo", "project_name": "Benchmark HVAC"},
            files={
                "file": (
                    "anexo_tecnico.xlsx",
                    _sample_xlsx(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["status"] == "completed"
        assert payload["provider"] == "demo"
        assert payload["name"] == "Benchmark HVAC"
        assert len(payload["rows"]) == 3
        assert payload["rows"][0]["item"] == "1"
        assert "Multimetro" in payload["rows"][0]["name_description"]
        assert payload["rows"][0]["reference_ceiling_unit_price"] == "$ 350.000"

        export = client.get(f"/api/projects/{payload['id']}/export.xlsx")
        assert export.status_code == 200
        workbook = load_workbook(BytesIO(export.content))
        sheet = workbook.active
        headers = [sheet.cell(1, idx).value for idx in range(1, len(FINAL_HEADERS) + 1)]
        assert headers == FINAL_HEADERS
        assert sheet.max_row == 4


def test_csv_upload_uses_same_matrix_shape(tmp_path, monkeypatch):
    csv_payload = (
        "Item,Descripcion,Ficha tecnica,Cant,Precio referencia\n"
        "1,Termohigrometro digital,Rango humedad 10-90% precision profesional,4,210000\n"
        "2,Kit herramientas electricas,Kit obligatorio con estuche y puntas,1,500000\n"
    ).encode("utf-8")

    with _client(tmp_path, monkeypatch) as client:
        response = client.post(
            "/api/projects",
            data={"provider": "demo"},
            files={"file": ("items.csv", csv_payload, "text/csv")},
        )

        assert response.status_code == 200, response.text
        rows = response.json()["rows"]
        assert len(rows) == 2
        assert set(rows[0].keys()) == {
            "item",
            "name_description",
            "technical_description",
            "quantity",
            "sheet_analysis",
            "source_1_price",
            "source_2_price",
            "source_3_price",
            "optimistic_cost",
            "moderate_cost",
            "weighted_unit_cost",
            "weighted_total_cost",
            "reference_ceiling_unit_price",
            "viability_margin",
            "source_summary_observations",
        }


def test_normalization_calculates_weighted_total_and_margin():
    rows = normalize_rows(
        [
            {
                "item": "1",
                "name_description": "Equipo de prueba",
                "quantity": "3",
                "optimistic_cost": "100000",
                "moderate_cost": "120000",
                "reference_ceiling_unit_price": "150000",
            }
        ]
    )

    row = rows[0]
    assert row["weighted_unit_cost"] == "$ 110.000"
    assert row["weighted_total_cost"] == "$ 330.000"
    assert row["viability_margin"] == "Holgura +36%"


def test_config_save_is_used_as_default_for_new_projects(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        initial = client.get("/api/config")
        assert initial.status_code == 200
        assert initial.json()["default_provider"] == "demo"

        saved = client.post(
            "/api/config",
            json={
                "provider": "deepseek",
                "api_key": "dsk_test_1234567890",
                "model": "deepseek-chat",
                "base_url": "https://api.deepseek.com",
                "set_as_default": True,
            },
        )
        assert saved.status_code == 200, saved.text
        payload = saved.json()
        assert payload["default_provider"] == "deepseek"
        assert payload["providers"]["deepseek"]["model"] == "deepseek-chat"
        assert payload["providers"]["deepseek"]["has_api_key"] is True

        providers = client.get("/api/providers")
        assert providers.status_code == 200
        providers_payload = providers.json()
        assert providers_payload["default"] == "deepseek"
        assert any(
            item["name"] == "deepseek" and item["configured"] is True
            for item in providers_payload["providers"]
        )


def test_config_connection_test_endpoint_uses_provider_handler(tmp_path, monkeypatch):
    async def fake_test_connection(self, provider_config):
        return ProviderTestResult(
            ok=True,
            provider=self.name,
            model=provider_config["model"],
            message=f"Conexion valida con {provider_config['model']}.",
        )

    monkeypatch.setattr(type(PROVIDERS["openai"]), "test_connection", fake_test_connection)

    with _client(tmp_path, monkeypatch) as client:
        response = client.post(
            "/api/config/test",
            json={
                "provider": "openai",
                "api_key": "sk-test-abcdef123456",
                "model": "gpt-5-mini",
                "base_url": "https://api.openai.com/v1",
                "options": {"web_search": True},
            },
        )

        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["ok"] is True
        assert payload["provider"] == "openai"
        assert payload["model"] == "gpt-5-mini"


def test_gemini_web_search_option_persists_in_config(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        save = client.post(
            "/api/config",
            json={
                "provider": "gemini",
                "api_key": "gem-test-123",
                "model": "gemini-3.1-pro-preview",
                "base_url": "https://generativelanguage.googleapis.com/v1beta",
                "options": {"web_search": True},
                "set_as_default": True,
            },
        )
        assert save.status_code == 200, save.text

        config = client.get("/api/config")
        assert config.status_code == 200
        gemini = config.json()["providers"]["gemini"]
        assert gemini["options"]["web_search"] is True
        assert config.json()["default_provider"] == "gemini"


def test_gemini_analyze_adds_google_search_tool_when_enabled(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": (
                                        '{"rows":[{"item":"1","name_description":"A","technical_description":"B",'
                                        '"quantity":"1","sheet_analysis":"Abierta","source_1_price":"",'
                                        '"source_2_price":"","source_3_price":"","optimistic_cost":"N/D",'
                                        '"moderate_cost":"N/D","weighted_unit_cost":"N/D","weighted_total_cost":"N/D",'
                                        '"reference_ceiling_unit_price":"","viability_margin":"",'
                                        '"source_summary_observations":"ok"}]}'
                                    )
                                }
                            ]
                        }
                    }
                ]
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, params=None, json=None):
            captured["url"] = url
            captured["params"] = params
            captured["json"] = json
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    document = ExtractedDocument(
        filename="demo.txt",
        suffix=".txt",
        text="Item 1\tProducto demo\tFicha demo\t1",
        metadata={},
        warnings=[],
    )
    provider_config = {
        "api_key": "gem-test-123",
        "model": "gemini-3-flash-preview",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "options": {"web_search": True},
    }

    result = asyncio.run(PROVIDERS["gemini"].analyze(document, provider_config))
    assert result.provider == "gemini"
    assert captured["json"]["tools"] == [{"google_search": {}}]
