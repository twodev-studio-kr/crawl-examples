"""Output files: what the client actually opens."""
import csv

from openpyxl import load_workbook

from crawlkit import RunLog, write_csv, write_xlsx


def test_csv_opens_in_excel_with_korean_headers(tmp_path):
    path = tmp_path / "out.csv"
    write_csv(path, [{"이름": "가", "가격": 1000, "extra": "dropped"}], ["이름", "가격"])
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")  # BOM so Excel reads UTF-8
    with path.open(encoding="utf-8-sig", newline="") as fh:
        assert list(csv.reader(fh)) == [["이름", "가격"], ["가", "1000"]]


def test_xlsx_has_one_sheet_per_entry_with_frozen_filterable_header(tmp_path):
    path = tmp_path / "out.xlsx"
    write_xlsx(path, [
        ("목록", [("이름", 20), ("가격", 10)], [["가", 1000], ["나", 2000]]),
        ("요약", [("항목", 12), ("값", 8)], [["건수", 2]]),
    ])
    wb = load_workbook(path)
    assert wb.sheetnames == ["목록", "요약"]
    ws = wb["목록"]
    assert [c.value for c in ws[1]] == ["이름", "가격"]
    assert ws.cell(3, 2).value == 2000
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == "A1:B3"
    assert ws.column_dimensions["A"].width == 20


def test_run_log_keeps_lines_and_saves(tmp_path, capsys):
    log = RunLog()
    log("첫 줄")
    log("둘째 줄")
    assert len(log.lines) == 2 and log.lines[0].endswith("첫 줄")
    log.save(tmp_path / "run.log")
    assert (tmp_path / "run.log").read_text(encoding="utf-8").count("\n") == 2
    assert "둘째 줄" in capsys.readouterr().out
