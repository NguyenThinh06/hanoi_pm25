"""Count station locations, observed days, and days passing daily QC."""

import numpy as np
import pandas as pd

from src.common.config import MIN_VALID_HOURS

COVERAGE_LABELS = {
    "catalog": "Vị trí trạm trong danh mục",
    "observed": "Có số đo PM2.5 trước lọc ngày",
    "valid": "Có ngày đo đạt chuẩn",
}


def summarize_coverage(grids: pd.DataFrame, stations: pd.DataFrame, training: pd.DataFrame) -> dict:
    grid_ids = grids["grid_id"].dropna().unique()
    catalog = stations.loc[stations["is_boundary"].eq(True) & stations["grid_id"].isin(grid_ids)]
    observed = training.loc[
        training["station_id"].isin(catalog["station_id"])
        & training["grid_id"].isin(grid_ids)
        & np.isfinite(training["pm25_mean"])
        & training["pm25_mean"].ge(0)
    ]
    valid = observed.loc[observed["is_valid_day"].eq(True) & observed["pm25_valid_hours"].ge(MIN_VALID_HOURS)]
    groups = {}
    for kind, frame in (("catalog", catalog), ("observed", observed), ("valid", valid)):
        groups[kind] = {"stations": frame["station_id"].nunique(), "grids": frame["grid_id"].nunique()}
        if kind != "catalog":
            groups[kind]["station_days"] = len(frame)
    by_year = (
        valid.groupby(pd.to_datetime(valid["date"]).dt.year.rename("year"))
        .agg(stations=("station_id", "nunique"), grids=("grid_id", "nunique"), station_days=("date", "size"))
        .reset_index()
        .to_dict("records")
    )
    return {"total_grids": len(grid_ids), "min_hours": MIN_VALID_HOURS, "groups": groups, "by_year": by_year}


def coverage_rows(summary: dict) -> list[dict]:
    return [
        {
            "Phạm vi": COVERAGE_LABELS[kind],
            "Số trạm": group["stations"],
            "Số ô": group["grids"],
            "Số ô còn lại": summary["total_grids"] - group["grids"],
            "% số ô": round(100 * group["grids"] / summary["total_grids"], 2) if summary["total_grids"] else 0,
        }
        for kind, group in summary["groups"].items()
    ]
