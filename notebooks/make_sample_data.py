"""Generate deterministic synthetic Parquet tables for the two EDA notebooks."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs" / "notebook_sample"


def make_sample_data(output_dir: Path) -> None:
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise FileExistsError(f"Cần thư mục trống để tạo dữ liệu mẫu: {output_dir}")

    rng = np.random.default_rng(42)
    # Most monitored grids are several km apart, with one neighbouring pair.
    coordinates = [
        (560_000 + 10_000 * x, 2_300_000 + 10_000 * y) for y in range(4) for x in range(4)
    ] + [(561_000, 2_300_000)]
    grid = pd.DataFrame(coordinates, columns=["easting_m", "northing_m"])
    grid["grid_id"] = [f"grid_{east}_{north}" for east, north in coordinates]
    station = grid.iloc[[0, 1, 2, 4, 5, 6, 8, 9, 10, 16, 12]].copy().reset_index(drop=True)
    station["station_id"] = [f"synthetic_station_{index:02}" for index in range(len(station))]
    station["station_name"] = station["station_id"]
    station["sensor_tier"] = "synthetic"
    station["is_boundary"] = True

    dates = pd.DataFrame({"date": pd.date_range("2025-01-01", "2026-09-30", freq="10D")})
    dates["date_id"] = dates.date.dt.strftime("%Y%m%d").astype(int)
    dates["year"] = dates.date.dt.year
    dates["month"] = dates.date.dt.month
    dates["day_of_week"] = dates.date.dt.day_of_week
    dates["day_of_year"] = dates.date.dt.day_of_year
    dates["is_weekend"] = (dates.day_of_week >= 5).astype(int)
    seasons = {
        **dict.fromkeys((11, 12, 1, 2), "winter"), **dict.fromkeys((3, 4), "spring"),
        **dict.fromkeys((5, 6, 7, 8), "summer"), **dict.fromkeys((9, 10), "autumn"),
    }
    dates["season"] = dates.month.map(seasons)

    features = grid.merge(dates, how="cross")
    size = len(features)
    winter = np.cos((features.day_of_year - 15) / 365 * 2 * np.pi)
    features["temp_2m_c"] = 24 - 8 * winter + rng.normal(0, 2, size)
    features["dewpoint_2m_c"] = features.temp_2m_c - rng.uniform(3, 8, size)
    features["rh_pct"] = rng.uniform(45, 95, size)
    features["precip_mm"] = rng.choice((0.3, 2.5, 8.0, 18.0), size=size)
    features["wind_u_10m_ms"] = rng.normal(0, 2, size)
    features["wind_v_10m_ms"] = rng.normal(0, 2, size)
    features["wind_speed_10m_ms"] = np.hypot(features.wind_u_10m_ms, features.wind_v_10m_ms)
    features["wind_persistence"] = rng.uniform(0, 1, size)
    features["wind_dir_10m_deg"] = np.degrees(np.arctan2(features.wind_v_10m_ms, features.wind_u_10m_ms)) % 360
    features["surface_pressure_hpa"] = 1_010 + 7 * winter + rng.normal(0, 2, size)
    features["blh_min_m"] = rng.choice((65.0, 220.0, 410.0), size=size) + rng.uniform(0, 20, size)
    features["blh_mean_m"] = features.blh_min_m + rng.uniform(100, 400, size)
    for column in (
        "temp_2m_c", "dewpoint_2m_c", "rh_pct", "precip_mm", "wind_speed_10m_ms", "surface_pressure_hpa",
        "blh_min_m", "blh_mean_m",
    ):
        features[f"{column}_missing"] = features[column].isna().astype(int)

    satellite_scales = {
        "no2_trop_mol_m2": 0.00015, "co_mol_m2": 0.04, "o3_mol_m2": 0.15,
        "so2_mol_m2": 0.0004, "aod_047": 0.85, "viirs_radiance": 25,
    }
    for column, scale in satellite_scales.items():
        features[column] = scale * rng.uniform(0.2, 1.3, size)
        features.loc[rng.random(size) < (0.65 if column == "aod_047" else 0.15), column] = np.nan
    features["aod_047_missing"] = features.aod_047.isna().astype(int)

    training = features.merge(station.iloc[:-1][["grid_id", "station_id", "station_name"]], on="grid_id")
    size = len(training)
    training["pm25_mean"] = (
        50 - 0.06 * training.blh_min_m - 0.35 * training.precip_mm
        + 5 * np.cos((training.day_of_year - 15) / 365 * 2 * np.pi) + rng.normal(0, 5, size)
    ).clip(lower=1)
    training["openaq_temperature"] = training.temp_2m_c + rng.normal(0, 1, size)
    training["openaq_relativehumidity"] = training.rh_pct + rng.normal(0, 3, size)
    for column in ("pm10_aq", "no2_aq", "co_aq", "so2_aq", "o3_aq", "co2_aq"):
        training[column] = rng.uniform(0.1, 20, size)
        training.loc[rng.random(size) < 0.3, column] = np.nan
    training["pm25_valid_hours"] = rng.integers(12, 25, size)
    training["is_valid_day"] = training.pm25_valid_hours >= 18
    daily = training[["station_id", "date_id", "pm25_mean", "is_valid_day", "pm25_valid_hours"]]
    hourly_values = np.repeat(daily.pm25_mean.to_numpy(), daily.pm25_valid_hours.to_numpy())
    valid_hourly = pd.DataFrame({"parameter": "pm25", "qc_flag": 0, "value": hourly_values})
    rejected_hourly = pd.DataFrame({"parameter": "pm25", "qc_flag": 1, "value": [-1.0] * size})

    tables = {
        "core/dim_grid_1km.parquet": grid,
        "core/dim_station.parquet": station,
        "core/fct_station_daily.parquet": daily,
        "staging/stg_openaq_hourly.parquet": pd.concat([valid_hourly, rejected_hourly], ignore_index=True),
        "marts/mart_grid_daily_features.parquet": features,
        "marts/mart_station_daily_training.parquet": training,
    }
    for relative_path, frame in tables.items():
        path = output_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)
    (output_dir / "SYNTHETIC_DATA").write_text("Dữ liệu giả lập để chạy ví dụ EDA.\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    make_sample_data(args.output_dir)
    print(f"Dữ liệu mẫu: {args.output_dir.resolve()}")
