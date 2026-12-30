"""Write collected rows to CSV and to an Excel sheet people can filter right away."""
from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

HEAD_FONT = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F4E78")


def write_csv(path: Path, rows: Sequence[Mapping], fields: Sequence[str]) -> None:
    """utf-8-sig so Excel on Windows opens Korean text without a manual import step."""
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def style_sheet(ws: Worksheet, widths: Iterable[int]) -> None:
    for cell in ws[1]:
        cell.font, cell.fill = HEAD_FONT, HEAD_FILL
        cell.alignment = Alignment(horizontal="center")
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def write_xlsx(path: Path, sheets: Sequence[tuple[str, Sequence[tuple[str, int]], Iterable[Sequence]]]) -> None:
    """sheets: (sheet title, [(column header, width)], rows). Header row is frozen and filterable."""
    wb = Workbook()
    for sheet in wb.worksheets:
        wb.remove(sheet)
    for title, columns, rows in sheets:
        ws = wb.create_sheet(title)
        ws.append([name for name, _ in columns])
        for row in rows:
            ws.append(list(row))
        style_sheet(ws, [width for _, width in columns])
    wb.save(path)
