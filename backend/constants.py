NORMALIZED_KEYS = [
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
]

COLUMN_LABELS = {
    "item": "Ítem",
    "name_description": "Nombre o descripción",
    "technical_description": "Descripción o ficha técnica",
    "quantity": "Cant",
    "sheet_analysis": "Análisis de Ficha",
    "source_1_price": "Fuente 1 (Precio)",
    "source_2_price": "Fuente 2 (Precio)",
    "source_3_price": "Fuente 3 (Precio)",
    "optimistic_cost": "Costo Optimista",
    "moderate_cost": "Costo Moderado",
    "weighted_unit_cost": "COSTO PONDERADO UNIT",
    "weighted_total_cost": "COSTO PONDERADO TOTAL",
    "reference_ceiling_unit_price": "PRECIO REFERENCIA (TECHO) UNIT",
    "viability_margin": "Viabilidad / Margen",
    "source_summary_observations": "Resumen de Fuentes y Observaciones",
}

FINAL_HEADERS = [COLUMN_LABELS[key] for key in NORMALIZED_KEYS]

MONEY_KEYS = {
    "optimistic_cost",
    "moderate_cost",
    "weighted_unit_cost",
    "weighted_total_cost",
    "reference_ceiling_unit_price",
}

OUTPUT_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "rows": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    key: {
                        "type": "string",
                        "description": COLUMN_LABELS[key],
                    }
                    for key in NORMALIZED_KEYS
                },
                "required": NORMALIZED_KEYS,
            },
        }
    },
    "required": ["rows"],
}
