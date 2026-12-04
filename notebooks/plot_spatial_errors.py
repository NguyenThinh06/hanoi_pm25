"""Create figures from predictions on held-out grids and the matching training mart."""

import argparse
import hashlib
import json
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import TwoSlopeNorm
from matplotlib.ticker import FuncFormatter

from notebooks.eda_charts import INK, MUTED, ORANGE, TEAL, apply_eda_style
from src.common.config import DIM_GRID, MART_STATION_TRAINING, OUTPUTS

MODELS = ("baseline1", "baseline2")
LABELS = ("Baseline 1", "Baseline 2")


def load_errors(directory: Path, train_path: Path, buffer_km: float) -> pd.DataFrame:
    metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
    if hashlib.sha256(train_path.read_bytes()).hexdigest() != metrics["training_data_sha256"]:
        raise ValueError("Bảng huấn luyện không khớp mã SHA-256 của lần đánh giá.")
    data = pd.read_parquet(directory / "predictions.parquet", filters=[("buffer_km", "=", buffer_km)])
    keys = ["station_id", "grid_id", "date"]
    if data.empty or data.duplicated(keys).any():
        raise ValueError("Cần dự đoán ngoài fold duy nhất cho từng trạm–ngày ở vùng đệm đã chọn.")
    train = pd.read_parquet(train_path, columns=[*keys, "season", "aod_047_missing"])
    data = data.merge(train, on=keys, how="left", validate="one_to_one", indicator=True)
    if not data["_merge"].eq("both").all():
        raise ValueError("Có dự đoán không ghép được với bảng huấn luyện.")
    data[list(MODELS)] = data[list(MODELS)].sub(data["pm25_mean"], axis=0)
    if not np.isfinite(data[list(MODELS)].to_numpy()).all():
        raise ValueError("Sai lệch phải là số hữu hạn.")
    data["AOD"] = data["aod_047_missing"].map({0: "Có AOD", 1: "Thiếu AOD"}).fillna("Chưa rõ AOD")
    data["season"] = data["season"].map(
        {"spring": "Xuân", "summer": "Hè", "autumn": "Thu", "winter": "Đông"},
    ).fillna("Chưa rõ mùa")
    return data


def plot_map(data: pd.DataFrame, grids: gpd.GeoDataFrame, output: Path, buffer_km: float) -> None:
    means = data.groupby("grid_id")[list(MODELS)].mean()
    means["samples"] = data.groupby("grid_id").size()
    cells = grids[["grid_id", "geometry"]].merge(means.reset_index(), on="grid_id", validate="one_to_one")
    if len(cells) != len(means):
        raise ValueError("Có ô kiểm thử thiếu hình học.")
    points = cells.geometry.centroid
    bound = max(1, np.ceil(cells[list(MODELS)].abs().to_numpy().max()))
    norm = TwoSlopeNorm(vmin=-bound, vcenter=0, vmax=bound)
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 6.8), layout="constrained")
    fig.suptitle("Mô hình ước tính PM₂.₅ lệch ở đâu?", fontsize=19, fontweight="bold", color=INK)
    for ax, model, label in zip(axes, MODELS, LABELS):
        grids.plot(ax=ax, facecolor="#eef3f3", edgecolor="none", rasterized=True)
        grids.dissolve().boundary.plot(ax=ax, color="#9eafb2", linewidth=.72)
        dots = ax.scatter(
            points.x, points.y, c=cells[model], s=12 + 3.1 * np.sqrt(cells["samples"]),
            cmap="RdBu_r", norm=norm, edgecolors="#344950", linewidths=.48,
        )
        ax.set_title(label)
        ax.set_axis_off()
    fig.colorbar(dots, ax=axes, orientation="horizontal", location="bottom", shrink=.58, pad=.03, aspect=34,
                 label="Sai lệch trung bình (µg/m³)  ·  xanh là ước tính thấp  ·  đỏ là ước tính cao")
    sizes = [n for n in (30, 150, 600) if n <= cells["samples"].max()]
    if sizes:
        handles = [axes[0].scatter([], [], s=12 + 3.1 * np.sqrt(n), facecolors="none", edgecolors=MUTED,
                                   label=f"{n} ngày-trạm") for n in sizes]
        axes[0].legend(handles=handles, loc="lower left", fontsize=8, frameon=False, handletextpad=.35)
    fig.supxlabel(f"{len(cells)} ô kiểm thử  ·  Vùng đệm {buffer_km:g} km  ·  Điểm lớn hơn có nhiều bản ghi hơn",
                  fontsize=10, color=MUTED)
    fig.savefig(output, dpi=220)
    plt.close(fig)


def plot_groups(data: pd.DataFrame, output: Path, buffer_km: float) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.2), layout="constrained", sharey=True)
    fig.suptitle("Sai số PM₂.₅ theo mùa và tình trạng có AOD", fontsize=18, fontweight="bold", color=INK)
    for ax, field, order in zip(axes, ("season", "AOD"), (
        ("Xuân", "Hè", "Thu", "Đông", "Chưa rõ mùa"), ("Có AOD", "Thiếu AOD", "Chưa rõ AOD"),
    )):
        summary = data.assign(**data[list(MODELS)].abs()).groupby(field).agg(
            baseline1=("baseline1", "mean"), baseline2=("baseline2", "mean"),
            days=("date", "nunique"), samples=("date", "size"), grids=("grid_id", "nunique"),
        )
        summary = summary.reindex([value for value in order if value in summary.index])
        x = np.arange(len(summary))
        for index, (model, color) in enumerate(zip(MODELS, (TEAL, ORANGE))):
            bars = ax.bar(x + (index - .5) * .33, summary[model], width=.31, color=color, label=LABELS[index])
            ax.bar_label(bars, labels=[f"{value:.1f}".replace(".", ",") for value in summary[model]], padding=3)
        ax.set_xticks(x, [f"{name}\n{row.days:.0f} ngày · {row.grids:.0f} ô"
                        for name, row in summary.iterrows()], fontsize=9)
        ax.tick_params(axis="x", length=0)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}".replace(".", ",")))
        ax.margins(y=.18)
        ax.set_title("Theo mùa" if field == "season" else "Theo tình trạng có AOD")
    axes[0].set_ylabel("Sai số tuyệt đối trung bình (µg/m³)")
    axes[1].legend(loc="upper left", ncols=2)
    fig.supxlabel(f"Vùng đệm {buffer_km:g} km  ·  MAE tính trên các bản ghi trạm–ngày của từng nhóm",
                  fontsize=10, color=MUTED)
    fig.savefig(output, dpi=220)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation-dir", type=Path, default=OUTPUTS / "evaluation" / "spatial_sensitivity")
    parser.add_argument("--train-path", type=Path, default=MART_STATION_TRAINING)
    parser.add_argument("--grid-path", type=Path, default=DIM_GRID)
    parser.add_argument("--buffer-km", type=float, default=0)
    parser.add_argument("--output-dir", type=Path, default=OUTPUTS / "spatial_errors")
    args = parser.parse_args()

    data = load_errors(args.evaluation_dir, args.train_path, args.buffer_km)
    grids = gpd.read_parquet(args.grid_path)[["grid_id", "geometry"]].to_crs(3405)
    apply_eda_style()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    plot_map(data, grids, args.output_dir / "ban_do_sai_lech.png", args.buffer_km)
    plot_groups(data, args.output_dir / "sai_so_theo_mua_va_aod.png", args.buffer_km)


if __name__ == "__main__":
    main()
