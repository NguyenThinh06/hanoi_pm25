"""CLI điều phối toàn bộ pipeline dữ liệu và mô hình PM2.5 Hà Nội (01/01/2021 - 30/09/2026).

Các lệnh chính:
  python run.py dims             -> tạo dim_grid_1km, dim_date, dim_station
  python run.py fetch-openaq     -> tải metadata trạm + giờ PM2.5, PM10, temp, RH
  python run.py fetch-meteo      -> tải ERA5-Land + ERA5 BLH từ Google Earth Engine
  python run.py fetch-satellite  -> tải S5P (NO2, CO, O3, SO2), MODIS AOD, VIIRS từ GEE
  python run.py staging          -> làm sạch và chuẩn hóa đơn vị/QC vào data/staging/
  python run.py facts            -> tổng hợp bảng core facts vào data/core/
  python run.py marts            -> ghép bảng mart lưới và mart huấn luyện vào data/marts/
  python run.py build            -> chạy trọn bộ dims -> staging -> facts -> marts
  python run.py evaluate         -> chạy 3 phép đánh giá (Spatial GroupKFold, Random KFold, Temporal Split)
  python run.py evaluate-spatial -> so sánh Ridge/XGBoost và đo độ nhạy với vùng đệm không gian
  python run.py research-report  -> tạo bảng độ phủ, kết quả kiểm thử và biểu đồ từ dữ liệu gốc
  python run.py train-final      -> huấn luyện & lưu 2 model cuối trên toàn bộ dữ liệu hợp lệ vào outputs/models/
  python run.py train            -> chạy trọn bộ evaluate + train-final (kèm --estimate-grid nếu ước tính lưới)
  python run.py predict          -> sinh dự đoán hồi cứu PM2.5 trên toàn lưới từ hai model đã lưu
  python run.py lint             -> kiểm tra code bằng ruff
  python run.py test             -> chạy unit tests bằng pytest
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def _exec(cmd: list[str]) -> None:
    ret = subprocess.call(cmd)
    if ret != 0:
        sys.exit(ret)


def build_parser() -> argparse.ArgumentParser:
    """Khai báo toàn bộ lệnh và tham số cho điểm vào duy nhất của dự án."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("dims", help="Tạo dim_grid_1km, dim_date, dim_station")

    _add_fetch_parsers(sub)

    sub.add_parser("staging", help="Xây dựng các bảng staging (QC giờ, đổi đơn vị)")
    sub.add_parser("facts", help="Xây dựng các bảng core facts cấp ngày")
    sub.add_parser("marts", help="Xây dựng bảng feature marts cho mô hình")
    sub.add_parser("build", help="Chạy tuần tự: dims -> staging -> facts -> marts")

    _add_evaluation_parsers(sub)
    _add_training_parsers(sub)
    _add_prediction_parser(sub)

    p_lint = sub.add_parser("lint", help="Kiểm tra chất lượng code với ruff")
    p_lint.add_argument("--fix", action="store_true", help="Tự động sửa lỗi lint")

    sub.add_parser("test", help="Chạy unit tests với pytest")
    return parser


def _add_fetch_parsers(sub: argparse._SubParsersAction) -> None:
    """Khai báo các lệnh thu thập dữ liệu theo năm hoặc tháng."""
    p_oaq = sub.add_parser("fetch-openaq", help="Tải metadata và số đo giờ OpenAQ v3")
    p_oaq.add_argument("--metadata-only", action="store_true", help="Chỉ tải locations.json")
    p_oaq.add_argument("--overwrite", action="store_true", help="Tải lại cả sensor-năm đã có")
    p_oaq.add_argument("--limit-sensors", type=int, default=0, help="Giới hạn số sensor (0 = tất cả)")
    p_oaq.add_argument("--year", type=int, default=None, help="Chỉ tải 1 năm UTC")

    p_met = sub.add_parser("fetch-meteo", help="Tải khí tượng ERA5-Land + ERA5 BLH từ GEE")
    p_met.add_argument("--overwrite", action="store_true", help="Tải lại tháng đã có")
    p_met.add_argument("--workers", type=int, default=4, help="Số luồng song song")
    p_met.add_argument("--month", type=str, default=None, help="Chỉ tải 1 tháng YYYY-MM")

    p_sat = sub.add_parser("fetch-satellite", help="Tải vệ tinh S5P, MODIS MAIAC AOD, VIIRS từ GEE")
    p_sat.add_argument("--overwrite", action="store_true", help="Tải lại tháng đã có")
    p_sat.add_argument("--workers", type=int, default=4, help="Số luồng song song")
    p_sat.add_argument("--month", type=str, default=None, help="Chỉ tải 1 tháng YYYY-MM")


def _add_evaluation_parsers(sub: argparse._SubParsersAction) -> None:
    """Khai báo tham số đánh giá, vùng đệm và đường dẫn báo cáo."""
    p_eval = sub.add_parser(
        "evaluate",
        help="Đánh giá Baseline 1 & 2 theo 3 phương pháp (Spatial GroupKFold, Random KFold, Temporal Split)",
    )
    p_eval.add_argument(
        "--method",
        choices=["all", "spatial_groupkfold", "random_kfold", "temporal_split"],
        default="all",
        help="Phương pháp đánh giá cần chạy (mặc định: all)",
    )
    p_eval.add_argument("--folds", type=int, default=5, help="Số fold CV (mặc định: 5)")
    p_eval.add_argument("--seed", type=int, default=42, help="Random seed chuẩn (mặc định: 42)")
    p_eval.add_argument("--all-days", action="store_true", help="Dùng cả ngày có < 18 giờ hợp lệ")

    p_spatial = sub.add_parser("evaluate-spatial", help="So sánh Ridge và XGBoost với và không có vùng đệm")
    p_spatial.add_argument("--train-path", type=Path, help="Đường dẫn mart huấn luyện Parquet")
    p_spatial.add_argument("--output-dir", type=Path, help="Thư mục ghi metrics.json và predictions.parquet")
    p_spatial.add_argument("--folds", type=int, default=5)
    p_spatial.add_argument("--seed", type=int, default=42)
    p_spatial.add_argument("--buffer-km", type=float, default=5.0, help="Bán kính vùng đệm theo km")
    p_spatial.add_argument("--all-days", action="store_true", help="Dùng cả ngày có < 18 giờ hợp lệ")

    p_report = sub.add_parser("research-report", help="Chạy lại đánh giá và tạo báo cáo từ dữ liệu nghiên cứu")
    p_report.add_argument("--data-dir", type=Path, help="Thư mục chứa các bảng core và marts")
    p_report.add_argument("--output-dir", type=Path, help="Thư mục lưu các lần chạy")
    p_report.add_argument("--buffer-km", type=float, default=5.0, help="Bán kính vùng đệm của lượt thứ hai")


def _add_training_parsers(sub: argparse._SubParsersAction) -> None:
    """Giữ tùy chọn huấn luyện cuối và huấn luyện kèm đánh giá."""
    p_tf = sub.add_parser(
        "train-final",
        help="Huấn luyện và lưu Baseline 1 & 2 trên toàn bộ dữ liệu hợp lệ vào outputs/models/",
    )
    p_tf.add_argument("--seed", type=int, default=42, help="Random seed chuẩn (mặc định: 42)")
    p_tf.add_argument(
        "--model-version",
        type=str,
        default="v2.0.0-retrospective",
        help="Phiên bản model cuối (mặc định: v2.0.0-retrospective)",
    )
    p_tf.add_argument("--all-days", action="store_true", help="Dùng cả ngày có < 18 giờ hợp lệ")
    p_tf.add_argument(
        "--estimate-grid",
        action="store_true",
        help="Chạy thêm ước tính trên toàn bộ 7,57 triệu ô-ngày sau khi lưu model cuối",
    )

    p_trn = sub.add_parser(
        "train",
        help="Chạy trọn bộ 3 đánh giá (evaluate) và huấn luyện 2 model cuối (train-final)",
    )
    p_trn.add_argument("--folds", type=int, default=5, help="Số fold CV (mặc định: 5)")
    p_trn.add_argument("--seed", type=int, default=42, help="Random seed chuẩn (mặc định: 42)")
    p_trn.add_argument(
        "--model-version",
        type=str,
        default="v2.0.0-retrospective",
        help="Phiên bản model cuối (mặc định: v2.0.0-retrospective)",
    )
    p_trn.add_argument("--all-days", action="store_true", help="Dùng cả ngày có < 18 giờ hợp lệ")
    p_trn.add_argument(
        "--estimate-grid",
        action="store_true",
        help="Chạy thêm ước tính trên toàn bộ 7,57 triệu ô-ngày",
    )


def _add_prediction_parser(sub: argparse._SubParsersAction) -> None:
    """Khai báo phạm vi suy luận và chính sách sử dụng lại partition."""
    p_pred = sub.add_parser(
        "predict",
        help="Sinh dự đoán hồi cứu PM2.5 trên toàn lưới từ hai model đã lưu",
    )
    p_pred.add_argument(
        "--model",
        choices=["baseline1", "baseline2", "both"],
        default="both",
        help="Chọn mô hình suy luận (baseline1, baseline2, both; mặc định: both)",
    )
    p_pred.add_argument("--start-date", type=str, default=None, help="Ngày bắt đầu (YYYY-MM-DD)")
    p_pred.add_argument("--end-date", type=str, default=None, help="Ngày kết thúc (YYYY-MM-DD)")
    p_pred.add_argument("--output-dir", type=str, default=None, help="Thư mục lưu prediction")
    p_pred.add_argument("--no-resume", action="store_true", help="Ghi đè partition đã có")
    p_pred.add_argument("--run-id", type=str, default=None, help="Mã lần chạy run_id")


def _fetch_monthly(module: str, args: argparse.Namespace) -> None:
    """Chuyển cùng nhóm cờ tải theo tháng cho khí tượng và vệ tinh."""
    cmd = [sys.executable, "-m", module, "--workers", str(args.workers)]
    if args.overwrite:
        cmd.append("--overwrite")
    if args.month:
        cmd += ["--month", args.month]
    _exec(cmd)


def cmd_dims(_args: argparse.Namespace) -> None:
    """Tạo ba bảng danh mục trước khi dựng dữ liệu ngày."""
    from src.pipeline.build_dims import build_all_dims

    build_all_dims()


def cmd_fetch_openaq(args: argparse.Namespace) -> None:
    """Chuyển tùy chọn CLI sang lệnh tải OpenAQ."""
    cmd = [sys.executable, "-m", "src.ingest.fetch_openaq"]
    if args.metadata_only:
        cmd.append("--metadata-only")
    if args.overwrite:
        cmd.append("--overwrite")
    if args.limit_sensors:
        cmd += ["--limit-sensors", str(args.limit_sensors)]
    if args.year is not None:
        cmd += ["--year", str(args.year)]
    _exec(cmd)


def cmd_fetch_meteo(args: argparse.Namespace) -> None:
    """Tải dữ liệu khí tượng theo tháng qua module ingest."""
    _fetch_monthly("src.ingest.fetch_meteo", args)


def cmd_fetch_satellite(args: argparse.Namespace) -> None:
    """Tải dữ liệu vệ tinh theo tháng qua module ingest."""
    _fetch_monthly("src.ingest.fetch_satellite", args)


def cmd_staging(_args: argparse.Namespace) -> None:
    """Chạy QC và chuẩn hóa các nguồn đã tải."""
    from src.pipeline.build_staging import build_staging

    build_staging()


def cmd_facts(_args: argparse.Namespace) -> None:
    """Tổng hợp dữ liệu đã qua QC thành bảng sự kiện cấp ngày."""
    from src.pipeline.build_facts import build_facts

    build_facts()


def cmd_marts(_args: argparse.Namespace) -> None:
    """Ghép đặc trưng cho tập huấn luyện và lưới suy luận."""
    from src.pipeline.build_marts import build_marts

    build_marts()


def cmd_build(_args: argparse.Namespace) -> None:
    """Chạy tuần tự bốn bước dựng bảng từ danh mục đến mart."""
    from src.pipeline.build_dims import build_all_dims
    from src.pipeline.build_facts import build_facts
    from src.pipeline.build_marts import build_marts
    from src.pipeline.build_staging import build_staging

    build_all_dims()
    build_staging()
    build_facts()
    build_marts()


def cmd_evaluate(args: argparse.Namespace) -> None:
    """Chọn phương pháp đánh giá và chuyển tham số sang mô hình."""
    from src.models.train_baselines import run_all_evaluations

    methods = ("spatial_groupkfold", "random_kfold", "temporal_split") if args.method == "all" else (args.method,)
    run_all_evaluations(
        n_splits=args.folds,
        seed=args.seed,
        valid_days_only=not args.all_days,
        methods=methods,
    )


def cmd_evaluate_spatial(args: argparse.Namespace) -> None:
    """Đánh giá trên ô giữ lại, theo bán kính vùng đệm đã chọn."""
    from src.common.config import MART_STATION_TRAINING, OUTPUTS
    from src.models.spatial_sensitivity import evaluate_spatial_sensitivity

    output_dir = args.output_dir or OUTPUTS / "evaluation" / "spatial_sensitivity"
    try:
        metrics = evaluate_spatial_sensitivity(
            train_path=args.train_path or MART_STATION_TRAINING,
            output_dir=output_dir,
            n_splits=args.folds,
            seed=args.seed,
            buffer_km=args.buffer_km,
            valid_days_only=not args.all_days,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"{exc}", file=sys.stderr)
        raise SystemExit(2) from None
    print(f"{metrics['run_id']}: {output_dir / 'metrics.json'}")


def cmd_research_report(args: argparse.Namespace) -> None:
    """Dựng báo cáo từ các bảng nghiên cứu được chỉ định."""
    from notebooks.research_report import build_report
    from src.common.config import DATA, OUTPUTS

    try:
        report = build_report(
            args.data_dir or DATA, args.output_dir or OUTPUTS / "research_report", buffer_km=args.buffer_km
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"{exc}", file=sys.stderr)
        raise SystemExit(2) from None
    print(report)


def cmd_train_final(args: argparse.Namespace) -> None:
    """Lưu hai model cuối và ước tính lưới khi có yêu cầu."""
    from src.common.config import MART_GRID_DAILY, OUTPUTS
    from src.models.train_baselines import estimate_full_grid, train_final_models

    trained = train_final_models(
        seed=args.seed,
        valid_days_only=not args.all_days,
        model_version=args.model_version,
    )
    if args.estimate_grid and MART_GRID_DAILY.exists():
        out_grid = OUTPUTS / "predictions" / "pred_grid_daily_pm25.parquet"
        out_grid.parent.mkdir(parents=True, exist_ok=True)
        estimate_full_grid(
            trained["baseline1"]["model"],
            trained["baseline2"]["model"],
            MART_GRID_DAILY,
            out_grid,
        )


def cmd_train(args: argparse.Namespace) -> None:
    """Đánh giá rồi huấn luyện hai model phục vụ bản đồ hồi cứu."""
    from src.models.train_baselines import train_and_evaluate

    train_and_evaluate(
        n_splits=args.folds,
        seed=args.seed,
        valid_days_only=not args.all_days,
        estimate_grid=args.estimate_grid,
        model_version=args.model_version,
    )


def cmd_predict(args: argparse.Namespace) -> None:
    """Suy luận theo model và khoảng ngày đã chọn, hỗ trợ resume."""
    from src.models.inference import run_inference

    run_inference(
        model=args.model,
        start_date=args.start_date,
        end_date=args.end_date,
        output_dir=args.output_dir,
        resume=not args.no_resume,
        run_id=args.run_id,
    )


def cmd_lint(args: argparse.Namespace) -> None:
    """Chạy Ruff với phạm vi file được CI dùng."""
    cmd = [
        sys.executable,
        "-m",
        "ruff",
        "check",
        "src",
        "tests",
        "scripts",
        "run.py",
        "notebooks/make_sample_data.py",
        "notebooks/eda_charts.py",
        "notebooks/station_coverage.py",
        "notebooks/plot_spatial_errors.py",
        "notebooks/research_report.py",
    ]
    if args.fix:
        cmd.append("--fix")
    _exec(cmd)


def cmd_test(_args: argparse.Namespace) -> None:
    """Chạy bộ test cấu hình trong pyproject.toml."""
    _exec([sys.executable, "-m", "pytest", "-v"])


COMMANDS = {
    "dims": cmd_dims,
    "fetch-openaq": cmd_fetch_openaq,
    "fetch-meteo": cmd_fetch_meteo,
    "fetch-satellite": cmd_fetch_satellite,
    "staging": cmd_staging,
    "facts": cmd_facts,
    "marts": cmd_marts,
    "build": cmd_build,
    "evaluate": cmd_evaluate,
    "evaluate-spatial": cmd_evaluate_spatial,
    "research-report": cmd_research_report,
    "train-final": cmd_train_final,
    "train": cmd_train,
    "predict": cmd_predict,
    "lint": cmd_lint,
    "test": cmd_test,
}


def main() -> None:
    """Phân tích tham số rồi gọi handler của lệnh đã chọn."""
    args = build_parser().parse_args()
    COMMANDS[args.cmd](args)


if __name__ == "__main__":
    main()
