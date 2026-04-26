import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

from .config import settings


@dataclass
class ExtractedDocument:
    filename: str
    suffix: str
    text: str
    metadata: dict[str, Any]
    warnings: list[str]


class UnsupportedDocumentError(ValueError):
    pass


def extract_document(filename: str, content: bytes) -> ExtractedDocument:
    suffix = Path(filename).suffix.lower()
    warnings: list[str] = []

    if suffix in {".xlsx", ".xlsm"}:
        text, metadata = _extract_xlsx(content)
    elif suffix == ".xls":
        text, metadata = _extract_xls(content)
    elif suffix in {".csv", ".tsv"}:
        text, metadata = _extract_delimited(content, delimiter="\t" if suffix == ".tsv" else ",")
    elif suffix == ".docx":
        text, metadata = _extract_docx(content)
    elif suffix == ".pdf":
        text, metadata = _extract_pdf(content)
    elif suffix in {".txt", ".md"}:
        text, metadata = _extract_text(content)
    else:
        raise UnsupportedDocumentError(
            "Formato no soportado. Usa Excel (.xlsx/.xls), Word (.docx), PDF, CSV o TXT."
        )

    if len(text) > settings.max_extracted_chars:
        text = text[: settings.max_extracted_chars]
        warnings.append(
            f"El texto extraido se recorto a {settings.max_extracted_chars} caracteres."
        )

    if not text.strip():
        warnings.append("No se detecto texto util en el archivo.")

    return ExtractedDocument(
        filename=filename,
        suffix=suffix,
        text=text,
        metadata=metadata,
        warnings=warnings,
    )


def _cell_to_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\n", " ").replace("\r", " ").strip()


def _extract_xlsx(content: bytes) -> tuple[str, dict[str, Any]]:
    workbook = load_workbook(io.BytesIO(content), data_only=True)
    blocks: list[str] = []
    for sheet in workbook.worksheets:
        blocks.append(f"[Hoja: {sheet.title}]")
        for row in sheet.iter_rows(values_only=True):
            cells = [_cell_to_text(value) for value in row]
            if any(cells):
                blocks.append("\t".join(cells))
    return "\n".join(blocks), {"sheets": workbook.sheetnames}


def _extract_xls(content: bytes) -> tuple[str, dict[str, Any]]:
    try:
        import xlrd
    except ImportError as exc:
        raise UnsupportedDocumentError(
            "Para leer .xls instala la dependencia xlrd."
        ) from exc

    workbook = xlrd.open_workbook(file_contents=content)
    blocks: list[str] = []
    for sheet in workbook.sheets():
        blocks.append(f"[Hoja: {sheet.name}]")
        for row_idx in range(sheet.nrows):
            cells = [_cell_to_text(sheet.cell_value(row_idx, col_idx)) for col_idx in range(sheet.ncols)]
            if any(cells):
                blocks.append("\t".join(cells))
    return "\n".join(blocks), {"sheets": workbook.sheet_names()}


def _extract_delimited(content: bytes, delimiter: str) -> tuple[str, dict[str, Any]]:
    decoded = content.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(decoded), delimiter=delimiter)
    lines = ["\t".join(_cell_to_text(cell) for cell in row) for row in reader]
    return "\n".join(line for line in lines if line.strip()), {"format": "delimited"}


def _extract_docx(content: bytes) -> tuple[str, dict[str, Any]]:
    document = Document(io.BytesIO(content))
    blocks: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            blocks.append(text)
    for table_idx, table in enumerate(document.tables, start=1):
        blocks.append(f"[Tabla Word {table_idx}]")
        for row in table.rows:
            cells = [_cell_to_text(cell.text) for cell in row.cells]
            if any(cells):
                blocks.append("\t".join(cells))
    return "\n".join(blocks), {"paragraphs": len(document.paragraphs), "tables": len(document.tables)}


def _extract_pdf(content: bytes) -> tuple[str, dict[str, Any]]:
    reader = PdfReader(io.BytesIO(content))
    blocks: list[str] = []
    for page_idx, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            blocks.append(f"[Pagina PDF {page_idx}]\n{text.strip()}")
    return "\n\n".join(blocks), {"pages": len(reader.pages)}


def _extract_text(content: bytes) -> tuple[str, dict[str, Any]]:
    return content.decode("utf-8-sig", errors="replace"), {"format": "text"}
