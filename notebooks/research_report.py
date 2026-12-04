"""Rebuild the coverage figures and spatial experiment report from local research data."""

import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import pandas as pd

from notebooks.eda_charts import apply_eda_style
from notebooks.plot_spatial_errors import load_errors, plot_groups, plot_map
from notebooks.station_coverage import coverage_rows, summarize_coverage
from src.common.storage import write_json
from src.models.registry import compute_file_sha256
from src.models.spatial_sensitivity import evaluate_spatial_sensitivity

MODEL_NAMES = {
    "ridge": "Ridge",
    "baseline1": "Baseline 1",
    "baseline2": "Baseline 2",
}


def format_cell(value: object) -> str:
    return f"{value}".replace(".", ",") if isinstance(value, float) else str(value)


def render_report(coverage: dict, metrics: dict) -> str:
    lines = [
        "# PM2.5 Hà Nội · Độ phủ trạm và đánh giá theo vị trí",
        "",
        f"Mã lần chạy `{metrics['run_id']}`. Số mẫu và chỉ số được tính từ dữ liệu tại lần chạy này.",
        "",
        "## Độ phủ trạm",
        "",
        "| Phạm vi | Số trạm | Số ô | Số ô còn lại | Tỷ lệ số ô (%) |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in coverage_rows(coverage):
        lines.append("| " + " | ".join(format_cell(value) for value in row.values()) + " |")
    total_grids = f"{coverage['total_grids']:,}".replace(",", ".")
    lines.extend([
        "",
        f"Tỷ lệ lấy trên {total_grids} ô lưới. Ngày đạt chuẩn có từ {coverage['min_hours']} giờ đo hợp lệ.",
        "",
        "| Năm | Trạm có ngày đạt chuẩn | Số ô | Ngày-trạm đạt chuẩn |",
        "|---|---:|---:|---:|",
    ])
    for row in coverage["by_year"]:
        lines.append(f"| {row['year']} | {row['stations']} | {row['grids']} | {row['station_days']} |")
    lines.extend([
        "",
        "## Đánh giá theo vị trí",
        "",
        "Cùng các ô kiểm thử được dùng ở cả hai lượt (vùng đệm 0 km và vùng đệm loại ô huấn luyện lân cận).",
        "Nhóm bụi cao có số đo từ phân vị 90 của phần huấn luyện tương ứng trở lên "
        "(nên số mẫu nhóm bụi cao có thể khác nhẹ giữa hai lượt vùng đệm).",
        "Các sai số tính bằng µg/m³. Độ lệch âm nghĩa là mô hình thường ước tính thấp.",
        "",
        "| Vùng đệm (km) | Mô hình | MAE chung | MAE mỗi ô cùng trọng số | MAE nhóm bụi cao | Độ lệch nhóm bụi cao |",
        "|---:|---|---:|---:|---:|---:|",
    ])
    for result in metrics["results"]:
        for key, name in MODEL_NAMES.items():
            overall = result["overall"][key]
            high = result["high_pm25"][key]
            values = [overall["mae"], overall["macro_mae"], high["mae"], high["bias"]]
            cells = ["—" if value is None else f"{value:.2f}".replace(".", ",") for value in values]
            lines.append(f"| {result['buffer_km']:g} | {name} | " + " | ".join(cells) + " |")
    for result in metrics["results"]:
        buffer = result["buffer_km"]
        high = result["high_pm25"]
        folder = f"buffer_{buffer:g}km"
        lines.extend([
            "",
            f"### Vùng đệm {buffer:g} km",
            "",
            f"Nhóm bụi cao có {high['n_samples']} ngày-trạm tại {high['n_grids']} ô.",
            "",
            f"![Bản đồ sai lệch tại các ô kiểm thử]({folder}/ban_do_sai_lech.png)",
            "",
            f"![Biểu đồ sai số theo mùa và AOD]({folder}/sai_so_theo_mua_va_aod.png)",
        ])
    lines.extend([
        "",
        "[Thông tin dữ liệu và phiên bản thư viện](inputs.json) · [Cấu hình và chỉ số đầy đủ](metrics.json)"
        " · [Danh sách ô kiểm thử](validation_grids.json)",
        "",
    ])
    return "\n".join(lines)


def build_report(data_dir: Path, output_dir: Path, *, buffer_km: float) -> Path:
    train_path = data_dir / "marts/mart_station_daily_training.parquet"
    grid_path = data_dir / "core/dim_grid_1km.parquet"
    station_path = data_dir / "core/dim_station.parquet"
    grid = gpd.read_parquet(grid_path)[["grid_id", "geometry"]].to_crs(3405)
    stations = pd.read_parquet(station_path, columns=["station_id", "grid_id", "is_boundary"])
    training = pd.read_parquet(train_path, columns=[
        "station_id", "grid_id", "date", "pm25_mean", "pm25_valid_hours", "is_valid_day",
    ])
    coverage = summarize_coverage(grid, stations, training)
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".report-", dir=output_dir) as temp:
        stage = Path(temp) / "result"
        metrics = evaluate_spatial_sensitivity(
            train_path=train_path, buffer_km=buffer_km, output_dir=stage,
        )
        write_json(coverage, stage / "coverage.json")
        write_json({
            "files": {
                str(path): {"sha256": digest}
                for path, digest in (
                    (train_path, metrics["training_data_sha256"]),
                    (grid_path, compute_file_sha256(grid_path)),
                    (station_path, compute_file_sha256(station_path)),
                )
            },
            "python": platform.python_version(),
            "packages": {
                name: version(name)
                for name in ("pandas", "scikit-learn", "xgboost", "matplotlib", "geopandas", "pyarrow")
            },
        }, stage / "inputs.json")
        predictions = pd.read_parquet(stage / "predictions.parquet", columns=["grid_id", "fold_id"])
        split = predictions.drop_duplicates().sort_values(["fold_id", "grid_id"])
        write_json(split.to_dict("records"), stage / "validation_grids.json")

        apply_eda_style()
        for buffer in (0.0, buffer_km):
            charts = stage / f"buffer_{buffer:g}km"
            charts.mkdir()
            errors = load_errors(stage, train_path, buffer)
            plot_map(errors, grid, charts / "ban_do_sai_lech.png", buffer)
            plot_groups(errors, charts / "sai_so_theo_mua_va_aod.png", buffer)
        (stage / "report.md").write_text(render_report(coverage, metrics), encoding="utf-8")
        result = output_dir / metrics["run_id"]
        stage.rename(result)
    return result / "report.md"
