"""Định nghĩa đặc trưng và chuẩn bị dữ liệu cho hai baseline PM2.5."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

MODEL_VERSION_DEFAULT = "v2.0.0-retrospective"
DEFAULT_SEED = 42
TEMPORAL_SPLIT_CUTOFF = date(2026, 1, 1)

MODEL_B1_CODE = "Baseline_1_OpenAQ_Meteo"
MODEL_B1_NAME = "Baseline 1: OpenAQ + Khí tượng"
MODEL_B2_CODE = "Baseline_2_OpenAQ_Meteo_Sat"
MODEL_B2_NAME = "Baseline 2: OpenAQ + Khí tượng + Vệ tinh"

CALENDAR_SPATIAL_COLS = [
    "year",
    "month",
    "day_of_week",
    "day_of_year",
    "is_weekend",
    "easting_m",
    "northing_m",
]

METEO_COLS = [
    "temp_2m_c",
    "dewpoint_2m_c",
    "rh_pct",
    "precip_mm",
    "wind_speed_10m_ms",
    "wind_u_10m_ms",
    "wind_v_10m_ms",
    "wind_persistence",
    "wind_dir_10m_deg",
    "surface_pressure_hpa",
    "blh_mean_m",
    "blh_min_m",
    "temp_2m_c_missing",
    "dewpoint_2m_c_missing",
    "rh_pct_missing",
    "precip_mm_missing",
    "wind_speed_10m_ms_missing",
    "surface_pressure_hpa_missing",
    "blh_mean_m_missing",
    "blh_min_m_missing",
]

SATELLITE_COLS = [
    "no2_trop_mol_m2",
    "co_mol_m2",
    "o3_mol_m2",
    "so2_mol_m2",
    "aod_047",
    "aod_047_missing",
    "viirs_radiance",
]

BASELINE1_FEATURES = CALENDAR_SPATIAL_COLS + METEO_COLS
BASELINE2_FEATURES = BASELINE1_FEATURES + SATELLITE_COLS

# Danh sách các cột nhãn, thống kê phụ từ nhãn hoặc biến đo tại trạm không được phép lọt vào X
FORBIDDEN_LEAKAGE_COLS = {
    "pm25_mean",
    "pm25_valid_hours",
    "pm25_std",
    "pm25_min",
    "pm25_max",
    "is_valid_day",
    "pm10_aq",
    "no2_aq",
    "so2_aq",
    "co_aq",
    "co2_aq",
    "o3_aq",
    "openaq_temperature",
    "openaq_temperature_missing",
    "openaq_relativehumidity",
    "openaq_relativehumidity_missing",
}

XGBOOST_HYPERPARAMS: dict[str, Any] = {
    "n_estimators": 500,
    "learning_rate": 0.05,
    "max_depth": 6,
    "min_child_weight": 5,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "reg_alpha": 0.5,
    "reg_lambda": 2.0,
    "objective": "reg:squarederror",
    "tree_method": "hist",
    "n_jobs": 4,
}

MISSING_VALUE_POLICY = (
    "Giữ nguyên giá trị NaN của các biến liên tục để thuật toán XGBoost (tree_method='hist') "
    "tự học hướng rẽ nhánh mặc định, kết hợp các cột cờ nhị phân *_missing (1 = thiếu, 0 = có)."
)
POSTPROCESSING_POLICY = "Cắt các dự đoán âm về 0.0 µg/m³: y_pred = np.clip(raw_pred, 0.0, None)."
RETROSPECTIVE_AVAILABILITY_NOTE = (
    "Đánh giá phục vụ bài toán ước tính hồi cứu (retrospective estimation) sử dụng đặc trưng khí tượng/vệ tinh "
    "cùng ngày và VIIRS theo tháng. Dữ liệu nguồn không kèm metadata thời điểm phát hành từng bản ghi, "
    "nên không khẳng định tính sẵn có thời gian thực (real-time release availability) hay khả năng dự báo ngày mai."
)


def make_xgb_model(random_state: int = DEFAULT_SEED) -> XGBRegressor:
    """Khởi tạo mô hình XGBoost chuẩn cho bài toán ước tính PM2.5."""
    return XGBRegressor(**XGBOOST_HYPERPARAMS, random_state=int(random_state))


def validate_feature_contract(df: pd.DataFrame, feature_list: list[str]) -> pd.DataFrame:
    """
    Kiểm tra hợp đồng đặc trưng (feature contract) và chống rò rỉ nhãn (leakage audit):
      1. Không có cột nhãn `pm25_mean`, thống kê phụ của nhãn hoặc cột cảm biến trạm trong `feature_list`.
      2. Đầy đủ tên cột và giữ nguyên đúng thứ tự cột giữa lúc train và lúc inference.
      3. Ép kiểu `float64` đồng nhất và giữ nguyên `NaN` theo quy tắc xử lý giá trị thiếu.
    """
    if not feature_list:
        raise ValueError("Danh sách đặc trưng (feature_list) không được rỗng.")
    if len(set(feature_list)) != len(feature_list):
        raise ValueError("Danh sách đặc trưng có cột bị lặp tên.")

    leaked = [c for c in feature_list if c in FORBIDDEN_LEAKAGE_COLS or "pm25" in c.lower()]
    if leaked:
        raise ValueError(f"Phát hiện rò rỉ nhãn hoặc cột bị cấm trong feature_list: {leaked}")

    missing_cols = [c for c in feature_list if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Bảng dữ liệu thiếu các cột đặc trưng bắt buộc: {missing_cols}")

    X = df.loc[:, list(feature_list)].astype("float64")
    assert list(X.columns) == list(feature_list), "Thứ tự cột đặc trưng không khớp hợp đồng!"
    return X


def predict_with_contract(
    model: XGBRegressor,
    df: pd.DataFrame,
    feature_list: list[str],
) -> np.ndarray:
    """Tạo dự đoán với kiểm tra chặt tên/thứ tự đặc trưng và cắt giá trị âm về 0.0."""
    X = validate_feature_contract(df, feature_list)
    raw_pred = np.asarray(model.predict(X), dtype="float64")
    return np.clip(raw_pred, 0.0, None)


def prepare_training_dataset(
    df: pd.DataFrame,
    valid_days_only: bool = True,
) -> pd.DataFrame:
    """
    Chuẩn bị và kiểm tra tính toàn vẹn của bảng huấn luyện cấp trạm–ngày:
      - Lọc `is_valid_day == 1` (khi `valid_days_only=True`) và `pm25_mean IS NOT NULL`.
      - Chuẩn hóa cột `date_id` và `date_parsed`.
      - Kiểm tra khóa chính `(station_id, date_id)` không null và không trùng lặp.
      - Sắp xếp tất định theo `(station_id, date_id)` để mọi phép chia tái tạo chính xác 100%.
    """
    required_base = {"station_id", "grid_id", "date", "pm25_mean"}
    missing_base = required_base - set(df.columns)
    if missing_base:
        raise ValueError(f"Bảng huấn luyện thiếu các cột định danh/nhãn cơ bản: {sorted(missing_base)}")

    work = df.copy()
    if valid_days_only and "is_valid_day" in work.columns:
        work = work[work["is_valid_day"] == 1].copy()
    work = work[work["pm25_mean"].notna()].copy()

    if len(work) == 0:
        raise ValueError("Tập dữ liệu huấn luyện sau khi lọc is_valid_day=1 và pm25_mean NOT NULL bị rỗng.")

    work["date_parsed"] = pd.to_datetime(work["date"]).dt.date
    if "date_id" not in work.columns:
        work["date_id"] = pd.to_datetime(work["date"]).dt.strftime("%Y%m%d").astype("int32")
    else:
        work["date_id"] = work["date_id"].astype("int32")

    if work["station_id"].isna().any() or work["date_id"].isna().any() or work["grid_id"].isna().any():
        raise ValueError("Phát hiện giá trị NULL ở các cột khóa (station_id, date_id, grid_id).")

    dup_count = int(work.duplicated(subset=["station_id", "date_id"]).sum())
    if dup_count > 0:
        raise ValueError(f"Phát hiện {dup_count} dòng trùng khóa chính (station_id, date_id).")

    if "station_name" not in work.columns:
        work["station_name"] = work["station_id"].astype(str)
    if "aod_047_missing" not in work.columns:
        work["aod_047_missing"] = work["aod_047"].isna().astype("int8") if "aod_047" in work.columns else 1
    else:
        work["aod_047_missing"] = work["aod_047_missing"].astype("int8")

    # Kiểm tra hợp đồng đặc trưng cho cả 2 baseline ngay từ đầu
    validate_feature_contract(work, BASELINE1_FEATURES)
    validate_feature_contract(work, BASELINE2_FEATURES)

    work = work.sort_values(["station_id", "date_id"], kind="mergesort").reset_index(drop=True)
    return work
