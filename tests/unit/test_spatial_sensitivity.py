import json
from pathlib import Path

import pandas as pd
import pytest

from notebooks.make_sample_data import make_sample_data
from notebooks.research_report import render_report
from notebooks.station_coverage import summarize_coverage
from src.models.spatial_sensitivity import PREDICTIONS, evaluate_spatial_sensitivity
from src.models.train_baselines import BASELINE1_FEATURES


def test_spatial_comparison_with_buffer_and_matching_validation(tmp_path: Path):
    sample = tmp_path / "sample"
    output = tmp_path / "evaluation"
    make_sample_data(sample)
    train_path = sample / "marts" / "mart_station_daily_training.parquet"
    metrics = evaluate_spatial_sensitivity(train_path=train_path, output_dir=output, buffer_km=5)
    assert metrics == json.loads((output / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["ridge_features"] == BASELINE1_FEATURES
    assert [result["buffer_km"] for result in metrics["results"]] == [0.0, 5.0]

    data = pd.read_parquet(output / "predictions.parquet")
    no_buffer, buffered = (data[data.buffer_km == size] for size in (0, 5))
    keys = ["station_id", "date", "grid_id", "fold_id"]
    pd.testing.assert_frame_equal(no_buffer[keys].reset_index(drop=True), buffered[keys].reset_index(drop=True))
    assert not buffered.duplicated(["station_id", "date"]).any()
    assert not data[list(PREDICTIONS)].isna().any().any()
    assert (buffered.nearest_train_grid_km >= 5).all()
    assert (no_buffer.nearest_train_grid_km < 5).any()
    assert any(fold["excluded_train_grids"] for fold in metrics["folds"] if fold["buffer_km"] == 5)
    for result in metrics["results"]:
        assert sum(group["n_samples"] for group in result["by_distance_km"].values()) == len(buffered)
        assert result["high_pm25"]["n_samples"] > 0
        for model in PREDICTIONS:
            assert result["overall"][model]["macro_mae"] is not None
            assert result["high_pm25"][model]["bias"] is not None

    grids = pd.read_parquet(sample / "core" / "dim_grid_1km.parquet", columns=["grid_id"])
    stations = pd.read_parquet(
        sample / "core" / "dim_station.parquet",
        columns=["station_id", "grid_id", "is_boundary"],
    )
    training = pd.read_parquet(
        train_path,
        columns=["station_id", "grid_id", "date", "pm25_mean", "pm25_valid_hours", "is_valid_day"],
    )
    report = render_report(summarize_coverage(grids, stations, training), metrics)
    assert "Có số đo PM2.5 trước lọc ngày" in report
    assert "PM2,5" not in report

    with pytest.raises(ValueError, match="hết dữ liệu huấn luyện"):
        evaluate_spatial_sensitivity(train_path=train_path, output_dir=output, buffer_km=100)
