"""Evaluate a calendar-and-location Ridge baseline on real handover observations."""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn import __version__ as sklearn_version
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.common.handover_observations import OBSERVATIONS_PATH, STATIONS_PATH, load_handover_observations
from src.common.storage import write_json, write_parquet
from src.models.registry import compute_file_sha256
from src.models.train_baselines import CALENDAR_SPATIAL_COLS

GRID_PATH = Path("geometry/dim_grid_1km_epsg3405.parquet")


def evaluate_handover_ridge(bundle_dir: Path, output_dir: Path, n_splits: int = 5) -> dict:
    _, observations = load_handover_observations(bundle_dir)
    grids = pd.read_parquet(bundle_dir / GRID_PATH, columns=["grid_id", "easting_m", "northing_m"])
    work = observations.merge(grids, on="grid_id", how="left", validate="many_to_one", sort=False)
    if not np.isfinite(work[["easting_m", "northing_m"]]).all().all():
        raise ValueError("Có số đo hợp lệ không ghép được với tọa độ ô lưới EPSG:3405.")
    work = work.sort_values(["station_id", "date"], ignore_index=True)
    work["year"] = work.date.dt.year
    work["month"] = work.date.dt.month
    work["day_of_week"] = work.date.dt.day_of_week
    work["day_of_year"] = work.date.dt.day_of_year
    work["is_weekend"] = work.day_of_week.ge(5).astype(int)

    n_grids = work.grid_id.nunique()
    if not 2 <= n_splits <= n_grids:
        raise ValueError(f"Cần từ 2 đến {n_grids} fold với số ô lưới hiện có.")
    features = work[CALENDAR_SPATIAL_COLS]
    observed = work.pm25_observed
    predictions = work[["station_id", "grid_id", "date", "pm25_observed"]].assign(
        fold_id=-1, pm25_pred=np.nan,
    )
    folds = []
    for fold, (train, validation) in enumerate(GroupKFold(n_splits=n_splits).split(features, groups=work.grid_id)):
        train_grids = set(work.grid_id.iloc[train])
        test_grids = set(work.grid_id.iloc[validation])
        if train_grids & test_grids or predictions.loc[validation, "fold_id"].ne(-1).any():
            raise AssertionError("Chia fold có ô lưới trùng hoặc mẫu được kiểm thử nhiều lần.")
        model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
        model.fit(features.iloc[train], observed.iloc[train])
        predicted = np.clip(model.predict(features.iloc[validation]), 0.0, None)
        predictions.loc[validation, "fold_id"] = fold
        predictions.loc[validation, "pm25_pred"] = predicted
        folds.append({
            "fold_id": fold,
            "train_samples": len(train),
            "validation_samples": len(validation),
            "validation_grids": sorted(test_grids),
            "mae": float(mean_absolute_error(observed.iloc[validation], predicted)),
        })
    if predictions.fold_id.lt(0).any() or not np.isfinite(predictions.pm25_pred).all():
        raise AssertionError("Thiếu dự đoán ngoài fold.")

    predictions["absolute_error"] = (predictions.pm25_observed - predictions.pm25_pred).abs()
    per_grid = predictions.groupby("grid_id").agg(
        n_samples=("absolute_error", "size"), mae=("absolute_error", "mean"),
    ).reset_index()
    metrics = {
        "experiment": "ridge_calendar_coordinates_handover",
        "features": CALENDAR_SPATIAL_COLS,
        "ridge_alpha": 1.0,
        "sklearn_version": sklearn_version,
        "n_splits": n_splits,
        "sample_count": len(predictions),
        "station_count": int(predictions.station_id.nunique()),
        "grid_count": int(n_grids),
        "date_min": work.date.min().date().isoformat(),
        "date_max": work.date.max().date().isoformat(),
        "mae_ug_m3": float(predictions.absolute_error.mean()),
        "macro_mae_by_grid_ug_m3": float(per_grid.mae.mean()),
        "input_sha256": {
            path.as_posix(): compute_file_sha256(bundle_dir / path)
            for path in (STATIONS_PATH, OBSERVATIONS_PATH, GRID_PATH)
        },
        "folds": folds,
    }
    write_json(metrics, output_dir / "metrics.json")
    write_parquet(predictions, output_dir / "predictions.parquet")
    write_parquet(per_grid, output_dir / "metrics_by_grid.parquet")
    return metrics
