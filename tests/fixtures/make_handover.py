"""Generate a small synthetic handover bundle for the Compose smoke test."""

import argparse
import json
from datetime import date
from pathlib import Path

import geopandas as gpd
import pyarrow as pa
import pyarrow.parquet as pq
from shapely.geometry import box

from scripts.verify_reconciliation import DEFAULT_POINTS


def build_bundle(root: Path) -> None:
    bundle_dirs = ("geometry", "stations", "metadata", "predictions")
    paths = [root / name for name in (*bundle_dirs, "HANDOVER_MANIFEST.json")]
    if any(path.exists() for path in paths):
        raise FileExistsError(f"Thư mục đích đã chứa dữ liệu bàn giao: {root}")
    for name in bundle_dirs:
        (root / name).mkdir(parents=True)

    grids = []
    for grid_id in sorted({point["grid_id"] for point in DEFAULT_POINTS}):
        _, east, north = grid_id.split("_")
        x, y = int(east), int(north)
        grids.append({
            "grid_id": grid_id,
            "easting_m": x + 500,
            "northing_m": y + 500,
            "centroid_in_hanoi": True,
            "geometry": box(x, y, x + 1_000, y + 1_000),
        })
    projected = gpd.GeoDataFrame(grids, crs=3405)
    geographic = projected.to_crs(4326)
    midpoints = projected.centroid.to_crs(4326)
    for frame, epsg in ((projected, 3405), (geographic, 4326)):
        frame["lon"], frame["lat"] = midpoints.x, midpoints.y
        frame.to_parquet(root / "geometry" / f"dim_grid_1km_epsg{epsg}.parquet", index=False)

    first_grid = geographic.iloc[0]
    station = {
        "station_id": "synthetic_station",
        "station_name": "Trạm kiểm thử",
        "grid_id": first_grid.grid_id,
        "lon": first_grid.lon,
        "lat": first_grid.lat,
        "provider": "synthetic",
        "sensor_tier": "test",
        "is_boundary": True,
    }
    pq.write_table(pa.Table.from_pylist([station]), root / "stations" / "dim_station.parquet")
    observation = {key: station[key] for key in ("station_id", "station_name", "grid_id")}
    observation.update(
        date=date(2024, 1, 15), pm25_observed=24.0, pm25_valid_hours=24, is_valid_day=True,
        pm25_std=2.0, pm25_min=21.0, pm25_max=27.0,
    )
    pq.write_table(
        pa.Table.from_pylist([observation]), root / "stations" / "fct_station_daily_observations.parquet"
    )

    total_predictions = 0
    for alias in sorted({point["model_alias"] for point in DEFAULT_POINTS}):
        points = [point for point in DEFAULT_POINTS if point["model_alias"] == alias]
        version = points[0]["version"]
        metadata = {
            "model_id": points[0]["model_id"], "model_version": version,
            "model_name": f"Kiểm thử {alias}", "n_features": 1,
        }
        model_path = root / "metadata" / alias / "metadata.json"
        model_path.parent.mkdir()
        model_path.write_text(json.dumps(metadata), encoding="utf-8")
        prediction_dir = root / "predictions" / alias / version
        prediction_dir.mkdir(parents=True)
        for month in (1, 2):
            predictions = [
                {
                    "grid_id": point["grid_id"],
                    "date": date.fromisoformat(point["date"]).replace(month=month),
                    "model_id": point["model_id"],
                    "model_version": version,
                    "pm25_pred": 23.125 + index,
                    "run_id": "synthetic-compose-smoke",
                }
                for index, point in enumerate(points)
            ]
            pq.write_table(pa.Table.from_pylist(predictions), prediction_dir / f"2024-{month:02}.parquet")
            total_predictions += len(predictions)

    files = [path for name in bundle_dirs for path in (root / name).rglob("*") if path.is_file()]
    manifest = {
        "scope_summary": {
            "num_grids": len(grids),
            "station_daily_observations_count": 1,
            "total_prediction_rows": total_predictions,
        },
        "files": [
            {"path": path.relative_to(root).as_posix(), "size_bytes": path.stat().st_size}
            for path in sorted(files)
        ],
    }
    (root / "HANDOVER_MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build_bundle(parser.parse_args().output)
