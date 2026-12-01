"""Chart styles and report figures used by the EDA notebooks."""

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D

INK = "#172e39"
MUTED = "#48616b"
GRID = "#dce6e8"
TEAL = "#176579"
ORANGE = "#a34629"
PURPLE = "#695184"
NO_COVERAGE = "#edf2f2"


def apply_eda_style() -> None:
    sns.set_theme(
        style="whitegrid",
        palette=[TEAL, ORANGE, PURPLE, "#467c63", "#9b6838"],
        font="DejaVu Sans",
        rc={
            "figure.dpi": 120,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": GRID,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.labelcolor": MUTED,
            "axes.titlecolor": INK,
            "axes.titlelocation": "left",
            "axes.titleweight": "semibold",
            "axes.titlesize": 13,
            "axes.titlepad": 10,
            "axes.grid.axis": "y",
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "text.color": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "legend.frameon": False,
            "font.size": 10,
        },
    )


def month_label(month: pd.Period) -> str:
    return month.strftime("%m/%Y")


def number_vi(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".translate(str.maketrans(".,", ",."))


def plot_station_coverage(
    coverage: pd.DataFrame, counts: pd.DataFrame, ordered: pd.DataFrame, output_dir: Path,
) -> None:
    """Align the number of active stations with the station-by-month heatmap."""
    n_stations, n_months = coverage.shape
    months = coverage.columns
    middle = np.arange(n_months) + 0.5
    year_edges = [i for i, month in enumerate(months) if i > 0 and month.month == 1]
    boundaries = [0, *year_edges, n_months]
    month_counts = counts.gt(0).sum(axis=0)
    station_days = counts.sum(axis=1)
    fig = plt.figure(figsize=(15.6, max(8, 4.7 + n_stations * 0.20)))
    fig.subplots_adjust(left=0.276, right=0.953, top=0.847, bottom=0.13)
    layout = fig.add_gridspec(
        2, 2, height_ratios=(1.35, 5.7), width_ratios=(11, 1.15), hspace=0.22, wspace=0.045,
    )
    overview = fig.add_subplot(layout[0, 0])
    matrix = fig.add_subplot(layout[1, 0], sharex=overview)
    totals = fig.add_subplot(layout[1, 1], sharey=matrix)
    fig.text(0.043, 0.957, "Độ phủ quan trắc PM2.5 tại Hà Nội", fontsize=24, weight="semibold")
    fig.text(
        0.043, 0.917,
        f"{month_label(months[0])} – {month_label(months[-1])}  ·  "
        f"{number_vi(station_days.sum())} ngày-trạm hợp lệ  ·  {sum(station_days > 0)}/{n_stations} trạm có dữ liệu",
        fontsize=11, color=MUTED,
    )

    overview.bar(middle, month_counts, width=0.80, color=TEAL, linewidth=0)
    overview.set_title("Số trạm có dữ liệu trong tháng", loc="left", fontsize=11, pad=7)
    overview.set_ylim(0, max(3, month_counts.max()) * 1.16)
    overview.yaxis.set_major_locator(mticker.MaxNLocator(integer=True, nbins=3))
    overview.tick_params(axis="x", bottom=False, labelbottom=False)
    overview.tick_params(axis="y", length=0)
    overview.set_axisbelow(True)

    scale = LinearSegmentedColormap.from_list(
        "valid_days", [NO_COVERAGE, "#c4e0df", "#78b9b6", "#2e8d96", "#135265"],
    )
    mesh = matrix.pcolormesh(coverage.to_numpy(), cmap=scale, vmin=0, vmax=1, rasterized=True, zorder=2)
    matrix.set_xlim(0, n_months)
    matrix.set_ylim(n_stations, 0)
    station_names = ordered.station_name.fillna(ordered.station_id).astype(str)
    duplicates = station_names.duplicated(keep=False)
    labels = station_names.where(~duplicates, station_names + " · " + ordered.station_id)
    matrix.set_yticks(np.arange(n_stations) + 0.5, labels=labels, fontsize=8)
    year_centers = [(left + right) / 2 for left, right in zip(boundaries, boundaries[1:], strict=False)]
    matrix.set_xticks(year_centers, labels=[str(months[left].year) for left in boundaries[:-1]])
    matrix.tick_params(axis="both", length=0, pad=6)
    matrix.set_xlabel("Mỗi cột là một tháng", loc="left", labelpad=8)
    matrix.grid(False)
    for position in year_edges:
        overview.axvline(position, color=GRID, linewidth=0.8, zorder=0)
        matrix.axvline(position, color="white", linewidth=1.1, zorder=3)
    first_inactive = int(station_days.gt(0).sum())
    if 0 < first_inactive < n_stations:
        matrix.axhline(first_inactive, color="#acbdbf", linewidth=0.75, zorder=3)

    totals.set_title("Ngày hợp lệ", fontsize=10, loc="center", pad=8)
    totals.set_xlim(0, 1)
    totals.set_xticks([])
    totals.tick_params(axis="y", left=False, labelleft=False)
    totals.grid(False)
    totals.spines["bottom"].set_visible(False)
    for i, total in enumerate(station_days):
        totals.text(0.52, i + 0.5, number_vi(total), ha="center", va="center", fontsize=8, color=MUTED)
    bar_ax = fig.add_axes([0.276, 0.077, 0.265, 0.010])
    colorbar = fig.colorbar(mesh, cax=bar_ax, orientation="horizontal", ticks=np.linspace(0, 1, 5))
    colorbar.ax.xaxis.set_major_formatter(mticker.PercentFormatter(xmax=1, decimals=0))
    colorbar.ax.tick_params(labelsize=8, length=0, pad=3)
    colorbar.outline.set_visible(False)
    fig.text(0.56, 0.077, "Tỷ lệ ngày hợp lệ trong tháng", color=MUTED, fontsize=9)
    fig.text(
        0.043, 0.024, "Nguồn: số đo trạm trong gói bàn giao. Một ngày đạt chuẩn khi có ít nhất 18 giờ đo hợp lệ.",
        color=MUTED, fontsize=8,
    )
    fig.savefig(output_dir / "station_month_coverage.png", dpi=220)
    plt.show()


def plot_monthly_comparison(trend: pd.DataFrame, output_dir: Path) -> None:
    """Show monthly concentrations, signed differences and contributing station counts."""
    x = np.arange(len(trend))
    months = trend.index
    diff = trend.fixed_minus_all.to_numpy()
    peak = int(np.abs(diff).argmax())
    fig, (levels, changes) = plt.subplots(
        2, 1, figsize=(12.1, 7.3), sharex=True, gridspec_kw={"height_ratios": (2.3, 1), "hspace": 0.23},
    )
    fig.subplots_adjust(left=0.09, right=0.961, top=0.756, bottom=0.185)
    fig.text(0.049, 0.932, "PM2.5 trung bình tháng theo hai cách chọn trạm", fontsize=21, weight="semibold")
    fig.text(
        0.049, 0.882,
        f"{month_label(months[0])} – {month_label(months[-1])}  ·  Các trạm có trọng số bằng nhau trong từng tháng",
        fontsize=10, color=MUTED,
    )
    for prefix, color, line, marker in (
        ("all", TEAL, "-", "o"),
        ("fixed", ORANGE, "--", "s"),
    ):
        levels.plot(
            x, trend[f"{prefix}_station_mean"], color=color, linewidth=2.2, linestyle=line,
            marker=marker, markersize=5, markeredgecolor="white", markeredgewidth=0.65,
        )
    levels.legend(
        handles=[
            Line2D([], [], color=TEAL, marker="o", label="Tất cả trạm có số đo"),
            Line2D([], [], color=ORANGE, linestyle="--", marker="s", label="Nhóm trạm cố định"),
        ],
        loc="lower left", bbox_to_anchor=(-0.015, 1.035), ncol=2, borderaxespad=0,
    )
    levels.set_ylabel("PM2.5 (µg/m³)")
    levels.set_ylim(0, max(trend.all_station_mean.max(), trend.fixed_station_mean.max()) * 1.13)
    levels.axvspan(peak - 0.24, peak + 0.24, color=NO_COVERAGE, zorder=0)
    levels.tick_params(axis="x", bottom=False)

    color = np.where(diff > 0, ORANGE, TEAL)
    changes.bar(x, diff, color=color, width=0.54, linewidth=0)
    changes.axhline(0, color=MUTED, linewidth=1)
    limit = max(1.0, float(np.abs(diff).max())) * 1.65
    changes.set_ylim(-limit, limit)
    changes.set_ylabel("Chênh lệch\n(µg/m³)")
    changes.set_title("Nhóm cố định trừ tất cả trạm", loc="left", fontsize=10, pad=6)
    changes.yaxis.set_major_locator(mticker.MaxNLocator(nbins=4, symmetric=True))
    if diff[peak] != 0:
        sign = "+" if diff[peak] > 0 else "−"
        label = f"{sign}{number_vi(abs(diff[peak]), 2)}"
        changes.annotate(
            label, (peak, diff[peak]), xytext=(0, 5 if diff[peak] > 0 else -5), textcoords="offset points",
            ha="center", va="bottom" if diff[peak] > 0 else "top", color=color[peak], weight="semibold",
        )
    changes.set_xticks(x, labels=[month_label(month) for month in months])
    changes.set_xlim(-0.55, len(x) - 0.45)
    for ax in (levels, changes):
        ax.tick_params(axis="both", length=0)
        ax.set_axisbelow(True)
    counts = trend.all_station_count.to_numpy()
    fixed_count = int(trend.fixed_station_count.iloc[0])
    for position, n in enumerate(counts):
        changes.text(position, -0.29, str(n), transform=changes.get_xaxis_transform(),
                     ha="center", color=TEAL, fontsize=8)
    fig.text(
        0.049, 0.046,
        f"Số ghi dưới từng tháng là số trạm có số đo. Nhóm cố định gồm {fixed_count} trạm trong cả giai đoạn.",
        fontsize=8.5, color=MUTED,
    )
    fig.savefig(output_dir / "monthly_station_comparison.png", dpi=220)
    plt.show()
