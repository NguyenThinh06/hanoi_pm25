"""Chỉ số sai số và phân rã để đối chiếu hai baseline trên cùng tập dữ liệu."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from src.models.contracts import MODEL_B1_CODE, MODEL_B2_CODE


def summarize_dataset(sub: pd.DataFrame) -> dict[str, Any]:
    """Tóm tắt số dòng, số trạm, số ô lưới, số ngày riêng biệt và khoảng ngày của một tập dữ liệu."""
    if len(sub) == 0:
        return {
            "n_samples": 0,
            "n_stations": 0,
            "n_grids": 0,
            "n_days": 0,
            "date_min": None,
            "date_max": None,
        }
    dates = pd.to_datetime(sub["date"]).dt.date
    return {
        "n_samples": int(len(sub)),
        "n_stations": int(sub["station_id"].nunique()),
        "n_grids": int(sub["grid_id"].nunique()),
        "n_days": int(dates.nunique()),
        "date_min": str(dates.min()),
        "date_max": str(dates.max()),
    }


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    """
    Tính MAE (µg/m³), RMSE (µg/m³), R² theo sklearn và MAPE (%) chỉ trên các dòng có `pm25_mean > 0`.
    Xử lý rõ nhóm rỗng, nhóm không đủ mẫu/phương sai cho R² và nhóm không có mẫu dương cho MAPE.
    """
    y_t = np.asarray(y_true, dtype="float64")
    y_p = np.asarray(y_pred, dtype="float64")
    mask = ~np.isnan(y_t) & ~np.isnan(y_p)
    yt = y_t[mask]
    yp = y_p[mask]

    if len(yt) == 0:
        return {
            "n_samples": 0,
            "n_mape_samples": 0,
            "rmse": np.nan,
            "mae": np.nan,
            "r2": np.nan,
            "mape_pct": np.nan,
            "null_reason": "empty_group",
        }

    rmse = float(np.sqrt(mean_squared_error(yt, yp)))
    mae = float(mean_absolute_error(yt, yp))

    reasons: list[str] = []
    if len(yt) < 2:
        r2 = np.nan
        reasons.append("insufficient_samples_for_r2 (n < 2)")
    elif np.allclose(yt, yt[0]):
        r2 = np.nan
        reasons.append("zero_variance_in_y_true_for_r2")
    else:
        r2 = round(float(r2_score(yt, yp)), 4)

    pos_mask = yt > 0.0
    n_mape = int(pos_mask.sum())
    if n_mape == 0:
        mape = np.nan
        reasons.append("no_positive_pm25_mean_for_mape")
    else:
        mape = round(float(np.mean(np.abs(yt[pos_mask] - yp[pos_mask]) / yt[pos_mask]) * 100.0), 2)

    return {
        "n_samples": int(len(yt)),
        "n_mape_samples": n_mape,
        "rmse": round(rmse, 4),
        "mae": round(mae, 4),
        "r2": r2,
        "mape_pct": mape,
        "null_reason": "; ".join(reasons) if reasons else None,
    }


def _json_safe_metric_dict(m: dict[str, Any]) -> dict[str, Any]:
    """Chuyển các giá trị NaN sang None để ghi JSON hợp chuẩn."""
    out: dict[str, Any] = {}
    for k, v in m.items():
        if isinstance(v, float) and np.isnan(v):
            out[k] = None
        else:
            out[k] = v
    return out


def _compare_pair(m_b1: dict[str, Any], m_b2: dict[str, Any], tol: float = 1e-12) -> dict[str, Any]:
    """
    So sánh hai baseline theo quy ước:
      delta = Metric(Baseline 2) - Metric(Baseline 1)
      Với MAE và RMSE: delta < 0 nghĩa là Baseline 2 có sai số thấp hơn; delta > 0 nghĩa là Baseline 1 thấp hơn.
    """
    mae1, mae2 = m_b1.get("mae"), m_b2.get("mae")
    rmse1, rmse2 = m_b1.get("rmse"), m_b2.get("rmse")
    r2_1, r2_2 = m_b1.get("r2"), m_b2.get("r2")
    mape1, mape2 = m_b1.get("mape_pct"), m_b2.get("mape_pct")

    def _diff(v2: Any, v1: Any, digits: int = 4) -> float | None:
        if (
            v1 is None
            or v2 is None
            or (isinstance(v1, float) and np.isnan(v1))
            or (isinstance(v2, float) and np.isnan(v2))
        ):
            return None
        return round(float(v2) - float(v1), digits)

    d_mae = _diff(mae2, mae1, 4)
    d_rmse = _diff(rmse2, rmse1, 4)
    d_r2 = _diff(r2_2, r2_1, 4)
    d_mape = _diff(mape2, mape1, 2)

    def _better_err(d: float | None) -> str | None:
        if d is None:
            return None
        if d > tol:
            return MODEL_B1_CODE
        if d < -tol:
            return MODEL_B2_CODE
        return "Tie"

    better_mae = _better_err(d_mae)
    better_rmse = _better_err(d_rmse)
    if better_mae == MODEL_B1_CODE and better_rmse == MODEL_B1_CODE:
        winner = MODEL_B1_CODE
        status = "Baseline_1_Win"
    elif better_mae == MODEL_B2_CODE and better_rmse == MODEL_B2_CODE:
        winner = MODEL_B2_CODE
        status = "Baseline_2_Win"
    elif better_mae == "Tie" and better_rmse == "Tie":
        winner = None
        status = "Tie"
    else:
        winner = None
        status = "Inconclusive"

    return {
        "delta_mae_b2_minus_b1_ug_m3": d_mae,
        "delta_rmse_b2_minus_b1_ug_m3": d_rmse,
        "delta_r2_b2_minus_b1": d_r2,
        "delta_mape_pct_b2_minus_b1": d_mape,
        "better_mae_model": better_mae,
        "better_rmse_model": better_rmse,
        "winner_model_code": winner,
        "comparison_status": status,
    }


def _metric_pair(
    y_true: np.ndarray,
    pred_b1: np.ndarray,
    pred_b2: np.ndarray,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Nhận nhãn và hai dự đoán, trả metric JSON-safe và so sánh cùng một tập."""
    m1 = _json_safe_metric_dict(compute_metrics(y_true, pred_b1))
    m2 = _json_safe_metric_dict(compute_metrics(y_true, pred_b2))
    return m1, m2, _compare_pair(m1, m2)


def _prediction_arrays(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Lấy nhãn và dự đoán theo cùng thứ tự dòng để tính metric từng nhóm."""
    return (
        df["y_true"].to_numpy(dtype="float64"),
        df["pred_baseline1"].to_numpy(dtype="float64"),
        df["pred_baseline2"].to_numpy(dtype="float64"),
    )


def _registry_metric_rows(
    run_id: str,
    scope_type: str,
    scope_id: str,
    sub_sum: dict[str, Any],
    m1: dict[str, Any],
    m2: dict[str, Any],
    fold_id: int | None = None,
) -> list[dict[str, Any]]:
    """Đóng gói metric của hai baseline thành hai dòng registry cùng phạm vi."""
    return [
        {
            "run_id": run_id,
            "model_code": model_code,
            "scope_type": scope_type,
            "scope_id": scope_id,
            "fold_id": fold_id,
            "n_samples": sub_sum["n_samples"],
            "n_mape_samples": m_dict["n_mape_samples"],
            "n_stations": sub_sum["n_stations"],
            "n_grids": sub_sum["n_grids"],
            "n_days": sub_sum["n_days"],
            "date_min": sub_sum["date_min"],
            "date_max": sub_sum["date_max"],
            "mae_ug_m3": m_dict["mae"],
            "rmse_ug_m3": m_dict["rmse"],
            "r2": m_dict["r2"],
            "mape_pct": m_dict["mape_pct"],
            "null_reason": m_dict["null_reason"],
        }
        for model_code, m_dict in ((MODEL_B1_CODE, m1), (MODEL_B2_CODE, m2))
    ]


def _metrics_by_flag(
    predictions: pd.DataFrame,
    run_id: str,
    column: str,
    groups: list[tuple[str, int]],
    scope_type: str,
    fold_id: int | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Phân rã theo cờ nhị phân, giữ cả nhóm rỗng để phản ánh độ phủ."""
    by_flag: dict[str, Any] = {}
    registry_rows: list[dict[str, Any]] = []
    for key, value in groups:
        sub = predictions[predictions[column] == value]
        sub_sum = summarize_dataset(sub)
        m1, m2, comparison = _metric_pair(*_prediction_arrays(sub))
        by_flag[key] = {
            **sub_sum,
            f"{column}_flag": value,
            "baseline1": m1,
            "baseline2": m2,
            "comparison": comparison,
        }
        registry_rows.extend(_registry_metric_rows(run_id, scope_type, key, sub_sum, m1, m2, fold_id))
    return by_flag, registry_rows


def _cv_metrics_by_fold(oof_df: pd.DataFrame, run_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Tính metric và dòng registry theo fold theo thứ tự ID tăng dần."""
    rows: list[dict[str, Any]] = []
    by_fold: list[dict[str, Any]] = []
    for fid, grp in oof_df.groupby("fold_id", sort=True):
        f_sum = summarize_dataset(grp)
        m1f, m2f, comp_f = _metric_pair(*_prediction_arrays(grp))
        by_fold.append(
            {
                "fold_id": int(fid),
                **f_sum,
                "grid_ids": sorted(grp["grid_id"].astype(str).unique()),
                "baseline1": m1f,
                "baseline2": m2f,
                "comparison": comp_f,
            }
        )
        rows.extend(_registry_metric_rows(run_id, "fold", f"fold_{int(fid)}", f_sum, m1f, m2f, int(fid)))
    return by_fold, rows


def _cv_metrics_by_grid(
    oof_df: pd.DataFrame,
    run_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[float], list[float]]:
    """Tính metric và giữ MAE chưa làm tròn của từng ô để tính macro-MAE."""
    rows: list[dict[str, Any]] = []
    by_grid_raw: list[dict[str, Any]] = []
    exact_grid_mae_b1: list[float] = []
    exact_grid_mae_b2: list[float] = []

    for gid, grp in oof_df.groupby("grid_id", sort=True):
        g_sum = summarize_dataset(grp)
        yg, p1g, p2g = _prediction_arrays(grp)
        exact_mae1 = float(mean_absolute_error(yg, p1g))
        exact_mae2 = float(mean_absolute_error(yg, p2g))
        exact_grid_mae_b1.append(exact_mae1)
        exact_grid_mae_b2.append(exact_mae2)

        m1g, m2g, comp_g = _metric_pair(yg, p1g, p2g)
        fold_vals = sorted(int(x) for x in grp["fold_id"].unique())

        by_grid_raw.append(
            {
                "grid_id": str(gid),
                "fold_ids": fold_vals,
                "fold_id": fold_vals[0] if len(fold_vals) == 1 else None,
                "station_ids": sorted(grp["station_id"].astype(str).unique()),
                "station_names": sorted(grp["station_name"].astype(str).unique()),
                **g_sum,
                "baseline1": m1g,
                "baseline2": m2g,
                "comparison": comp_g,
            }
        )
        fold_id = fold_vals[0] if len(fold_vals) == 1 else None
        rows.extend(_registry_metric_rows(run_id, "grid", str(gid), g_sum, m1g, m2g, fold_id))

    by_grid = sorted(by_grid_raw, key=lambda r: (-r["n_samples"], r["grid_id"]))
    return by_grid, rows, exact_grid_mae_b1, exact_grid_mae_b2


def _cv_macro_by_grid(
    run_id: str,
    overall_summary: dict[str, Any],
    m1_all: dict[str, Any],
    m2_all: dict[str, Any],
    exact_grid_mae_b1: list[float],
    exact_grid_mae_b2: list[float],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Tính macro-MAE từ MAE chưa làm tròn, mỗi ô có trọng số như nhau."""
    macro_mae_b1 = round(float(np.mean(exact_grid_mae_b1)), 4)
    macro_mae_b2 = round(float(np.mean(exact_grid_mae_b2)), 4)
    delta_macro_mae = round(float(np.mean(np.array(exact_grid_mae_b2) - np.array(exact_grid_mae_b1))), 4)
    macro_b1_dict = {
        "n_samples": overall_summary["n_samples"],
        "n_mape_samples": m1_all["n_mape_samples"],
        "mae": macro_mae_b1,
        "rmse": None,
        "r2": None,
        "mape_pct": None,
        "null_reason": "macro_unweighted_grid_average_defined_for_mae_only",
    }
    macro_b2_dict = {
        "n_samples": overall_summary["n_samples"],
        "n_mape_samples": m2_all["n_mape_samples"],
        "mae": macro_mae_b2,
        "rmse": None,
        "r2": None,
        "mape_pct": None,
        "null_reason": "macro_unweighted_grid_average_defined_for_mae_only",
    }
    macro_by_grid = {
        "definition": "Unweighted arithmetic mean of per-grid MAE across all unique grid_ids.",
        "n_grids": len(exact_grid_mae_b1),
        "baseline1_macro_mae_ug_m3": macro_mae_b1,
        "baseline2_macro_mae_ug_m3": macro_mae_b2,
        "delta_macro_mae_b2_minus_b1_ug_m3": delta_macro_mae,
        "better_macro_mae_model": (
            MODEL_B1_CODE if delta_macro_mae > 1e-12 else (MODEL_B2_CODE if delta_macro_mae < -1e-12 else "Tie")
        ),
    }
    rows = _registry_metric_rows(
        run_id,
        "macro_by_grid",
        "ALL_GRIDS_UNWEIGHTED",
        overall_summary,
        macro_b1_dict,
        macro_b2_dict,
    )
    return macro_by_grid, rows


def _cv_win_loss_summary(by_fold: list[dict[str, Any]], by_grid: list[dict[str, Any]]) -> dict[str, Any]:
    """Đếm fold và ô mà mỗi baseline có MAE thấp hơn."""
    fold_b1_mae_wins = sum(1 for f in by_fold if f["comparison"]["better_mae_model"] == MODEL_B1_CODE)
    fold_b2_mae_wins = sum(1 for f in by_fold if f["comparison"]["better_mae_model"] == MODEL_B2_CODE)
    grid_b1_mae_wins = sum(1 for g in by_grid if g["comparison"]["better_mae_model"] == MODEL_B1_CODE)
    grid_b2_mae_wins = sum(1 for g in by_grid if g["comparison"]["better_mae_model"] == MODEL_B2_CODE)
    grid_ties = sum(1 for g in by_grid if g["comparison"]["better_mae_model"] == "Tie")
    return {
        "by_fold_mae": {
            "total_folds": len(by_fold),
            "baseline1_better": fold_b1_mae_wins,
            "baseline2_better": fold_b2_mae_wins,
            "tie": len(by_fold) - fold_b1_mae_wins - fold_b2_mae_wins,
        },
        "by_grid_mae": {
            "total_grids": len(by_grid),
            "baseline1_better": grid_b1_mae_wins,
            "baseline2_better": grid_b2_mae_wins,
            "tie": grid_ties,
        },
    }


def _compute_cv_breakdown(oof_df: pd.DataFrame, run_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Nhận dự đoán OOF, trả metric tổng hợp và bản ghi registry theo từng phạm vi."""
    overall_summary = summarize_dataset(oof_df)
    m1_all, m2_all, comp_all = _metric_pair(*_prediction_arrays(oof_df))
    overall_rows = _registry_metric_rows(run_id, "overall", "ALL", overall_summary, m1_all, m2_all)
    by_fold, fold_rows = _cv_metrics_by_fold(oof_df, run_id)
    by_grid, grid_rows, exact_mae_b1, exact_mae_b2 = _cv_metrics_by_grid(oof_df, run_id)
    macro_by_grid, macro_rows = _cv_macro_by_grid(
        run_id,
        overall_summary,
        m1_all,
        m2_all,
        exact_mae_b1,
        exact_mae_b2,
    )
    by_aod, aod_rows = _metrics_by_flag(
        oof_df,
        run_id,
        "aod_047_missing",
        [("aod_available", 0), ("aod_missing", 1)],
        "aod_group",
    )
    metrics_payload = {
        "unit_mae_rmse": "ug/m3",
        "mape_definition": "mean(|y_true - y_pred| / y_true) * 100 on rows with pm25_mean > 0",
        "sign_convention": (
            "delta = Metric(Baseline 2) - Metric(Baseline 1); for MAE/RMSE, delta < 0 means Baseline 2 is better."
        ),
        "dataset_summary": overall_summary,
        "overall": {
            **overall_summary,
            "baseline1": m1_all,
            "baseline2": m2_all,
            "comparison": comp_all,
        },
        "macro_by_grid": macro_by_grid,
        "win_loss_summary": _cv_win_loss_summary(by_fold, by_grid),
        "by_fold": by_fold,
        "by_grid": by_grid,
        "by_aod": by_aod,
    }
    return metrics_payload, overall_rows + fold_rows + grid_rows + macro_rows + aod_rows
