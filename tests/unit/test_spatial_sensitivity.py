import json
from pathlib import Path

import pandas as pd
import pytest

from notebooks.make_sample_data import make_sample_data
from src.models.spatial_sensitivity import PREDICTIONS, evaluate_spatial_sensitivity


def test_spatial_comparison_with_buffer_and_matching_validation(tmp_path: Path):
    sample = tmp_path / "sample"
    output = tmp_path / "evaluation"
    make_sample_data(sample)
    train_path = sample / "marts" / "mart_station_daily_training.parquet"
    metrics = evaluate_spatial_sensitivity(train_path=train_path, output_dir=output, buffer_km=5)
    assert metrics == json.loads((output / "metrics.json").read_text(encoding="utf-8"))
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

    with pytest.raises(ValueError, match="hết dữ liệu huấn luyện"):
        evaluate_spatial_sensitivity(train_path=train_path, output_dir=output, buffer_km=100)
