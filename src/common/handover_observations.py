"""Read and apply the daily QC rule to observations in an extracted handover."""

from pathlib import Path

import numpy as np
import pandas as pd

from src.common.config import MIN_VALID_HOURS

STATIONS_PATH = Path("stations/dim_station.parquet")
OBSERVATIONS_PATH = Path("stations/fct_station_daily_observations.parquet")


def load_handover_observations(bundle_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    stations = pd.read_parquet(
        bundle_dir / STATIONS_PATH, columns=["station_id", "station_name", "is_boundary"],
    )
    observations = pd.read_parquet(
        bundle_dir / OBSERVATIONS_PATH,
        columns=["station_id", "grid_id", "date", "pm25_observed", "pm25_valid_hours", "is_valid_day"],
    )
    observations["date"] = pd.to_datetime(observations["date"]).dt.normalize()
    if observations[["station_id", "date"]].isna().any().any():
        raise ValueError("Số đo trong gói bàn giao thiếu mã trạm hoặc ngày.")
    if observations.duplicated(["station_id", "date"]).any():
        raise ValueError("Gói bàn giao có bản ghi trùng (trạm, ngày).")
    if stations.station_id.isna().any() or stations.station_id.duplicated().any():
        raise ValueError("Danh mục trạm có mã trạm thiếu hoặc trùng.")
    if not observations.station_id.isin(stations.station_id).all():
        raise ValueError("Có số đo tham chiếu đến trạm ngoài danh mục.")

    stations = stations.loc[stations.is_boundary.eq(True)].copy()
    valid = (
        observations.is_valid_day.eq(True)
        & observations.pm25_valid_hours.ge(MIN_VALID_HOURS)
        & np.isfinite(observations.pm25_observed)
        & observations.pm25_observed.ge(0)
    )
    observations = observations.loc[valid & observations.station_id.isin(stations.station_id)].copy()
    return stations, observations
