import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from .constants import COLUMN_LABELS, MONEY_KEYS, NORMALIZED_KEYS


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


ALIASES = {
    "item": {"item", "ítem", "numero_item", "numero item", "nro", "no", "#"},
    "name_description": {
        "nombre",
        "descripcion",
        "descripción",
        "nombre_o_descripcion",
        "nombre o descripción",
        "nombre o descripcion",
        "producto",
    },
    "technical_description": {
        "ficha",
        "ficha_tecnica",
        "descripcion ficha tecnica",
        "descripción o ficha técnica",
        "descripcion o ficha tecnica",
        "especificaciones",
    },
    "quantity": {"cant", "cantidad", "quantity"},
    "sheet_analysis": {"analisis de ficha", "análisis de ficha", "analisis_ficha"},
    "source_1_price": {"fuente 1", "fuente 1 precio", "fuente 1 (precio)"},
    "source_2_price": {"fuente 2", "fuente 2 precio", "fuente 2 (precio)"},
    "source_3_price": {"fuente 3", "fuente 3 precio", "fuente 3 (precio)"},
    "optimistic_cost": {"costo optimista", "costo_optimista"},
    "moderate_cost": {"costo moderado", "costo_moderado"},
    "weighted_unit_cost": {"costo ponderado unit", "costo_ponderado_unit"},
    "weighted_total_cost": {"costo ponderado total", "costo_ponderado_total"},
    "reference_ceiling_unit_price": {
        "precio referencia techo unit",
        "precio referencia (techo) unit",
        "precio_techo_unit",
        "precio_referencia_techo_unit",
    },
    "viability_margin": {"viabilidad margen", "viabilidad / margen", "viabilidad_margen"},
    "source_summary_observations": {
        "resumen fuentes observaciones",
        "resumen de fuentes y observaciones",
        "observaciones",
    },
}

LABEL_TO_KEY = {_slug(label): key for key, label in COLUMN_LABELS.items()}
for canonical, names in ALIASES.items():
    for name in names:
        LABEL_TO_KEY[_slug(name)] = canonical


def parse_ai_json(text: str) -> list[dict[str, Any]]:
    cleaned = _strip_code_fences(text).strip()
    payload = _load_json_lenient(cleaned)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        rows = payload.get("rows") or payload.get("items") or payload.get("data")
        if isinstance(rows, list):
            return rows
    raise ValueError("La respuesta IA no contiene una lista JSON de filas normalizadas.")


def normalize_rows(raw_rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for idx, raw_row in enumerate(raw_rows, start=1):
        row = {key: "" for key in NORMALIZED_KEYS}
        for raw_key, raw_value in (raw_row or {}).items():
            key = _canonical_key(raw_key)
            if key in row:
                row[key] = _clean_value(raw_value)

        if not row["item"]:
            row["item"] = str(idx)

        _compute_commercial_fields(row)
        for money_key in MONEY_KEYS:
            row[money_key] = _format_money_cell(row[money_key])
        rows.append(row)
    return rows


def rows_to_labeled(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [{COLUMN_LABELS[key]: row.get(key, "") for key in NORMALIZED_KEYS} for row in rows]


def _canonical_key(key: Any) -> str:
    raw = str(key or "").strip()
    if raw in NORMALIZED_KEYS:
        return raw
    return LABEL_TO_KEY.get(_slug(raw), raw)


def _clean_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    text = str(value)
    text = re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()
    return "" if text.lower() in {"none", "null", "nan"} else text


def _compute_commercial_fields(row: dict[str, str]) -> None:
    optimistic = parse_money(row["optimistic_cost"])
    moderate = parse_money(row["moderate_cost"])
    weighted_unit = parse_money(row["weighted_unit_cost"])
    weighted_total = parse_money(row["weighted_total_cost"])
    ceiling = parse_money(row["reference_ceiling_unit_price"])
    quantity = parse_quantity(row["quantity"])

    if weighted_unit is None and optimistic is not None and moderate is not None:
        weighted_unit = (optimistic + moderate) / Decimal("2")
        row["weighted_unit_cost"] = str(weighted_unit)

    if weighted_total is None and weighted_unit is not None and quantity is not None:
        weighted_total = weighted_unit * quantity
        row["weighted_total_cost"] = str(weighted_total)

    if not row["viability_margin"]:
        if weighted_unit is not None and ceiling is not None and weighted_unit > 0:
            margin = ((ceiling - weighted_unit) / weighted_unit) * Decimal("100")
            rounded = margin.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            if margin >= 0:
                row["viability_margin"] = f"Holgura +{rounded}%"
            else:
                row["viability_margin"] = f"Déficit {rounded}%"
        elif ceiling is None:
            row["viability_margin"] = "Sin techo visible"
        elif weighted_unit is None:
            row["viability_margin"] = "Sin benchmark real"


def _format_money_cell(value: str) -> str:
    amount = parse_money(value)
    if amount is None:
        return value
    rounded = int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return "$ " + f"{rounded:,}".replace(",", ".")


def parse_money(value: Any) -> Decimal | None:
    text = _clean_value(value)
    if not text or text.upper() in {"N/D", "ND", "N/A"}:
        return None
    if not re.search(r"\d", text):
        return None

    text = re.sub(r"(?i)(cop|col\$|usd|eur|\$)", "", text)
    text = re.sub(r"[^\d,.\-]", "", text)
    if not text or text in {"-", ".", ","}:
        return None

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        parts = text.split(",")
        if len(parts[-1]) in {1, 2}:
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "." in text:
        parts = text.split(".")
        if len(parts) > 2 or len(parts[-1]) == 3:
            text = text.replace(".", "")

    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_quantity(value: Any) -> Decimal | None:
    text = _clean_value(value)
    if not text:
        return None
    match = re.search(r"-?\d+(?:[.,]\d+)?", text)
    if not match:
        return None
    try:
        return Decimal(match.group(0).replace(",", "."))
    except InvalidOperation:
        return None


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text


def _load_json_lenient(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min(
            [idx for idx in [text.find("{"), text.find("[")] if idx >= 0],
            default=-1,
        )
        end = max(text.rfind("}"), text.rfind("]"))
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise

