from pathlib import Path

import pandas as pd
import pytest

from scripts import verify_reconciliation as reconcile


def test_uses_extracted_bundle_and_exact_parquet_key(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(reconcile, "ROOT", tmp_path)
    point = reconcile.DEFAULT_POINTS[0]
    partition = tmp_path / "predictions" / point["model_alias"] / point["version"] / "2024-01.parquet"
    partition.parent.mkdir(parents=True)
    (tmp_path / "HANDOVER_MANIFEST.json").touch()
    expected_row = {
        "grid_id": point["grid_id"], "date": point["date"], "model_id": point["model_id"], "pm25_pred": 23.125,
    }
    pd.DataFrame([expected_row, {**expected_row, "model_id": "other", "pm25_pred": 99.0}]).to_parquet(partition)

    assert reconcile.query_parquet_value(point) == 23.125
    assert reconcile.query_parquet_value(point, tmp_path / "wrong") is None
    pd.DataFrame([expected_row, expected_row]).to_parquet(partition)
    assert reconcile.query_parquet_value(point) is None


@pytest.mark.parametrize(
    ("parquet", "database", "api", "status", "passed"),
    [
        (0.0, 0.0, 0.0, "KHỚP 100%", True),
        (24.0, None, None, "THIẾU PostgreSQL, API", False),
        (24.0, 24.0, None, "THIẾU API", False),
        (None, 24.0, 24.0, "THIẾU Parquet", False),
        (24.0, 23.0, 24.0, "LỆCH PostgreSQL", False),
        (24.0, 24.0, 24.1, "LỆCH API", False),
    ],
)
def test_all_sources_must_match(monkeypatch, capsys, parquet, database, api, status, passed):
    monkeypatch.setattr(reconcile, "query_parquet_value", lambda point, bundle_dir: parquet)
    monkeypatch.setattr(reconcile, "query_db_value", lambda point, url: database)
    monkeypatch.setattr(reconcile, "query_api_value", lambda point, url: api)
    assert reconcile.run_reconciliation("http://localhost", "postgresql://user:password@localhost/db") is passed
    output = capsys.readouterr().out
    assert status in output
    assert "password" not in output
