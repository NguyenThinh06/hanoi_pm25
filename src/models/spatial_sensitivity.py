"""Compare Ridge and XGBoost on the same held-out grids at two buffer sizes."""

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import pairwise_distances
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.common.config import MART_STATION_TRAINING, OUTPUTS
from src.common.storage import write_json, write_parquet
from src.models.registry import compute_file_sha256
from src.models.train_baselines import (
    BASELINE1_FEATURES,
    BASELINE2_FEATURES,
    DEFAULT_SEED,
    XGBOOST_HYPERPARAMS,
    compute_metrics,
    get_git_commit,
    make_xgb_model,
    prepare_training_dataset,
    validate_feature_contract,
)

PREDICTIONS = ("ridge", "baseline1", "baseline2")
DISTANCE_EDGES_KM = (0, 2, 5, 10, np.inf)
DISTANCE_LABELS = ("<2", "2–<5", "5–<10", "≥10")


def spatial_splits(work: pd.DataFrame, n_splits: int):
    """Yield folds and grid-to-grid distances in the projected CRS (EPSG:3405)."""
    positions = work[["grid_id", "easting_m", "northing_m"]].drop_duplicates()
    if positions["grid_id"].duplicated().any() or not np.isfinite(positions.iloc[:, 1:]).all().all():
        raise ValueError("Mỗi ô lưới cần đúng một cặp tọa độ EPSG:3405 hữu hạn.")
    coords = positions.set_index("grid_id")
    if not 2 <= n_splits <= len(coords):
        raise ValueError(f"Số fold phải từ 2 đến {len(coords)}.")
    distances = pd.DataFrame(pairwise_distances(coords), index=coords.index, columns=coords.index)
    grids = work["grid_id"]
    for train, validation in GroupKFold(n_splits=n_splits).split(work, groups=grids):
        train_grids = grids.iloc[train].unique()
        validation_grids = grids.iloc[validation].unique()
        yield train, validation, distances.loc[train_grids, validation_grids]


def evaluate_spatial_sensitivity(
    *,
    train_path: Path = MART_STATION_TRAINING,
    output_dir: Path = OUTPUTS / "evaluation" / "spatial_sensitivity",
    n_splits: int = 5,
    seed: int = DEFAULT_SEED,
    buffer_km: float = 5.0,
    valid_days_only: bool = True,
) -> dict:
    if not np.isfinite(buffer_km) or buffer_km <= 0:
        raise ValueError("Vùng đệm phải là số hữu hạn lớn hơn 0 km.")
    work = prepare_training_dataset(pd.read_parquet(train_path), valid_days_only=valid_days_only)
    grids = work["grid_id"]
    target = work["pm25_mean"]
    x1 = validate_feature_contract(work, BASELINE1_FEATURES)
    x2 = validate_feature_contract(work, BASELINE2_FEATURES)
    folds = []
    fold_predictions = []
    for fold, (train, val, distances) in enumerate(spatial_splits(work, n_splits)):
        for threshold in (0.0, buffer_km):
            # Drop an entire training grid if it is inside the buffer of any held-out grid.
            train_grid_distances = distances.min(axis=1)
            keep = train_grid_distances.index[train_grid_distances >= threshold * 1_000]
            if len(keep) == 0:
                raise ValueError(f"Fold {fold} hết dữ liệu huấn luyện với vùng đệm {threshold:g} km.")
            use_train = train[grids.iloc[train].isin(keep).to_numpy()]
            nearest_km = grids.iloc[val].map(distances.loc[keep].min(axis=0)) / 1_000
            result = work.iloc[val][["station_id", "grid_id", "date", "pm25_mean"]].copy()
            result["fold_id"], result["buffer_km"] = fold, threshold
            result["nearest_train_grid_km"] = nearest_km
            high_cutoff = float(target.iloc[use_train].quantile(0.90))
            result["high_pm25_cutoff"] = high_cutoff
            result["high_pm25"] = result["pm25_mean"] >= high_cutoff

            models = (
                ("ridge", make_pipeline(
                    SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), Ridge(alpha=1.0)
                ), x1),
                ("baseline1", make_xgb_model(seed), x1),
                ("baseline2", make_xgb_model(seed), x2),
            )
            for model_name, model, features in models:
                model.fit(features.iloc[use_train], target.iloc[use_train])
                result[model_name] = np.clip(model.predict(features.iloc[val]), 0.0, None)
            fold_predictions.append(result)
            folds.append({
                "fold_id": fold,
                "buffer_km": threshold,
                "train_rows": len(use_train),
                "train_grids": len(keep),
                "excluded_train_grids": len(distances.index) - len(keep),
                "validation_rows": len(val),
                "validation_grids": len(distances.columns),
            })

    predictions = pd.concat(fold_predictions, ignore_index=True)
    keys = ["buffer_km", "station_id", "date"]
    if predictions.duplicated(keys).any() or len(predictions) != 2 * len(work):
        raise AssertionError("Mỗi mẫu phải có đúng một dự đoán ngoài fold cho mỗi chế độ.")
    predictions["distance_band_km"] = pd.cut(
        predictions["nearest_train_grid_km"], DISTANCE_EDGES_KM, labels=DISTANCE_LABELS, right=False
    )
    metrics = {
        "run_id": f"eval_spatial_sensitivity_s{seed}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
        "git_commit": get_git_commit(),
        "training_data": str(train_path),
        "training_data_sha256": compute_file_sha256(train_path),
        "valid_days_only": valid_days_only,
        "seed": seed,
        "n_splits": n_splits,
        "ridge_alpha": 1.0,
        "ridge_features": BASELINE1_FEATURES,
        "xgboost_params": XGBOOST_HYPERPARAMS,
        "folds": folds,
        "results": [],
    }
    for threshold, data in predictions.groupby("buffer_km", sort=True):
        by_distance = data.groupby("distance_band_km", observed=False)
        metrics["results"].append({
            "buffer_km": float(threshold),
            "overall": score(data),
            "high_pm25": score(data[data["high_pm25"]]),
            "by_distance_km": {str(label): score(group) for label, group in by_distance},
        })
    write_parquet(predictions, output_dir / "predictions.parquet")
    write_json(metrics, output_dir / "metrics.json")
    return metrics


def score(frame: pd.DataFrame, model_names=PREDICTIONS) -> dict:
    y = frame["pm25_mean"]
    scores = {}
    for model in model_names:
        error = frame[model] - y
        scores[model] = {
            name: None if pd.isna(value) else value
            for name, value in compute_metrics(y, frame[model]).items()
        }
        scores[model]["bias"] = float(error.mean()) if len(frame) else None
        scores[model]["macro_mae"] = float(error.abs().groupby(frame["grid_id"]).mean().mean()) if len(frame) else None
    return {
        "n_samples": len(frame),
        "n_grids": int(frame["grid_id"].nunique()),
        **scores,
    }
