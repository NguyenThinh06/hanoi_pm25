from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.common.handover_observations import OBSERVATIONS_PATH, STATIONS_PATH, load_handover_observations
from src.models.handover_ridge import GRID_PATH, evaluate_handover_ridge


def test_handover_ridge_filters_qc_and_keeps_entire_grid_in_one_fold(tmp_path: Path):
    stations = pd.DataFrame({
        "station_id": ["s1", "s2", "s3", "s4"], "station_name": ["A", "B", "C", "D"],
        "is_boundary": [True, True, True, False],
    })
    grids = pd.DataFrame({
        "grid_id": ["a", "b", "c"], "easting_m": [560_000, 571_000, 582_000],
        "northing_m": [2_300_000, 2_312_000, 2_325_000],
    })
    records = [
        {
            "station_id": f"s{index}", "grid_id": grid, "date": date(2024, 1, day),
            "pm25_observed": float(index * 10 + day), "pm25_valid_hours": 24, "is_valid_day": True,
        }
        for index, grid in enumerate(("a", "b", "c", "c"), 1)
        for day in range(1, index + 1)
    ]
    records.append({**records[0], "date": date(2024, 1, 10), "pm25_valid_hours": 17})
    for path, frame in ((STATIONS_PATH, stations), (GRID_PATH, grids), (OBSERVATIONS_PATH, pd.DataFrame(records))):
        output = tmp_path / path
        output.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(output, index=False)
    output_dir = tmp_path / "result"
    metrics = evaluate_handover_ridge(tmp_path, output_dir, n_splits=3)
    assert (metrics["sample_count"], metrics["station_count"], metrics["grid_count"]) == (6, 3, 3)
    assert sorted(grid for fold in metrics["folds"] for grid in fold["validation_grids"]) == ["a", "b", "c"]
    predictions = pd.read_parquet(output_dir / "predictions.parquet")
    assert predictions.groupby("grid_id").fold_id.nunique().eq(1).all()
    assert predictions.pm25_pred.notna().all()
    per_grid = predictions.groupby("grid_id").absolute_error.mean()
    assert metrics["mae_ug_m3"] == pytest.approx(predictions.absolute_error.mean())
    assert metrics["macro_mae_by_grid_ug_m3"] == pytest.approx(per_grid.mean())

    pd.DataFrame([*records, records[0]]).to_parquet(tmp_path / OBSERVATIONS_PATH, index=False)
    with pytest.raises(ValueError, match="bản ghi trùng"):
        load_handover_observations(tmp_path)
