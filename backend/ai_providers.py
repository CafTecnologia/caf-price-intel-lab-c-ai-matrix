from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from .config import settings
from .constants import OUTPUT_JSON_SCHEMA
from .document_parser import ExtractedDocument
from .normalization import normalize_rows, parse_ai_json
from .prompt import SYSTEM_INSTRUCTIONS, build_prompt
from .provider_catalog import PROVIDER_DEFINITIONS


@dataclass
class AnalysisResult:
    rows: list[dict[str, str]]
    raw_response: str
    provider: str


@dataclass
class ProviderTestResult:
    ok: bool
    provider: str
    model: str
    message: str
    details: dict[str, Any] | None = None


class BaseProvider:
    name = "base"
    label = "Base"

    async def analyze(
        self, document: ExtractedDocument, provider_config: dict[str, Any]
    ) -> AnalysisResult:
        raise NotImplementedError

    async def test_connection(
        self, provider_config: dict[str, Any]
    ) -> ProviderTestResult:
        raise NotImplementedError


class DemoProvider(BaseProvider):
    name = "demo"
    label = "Demo local"

    async def analyze(
        self, document: ExtractedDocument, provider_config: dict[str, Any]
    ) -> AnalysisResult:
        rows = _demo_extract_rows(document.text)
        if not rows:
            rows = [
                {
                    "item": "1",
                    "name_description": "N/D",
                    "technical_description": document.text[:900].strip(),
                    "quantity": "",
                    "sheet_analysis": "Ficha insuficiente; no se detecto tabla estructurada.",
                    "source_1_price": "",
                    "source_2_price": "",
                    "source_3_price": "",
                    "optimistic_cost": "N/D",
                    "moderate_cost": "N/D",
                    "weighted_unit_cost": "N/D",
                    "weighted_total_cost": "N/D",
                    "reference_ceiling_unit_price": "",
                    "viability_margin": "",
                    "source_summary_observations": "Analisis demo local sin busqueda real de fuentes.",
                }
            ]

        normalized = normalize_rows(rows)
        return AnalysisResult(
            rows=normalized,
            raw_response=json.dumps({"rows": normalized}, ensure_ascii=False),
            provider=self.name,
        )

    async def test_connection(
        self, provider_config: dict[str, Any]
    ) -> ProviderTestResult:
        return ProviderTestResult(
            ok=True,
            provider=self.name,
            model=provider_config.get("model", "demo-local"),
            message="Modo demo disponible. No requiere API key.",
        )


class OpenAIProvider(BaseProvider):
    name = "openai"
    label = "OpenAI"

    async def analyze(
        self, document: ExtractedDocument, provider_config: dict[str, Any]
    ) -> AnalysisResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        payload: dict[str, Any] = {
            "model": provider_config["model"],
            "instructions": SYSTEM_INSTRUCTIONS,
            "input": build_prompt(document),
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "market_matrix",
                    "strict": True,
                    "schema": OUTPUT_JSON_SCHEMA,
                }
            },
        }
        if provider_config.get("options", {}).get("web_search", True):
            payload["tools"] = [{"type": "web_search_preview"}]

        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.post(
                f"{base_url}/responses",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            response_payload = response.json()

        text = _extract_openai_text(response_payload)
        rows = normalize_rows(parse_ai_json(text))
        return AnalysisResult(rows=rows, raw_response=text, provider=self.name)

    async def test_connection(
        self, provider_config: dict[str, Any]
    ) -> ProviderTestResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        model = provider_config["model"]
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.get(
                f"{base_url}/models/{model}",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            payload = response.json()
        return ProviderTestResult(
            ok=True,
            provider=self.name,
            model=model,
            message=f"Conexion valida con {payload.get('id', model)}.",
        )


class DeepSeekProvider(BaseProvider):
    name = "deepseek"
    label = "DeepSeek"

    async def analyze(
        self, document: ExtractedDocument, provider_config: dict[str, Any]
    ) -> AnalysisResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        model = provider_config["model"]
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {"role": "user", "content": build_prompt(document)},
            ],
            "max_tokens": 12000,
            "response_format": {"type": "json_object"},
        }
        if model != "deepseek-reasoner":
            payload["temperature"] = 0.1
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            response_payload = response.json()

        text = _extract_openai_chat_text(response_payload)
        rows = normalize_rows(parse_ai_json(text))
        return AnalysisResult(rows=rows, raw_response=text, provider=self.name)

    async def test_connection(
        self, provider_config: dict[str, Any]
    ) -> ProviderTestResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        model = provider_config["model"]
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.get(
                f"{base_url}/models",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            payload = response.json()
        available = {item.get("id") for item in payload.get("data", [])}
        if model not in available:
            raise RuntimeError(
                f"La API responde, pero el modelo {model} no aparece en /models."
            )
        return ProviderTestResult(
            ok=True,
            provider=self.name,
            model=model,
            message=f"Conexion valida con {model}.",
        )


class GeminiProvider(BaseProvider):
    name = "gemini"
    label = "Gemini"

    async def analyze(
        self, document: ExtractedDocument, provider_config: dict[str, Any]
    ) -> AnalysisResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        model = provider_config["model"]
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTIONS}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": build_prompt(document)}],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        if provider_config.get("options", {}).get("web_search", True):
            payload["tools"] = [{"google_search": {}}]
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.post(
                f"{base_url}/models/{model}:generateContent",
                params={"key": api_key},
                json=payload,
            )
            response.raise_for_status()
            response_payload = response.json()

        text = _extract_gemini_text(response_payload)
        rows = normalize_rows(parse_ai_json(text))
        return AnalysisResult(rows=rows, raw_response=text, provider=self.name)

    async def test_connection(
        self, provider_config: dict[str, Any]
    ) -> ProviderTestResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        model = provider_config["model"]
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.get(
                f"{base_url}/models/{model}",
                params={"key": api_key},
            )
            response.raise_for_status()
            payload = response.json()
        return ProviderTestResult(
            ok=True,
            provider=self.name,
            model=model,
            message=f"Conexion valida con {payload.get('name', f'models/{model}')}.",
        )


class ClaudeProvider(BaseProvider):
    name = "claude"
    label = "Claude"

    async def analyze(
        self, document: ExtractedDocument, provider_config: dict[str, Any]
    ) -> AnalysisResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        payload = {
            "model": provider_config["model"],
            "max_tokens": 12000,
            "temperature": 0.1,
            "system": SYSTEM_INSTRUCTIONS,
            "messages": [{"role": "user", "content": build_prompt(document)}],
        }
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.post(
                f"{base_url}/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            response_payload = response.json()

        text = "\n".join(
            block.get("text", "")
            for block in response_payload.get("content", [])
            if block.get("type") == "text"
        )
        rows = normalize_rows(parse_ai_json(text))
        return AnalysisResult(rows=rows, raw_response=text, provider=self.name)

    async def test_connection(
        self, provider_config: dict[str, Any]
    ) -> ProviderTestResult:
        api_key = _required_api_key(self.name, provider_config)
        base_url = _provider_base_url(self.name, provider_config)
        model = provider_config["model"]
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            response = await client.get(
                f"{base_url}/v1/models",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
            )
            response.raise_for_status()
            payload = response.json()
        available = {item.get("id") for item in payload.get("data", [])}
        if model not in available:
            raise RuntimeError(
                f"La API responde, pero el modelo {model} no aparece en /v1/models."
            )
        return ProviderTestResult(
            ok=True,
            provider=self.name,
            model=model,
            message=f"Conexion valida con {model}.",
        )


PROVIDERS: dict[str, BaseProvider] = {
    "demo": DemoProvider(),
    "openai": OpenAIProvider(),
    "deepseek": DeepSeekProvider(),
    "gemini": GeminiProvider(),
    "claude": ClaudeProvider(),
}


def get_provider(name: str | None) -> BaseProvider:
    provider_name = normalize_provider_name(name or "demo")
    if provider_name not in PROVIDERS:
        raise ValueError(f"Proveedor IA no soportado: {provider_name}")
    return PROVIDERS[provider_name]


def normalize_provider_name(name: str) -> str:
    normalized = (name or "").strip().lower()
    if normalized == "anthropic":
        return "claude"
    return normalized or "demo"


def provider_catalog_names() -> list[str]:
    return list(PROVIDER_DEFINITIONS.keys())


def _required_api_key(provider_name: str, provider_config: dict[str, Any]) -> str:
    api_key = (provider_config or {}).get("api_key", "").strip()
    if not api_key:
        raise RuntimeError(f"La API key para {provider_name} no esta configurada.")
    return api_key


def _provider_base_url(provider_name: str, provider_config: dict[str, Any]) -> str:
    configured = (provider_config or {}).get("base_url", "").strip().rstrip("/")
    return configured or PROVIDER_DEFINITIONS[provider_name]["default_base_url"]


def _extract_openai_text(payload: dict[str, Any]) -> str:
    if payload.get("output_text"):
        return str(payload["output_text"])
    chunks: list[str] = []
    for item in payload.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"} and content.get("text"):
                chunks.append(content["text"])
    if chunks:
        return "\n".join(chunks)
    return json.dumps(payload, ensure_ascii=False)


def _extract_openai_chat_text(payload: dict[str, Any]) -> str:
    try:
        return payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return json.dumps(payload, ensure_ascii=False)


def _extract_gemini_text(payload: dict[str, Any]) -> str:
    parts: list[str] = []
    for candidate in payload.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            if part.get("text"):
                parts.append(part["text"])
    if parts:
        return "\n".join(parts)
    return json.dumps(payload, ensure_ascii=False)


def _demo_extract_rows(text: str) -> list[dict[str, str]]:
    table_rows = _extract_tabular_rows(text)
    if table_rows:
        return table_rows
    return _extract_line_rows(text)


def _extract_tabular_rows(text: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    header_map: dict[str, int] | None = None

    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.startswith("["):
            continue
        cells = [cell.strip() for cell in raw_line.split("\t")]
        if len(cells) < 2:
            continue

        possible_header = _header_map(cells)
        if possible_header and {"name_description", "quantity"} & possible_header.keys():
            header_map = possible_header
            continue

        if header_map:
            row = _row_from_cells(cells, header_map, len(rows) + 1)
            if row["name_description"] or row["technical_description"]:
                rows.append(row)

    return rows


def _header_map(cells: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(cells):
        slug = _slug(cell)
        if slug in {"item", "item no", "n", "no", "numero", "numero item"}:
            mapping["item"] = idx
        elif "cant" in slug or slug == "cantidad":
            mapping["quantity"] = idx
        elif "ficha" in slug or "especific" in slug or "tecnica" in slug:
            mapping["technical_description"] = idx
        elif "precio" in slug or "techo" in slug or "valor unit" in slug:
            mapping["reference_ceiling_unit_price"] = idx
        elif "descripcion" in slug or "nombre" in slug or "producto" in slug:
            mapping["name_description"] = idx
    return mapping


def _row_from_cells(
    cells: list[str], header_map: dict[str, int], index: int
) -> dict[str, str]:
    def pick(key: str) -> str:
        pos = header_map.get(key)
        return cells[pos].strip() if pos is not None and pos < len(cells) else ""

    name = pick("name_description")
    technical = pick("technical_description")
    analysis = _demo_sheet_analysis(f"{name} {technical}")
    ceiling = pick("reference_ceiling_unit_price")
    return {
        "item": pick("item") or str(index),
        "name_description": name or technical[:120],
        "technical_description": technical,
        "quantity": pick("quantity"),
        "sheet_analysis": analysis,
        "source_1_price": "",
        "source_2_price": "",
        "source_3_price": "",
        "optimistic_cost": "N/D",
        "moderate_cost": "N/D",
        "weighted_unit_cost": "N/D",
        "weighted_total_cost": "N/D",
        "reference_ceiling_unit_price": ceiling,
        "viability_margin": "",
        "source_summary_observations": "Demo local: items reconstruidos sin busqueda real de fuentes.",
    }


def _extract_line_rows(text: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    pattern = re.compile(r"^\s*(\d{1,4})[\).\-\s]+(.{8,})(?:\s{2,}|\t)(\d+(?:[.,]\d+)?)?\s*$")
    for line in text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        description = match.group(2).strip()
        rows.append(
            {
                "item": match.group(1),
                "name_description": description[:160],
                "technical_description": description,
                "quantity": match.group(3) or "",
                "sheet_analysis": _demo_sheet_analysis(description),
                "source_1_price": "",
                "source_2_price": "",
                "source_3_price": "",
                "optimistic_cost": "N/D",
                "moderate_cost": "N/D",
                "weighted_unit_cost": "N/D",
                "weighted_total_cost": "N/D",
                "reference_ceiling_unit_price": "",
                "viability_margin": "",
                "source_summary_observations": "Demo local: item detectado en texto libre sin busqueda real de fuentes.",
            }
        )
    return rows


def _demo_sheet_analysis(text: str) -> str:
    slug = _slug(text)
    if any(token in slug for token in ["marca", "modelo", "referencia", "catalogo"]):
        kind = "Mixta/cerrada"
    elif any(token in slug for token in ["norma", "iso", "astm", "ntc", "ansi"]):
        kind = "Cerrada por norma"
    elif len(slug) < 20:
        kind = "Insuficiente"
    else:
        kind = "Abierta"

    if any(token in slug for token in ["precision", "rango", "calibracion", "laboratorio"]):
        criterion = "precision/rango"
    elif any(token in slug for token in ["capacidad", "potencia", "carga"]):
        criterion = "capacidad"
    elif any(token in slug for token in ["acero", "inox", "material"]):
        criterion = "material"
    else:
        criterion = "descripcion tecnica"
    return f"{kind}; requisito determinante: {criterion}."


def _slug(value: str) -> str:
    normalized = (
        value.lower()
        .replace("í", "i")
        .replace("á", "a")
        .replace("é", "e")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
    )
    return re.sub(r"[^a-z0-9]+", " ", normalized).strip()
