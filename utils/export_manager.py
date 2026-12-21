"""Exports CSV/Excel pour les resultats d'analyse."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


def _normalize_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for row in records:
        item = {}
        for key, value in row.items():
            if isinstance(value, (list, tuple, set)):
                item[key] = " | ".join(str(v) for v in value)
            elif isinstance(value, dict):
                item[key] = str(value)
            else:
                item[key] = value
        normalized.append(item)
    return normalized


def export_to_csv(records: list[dict[str, Any]], output_dir: str | Path = "exports") -> Path:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    file_path = output_path / f"youtube_sponsors_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    pd.DataFrame(_normalize_records(records)).to_csv(file_path, index=False, encoding="utf-8-sig")
    return file_path


def export_to_excel(records: list[dict[str, Any]], output_dir: str | Path = "exports") -> Path:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    file_path = output_path / f"youtube_sponsors_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    pd.DataFrame(_normalize_records(records)).to_excel(file_path, index=False)
    return file_path


def export_to_json(records: list[dict[str, Any]], output_dir: str | Path = "exports") -> Path:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    file_path = output_path / f"youtube_sponsors_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    file_path.write_text(json.dumps(records, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return file_path


