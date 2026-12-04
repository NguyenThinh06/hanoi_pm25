from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.common.handover_observations import OBSERVATIONS_PATH, STATIONS_PATH, load_handover_observations


def test_handover_observations_filter_daily_qc_and_detect_duplicate_rows(tmp_path: Path):
    stations = pd.DataFrame({
        "station_id": ["s1", "s2", "s3", "s4"], "station_name": ["A", "B", "C", "D"],
        "is_boundary": [True, True, True, False],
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
    for path, frame in ((STATIONS_PATH, stations), (OBSERVATIONS_PATH, pd.DataFrame(records))):
        output = tmp_path / path
        output.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(output, index=False)
    inside, valid = load_handover_observations(tmp_path)
    assert set(inside.station_id) == set(valid.station_id) == {"s1", "s2", "s3"}
    assert len(valid) == 6
    assert valid.pm25_valid_hours.ge(18).all()

    pd.DataFrame([*records, records[0]]).to_parquet(tmp_path / OBSERVATIONS_PATH, index=False)
    with pytest.raises(ValueError, match="bản ghi trùng"):
        load_handover_observations(tmp_path)
