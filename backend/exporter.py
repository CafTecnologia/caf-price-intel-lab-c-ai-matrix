import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .constants import FINAL_HEADERS, NORMALIZED_KEYS


def build_xlsx(rows: list[dict[str, str]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Matriz"

    sheet.append(FINAL_HEADERS)
    for row in rows:
        sheet.append([row.get(key, "") for key in NORMALIZED_KEYS])

    header_fill = PatternFill("solid", fgColor="163B3D")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for idx, header in enumerate(FINAL_HEADERS, start=1):
        values = [str(sheet.cell(row=row_idx, column=idx).value or "") for row_idx in range(1, sheet.max_row + 1)]
        width = min(max(len(header), *(len(value) for value in values)) + 2, 58)
        sheet.column_dimensions[sheet.cell(row=1, column=idx).column_letter].width = width

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
