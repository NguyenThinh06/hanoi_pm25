"""Synchronize published evaluation tables with the versioned summary."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "docs/evaluation_summary.json"
TARGETS = (ROOT / "README.md", ROOT / "archive/model_report.md", ROOT / "archive/report.md")
START, END = "<!-- evaluation-summary:start -->\n", "\n<!-- evaluation-summary:end -->"
MODELS = ("baseline1", "baseline2")
CORE_METRICS = ("mae", "rmse", "r2", "mape_pct")


def render_table(summary: dict, doc: Path) -> str:
    detail = doc.name == "model_report.md"
    header = [
        "Phương pháp", "Mô hình", "Số mẫu", "MAE (µg/m³)", "RMSE (µg/m³)", "R²",
    ]
    if detail:
        header.extend(("MAPE (%)", "Macro-MAE theo ô (µg/m³)"))
    rows = [header, ["---"] * len(header)]
    for method in summary["methods"]:
        for index, model in enumerate(MODELS, 1):
            values = method[model]
            row = [method["label"], f"Baseline {index}", f"{method['n_samples']:,}".replace(",", ".")]
            row.extend(f"{values[key]:.4f}".replace(".", ",") for key in CORE_METRICS[:3])
            if detail:
                row.extend(
                    f"{values[key]:.{precision}f}".replace(".", ",")
                    for key, precision in (("mape_pct", 2), ("macro_mae", 4))
                )
            rows.append(row)
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    link = "docs/evaluation_summary.json" if doc.parent == ROOT else "../docs/evaluation_summary.json"
    if detail:
        lines.extend(("", f"Nguồn số liệu là {summary['source']}. {summary['verification']}", ""))
        lines.extend(f"- {m['label']} — `{m['related_run_id']}`" for m in summary["methods"])
    else:
        lines.extend(("", f"Xem [bảng số liệu lưu trong repo]({link})."))
    return "\n".join(lines)


def verify_artifacts(summary: dict, evaluation_dir: Path) -> None:
    for method in summary["methods"]:
        path = evaluation_dir / method["method"] / "metrics.json"
        metrics = json.loads(path.read_text(encoding="utf-8"))
        for field, expected in (("evaluation_method", method["method"]), ("run_id", method["related_run_id"])):
            if metrics[field] != expected:
                raise ValueError(f"{path}: {field} khác bảng số liệu bàn giao.")
        for model in MODELS:
            observed = metrics["overall"][model]
            for key in (*CORE_METRICS, "n_samples"):
                expected = method["n_samples"] if key == "n_samples" else method[model][key]
                if observed[key] != expected:
                    raise ValueError(f"{path}: {model}/{key} = {observed[key]}, bảng lưu {expected}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Kiểm tra tài liệu đã đồng bộ.")
    parser.add_argument("--verify-artifacts", type=Path, metavar="EVALUATION_DIR")
    args = parser.parse_args()
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    if args.verify_artifacts:
        verify_artifacts(summary, args.verify_artifacts)

    stale = []
    for path in TARGETS:
        original = path.read_text(encoding="utf-8")
        before, start, remainder = original.partition(START)
        _, end, after = remainder.partition(END)
        if not start or not end:
            raise ValueError(f"Thiếu mốc cập nhật bảng trong {path}.")
        updated = before + start + render_table(summary, path) + end + after
        if original != updated:
            if args.check:
                stale.append(str(path.relative_to(ROOT)))
            else:
                path.write_text(updated, encoding="utf-8")
    if stale:
        parser.exit(1, f"Cần đồng bộ bảng số liệu: {', '.join(stale)}\n")


if __name__ == "__main__":
    main()
