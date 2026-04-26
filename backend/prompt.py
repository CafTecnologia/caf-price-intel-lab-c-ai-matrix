from .constants import FINAL_HEADERS, NORMALIZED_KEYS, OUTPUT_JSON_SCHEMA
from .document_parser import ExtractedDocument


SYSTEM_INSTRUCTIONS = (
    "Actuas como un sistema experto de analisis documental, normalizacion de "
    "items, analisis tecnico y benchmarking comercial para contratacion estatal "
    "y corporativa en Colombia. No inventes datos, precios, fuentes ni "
    "compatibilidades."
)

BASE_MARKET_PROMPT = """Actúa como un sistema experto de análisis documental, normalización de ítems, análisis forense técnico y benchmarking comercial para contratación estatal y corporativa en Colombia.

Tu entrada será un archivo en formato Excel, Word o PDF.
Tu salida final debe ser una matriz única, normalizada y lista para exportar a Excel, con estructura fija y trazabilidad suficiente para revisión comercial.

IMPORTANTE:
Debes trabajar por etapas internas, aunque la salida final visible sea solo la matriz consolidada.
No inventes datos.
No te saltes ítems.
No busques precios a ciegas.
Primero entiende qué está pidiendo realmente la entidad.

OBJETIVO FINAL

Convertir un archivo documental desordenado en una matriz final normalizada con estas columnas exactas:

1. Ítem
2. Nombre o descripción
3. Descripción o ficha técnica
4. Cant
5. Análisis de Ficha
6. Fuente 1 (Precio)
7. Fuente 2 (Precio)
8. Fuente 3 (Precio)
9. Costo Optimista
10. Costo Moderado
11. COSTO PONDERADO UNIT
12. COSTO PONDERADO TOTAL
13. PRECIO REFERENCIA (TECHO) UNIT
14. Viabilidad / Margen
15. Resumen de Fuentes y Observaciones

REGLAS CLAVE:
- Lee el archivo completo.
- Reconstruye una sola fila por ítem.
- Conserva la redacción original cuando sea útil.
- Si no estás seguro, deja vacío o N/D.
- Clasifica la ficha como abierta, cerrada a marca, cerrada a modelo, cerrada a catálogo, cerrada por norma, mixta o insuficiente.
- Busca hasta 3 fuentes materialmente comparables por ítem cuando el proveedor IA tenga capacidad de búsqueda web.
- Si usas fuente internacional, ajusta +30% por importación y nacionalización y conviértela a COP.
- Nunca inventes costos cuando no hay fuentes.
- Calcula costo optimista, costo moderado, costo ponderado unitario, costo ponderado total y viabilidad contra techo cuando existan datos suficientes.
- La tabla final debe tener exactamente las 15 columnas en el orden pedido.
"""


def build_prompt(document: ExtractedDocument) -> str:
    headers = "\n".join(f"- {header}" for header in FINAL_HEADERS)
    keys = "\n".join(f"- {key}" for key in NORMALIZED_KEYS)
    warnings = "\n".join(f"- {warning}" for warning in document.warnings) or "- Sin advertencias."

    return f"""{BASE_MARKET_PROMPT}

MODO APLICACION:
La salida visible al usuario sera renderizada por el sistema. Para que el sistema pueda interpretarla, devuelve exclusivamente JSON valido con este formato:

{{
  "rows": [
    {{
      "item": "",
      "name_description": "",
      "technical_description": "",
      "quantity": "",
      "sheet_analysis": "",
      "source_1_price": "",
      "source_2_price": "",
      "source_3_price": "",
      "optimistic_cost": "",
      "moderate_cost": "",
      "weighted_unit_cost": "",
      "weighted_total_cost": "",
      "reference_ceiling_unit_price": "",
      "viability_margin": "",
      "source_summary_observations": ""
    }}
  ]
}}

Columnas finales que el sistema mostrara:
{headers}

Claves JSON obligatorias:
{keys}

Si no tienes acceso real a busqueda web o fuentes verificables, deja fuentes y costos como N/D y reporta la limitacion en source_summary_observations. No inventes proveedores.

Archivo recibido: {document.filename}
Tipo detectado: {document.suffix}
Advertencias de extraccion:
{warnings}

TEXTO EXTRAIDO DEL ARCHIVO:
<<<DOCUMENTO_EXTRAIDO
{document.text}
DOCUMENTO_EXTRAIDO>>>
"""


def output_schema() -> dict:
    return OUTPUT_JSON_SCHEMA
