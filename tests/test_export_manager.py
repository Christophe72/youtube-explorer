"""Tests des exports CSV et Excel."""

from pathlib import Path

from utils.export_manager import export_to_csv, export_to_excel


def test_export_files(tmp_path: Path):
    records = [
        {"video_id": "abc", "title": "Test", "sponsors": ["NordVPN"], "views": 100},
    ]

    csv_file = export_to_csv(records, output_dir=tmp_path)
    xlsx_file = export_to_excel(records, output_dir=tmp_path)

    assert csv_file.exists()
    assert xlsx_file.exists()
    assert csv_file.suffix == ".csv"
    assert xlsx_file.suffix == ".xlsx"

