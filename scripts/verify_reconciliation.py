"""Đối soát nồng độ PM2.5 ở ba điểm giữa Parquet, PostgreSQL và GET /api/map."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import duckdb
import psycopg
from dotenv import load_dotenv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POINTS = [
    {
        "name": "Điểm 1 (Khu vực Ba Đình / Đống Đa, Baseline 2)",
        "grid_id": "grid_584000_2324000",
        "date": "2024-01-15",
        "model_id": "Baseline_2_OpenAQ_Meteo_Sat:v2.0.0-retrospective",
        "model_alias": "baseline2",
        "version": "v2.0.0-retrospective",
    },
    {
        "name": "Điểm 2 (Khu vực Hoàn Kiếm, Baseline 1)",
        "grid_id": "grid_585000_2324000",
        "date": "2024-01-15",
        "model_id": "Baseline_1_OpenAQ_Meteo:v2.0.0-retrospective",
        "model_alias": "baseline1",
        "version": "v2.0.0-retrospective",
    },
    {
        "name": "Điểm 3 (Khu vực An Khánh / Hoài Đức, Baseline 2)",
        "grid_id": "grid_574000_2322000",
        "date": "2024-01-20",
        "model_id": "Baseline_2_OpenAQ_Meteo_Sat:v2.0.0-retrospective",
        "model_alias": "baseline2",
        "version": "v2.0.0-retrospective",
    },
]


def query_parquet_value(point: dict[str, str], bundle_dir: Path | None = None) -> float | None:
    """Tra cứu giá trị chính xác từ file Parquet partition tương ứng."""
    relative = Path("predictions", point["model_alias"], point["version"], f"{point['date'][:7]}.parquet")
    if bundle_dir is None:
        # Use one extracted bundle consistently when its manifest is present.
        roots = (ROOT,) if (ROOT / "HANDOVER_MANIFEST.json").is_file() else (
            ROOT, ROOT / "outputs", ROOT / "outputs" / "handover_staging"
        )
    else:
        roots = (bundle_dir.expanduser(),)
    parquet_path = next((root / relative for root in roots if (root / relative).is_file()), None)
    if parquet_path is None:
        return None
    with duckdb.connect() as conn:
        rows = conn.execute(
            """
            SELECT pm25_pred FROM read_parquet(?)
            WHERE grid_id = ? AND date = ? AND model_id = ?
            LIMIT 2
            """,
            (str(parquet_path), point["grid_id"], point["date"], point["model_id"]),
        ).fetchall()
    return finite_value(rows[0][0]) if len(rows) == 1 else None


def finite_value(value: object) -> float | None:
    return float(value) if type(value) in (int, float) and math.isfinite(value) else None


def query_db_value(point: dict[str, str], db_url: str | None) -> float | None:
    """Tra cứu trực tiếp từ PostgreSQL."""
    if not db_url:
        return None
    try:
        with psycopg.connect(
            db_url, connect_timeout=3, options="-c default_transaction_read_only=on -c statement_timeout=5000"
        ) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT pm25_pred FROM grid_daily_predictions
                    WHERE grid_id = %s AND date = %s AND model_id = %s
                    """,
                    (point["grid_id"], point["date"], point["model_id"]),
                )
                row = cur.fetchone()
                return finite_value(row[0]) if row else None
    except psycopg.Error as exc:
        print(f"  [DB] Không truy vấn được PostgreSQL ({type(exc).__name__}).", file=sys.stderr)
        return None


def query_api_value(point: dict[str, str], api_base_url: str) -> float | None:
    """Gọi HTTP GET sang API server để lấy giá trị nồng độ phục vụ frontend."""
    # 1. Gọi /api/map
    params = urllib.parse.urlencode({"date": point["date"], "model_id": point["model_id"]})
    url = f"{api_base_url.rstrip('/')}/api/map?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "HanoiPM25-Reconciliation/1.0"})
        with urllib.request.urlopen(req, timeout=5) as res:
            if res.status == 200:
                payload = json.loads(res.read().decode("utf-8"))
                for item in payload.get("data", []):
                    if item.get("grid_id") == point["grid_id"]:
                        return finite_value(item.get("pm25_pred"))
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        print(f"  [API] Không đọc được phản hồi ({type(exc).__name__}).", file=sys.stderr)

    return None


def run_reconciliation(api_url: str, db_url: str | None, bundle_dir: Path | None = None) -> bool:
    print("================================================================================")
    print("BẮT ĐẦU ĐỐI SOÁT 3 ĐIỂM DỮ LIỆU PM2.5 HÀ NỘI (GÓI 4)")
    print(f"  + API Endpoint: {api_url}")
    print(f"  + PostgreSQL  : {'Đã cấu hình' if db_url else 'Chưa cấu hình'}")
    print("================================================================================\n")

    all_passed = True
    results = []

    for i, pt in enumerate(DEFAULT_POINTS, 1):
        print(f"Đang kiểm tra {pt['name']}...")
        print(f"  -> Khóa: grid_id={pt['grid_id']} | date={pt['date']} | model={pt['model_alias']}")

        try:
            v_parquet = query_parquet_value(pt, bundle_dir)
        except (OSError, duckdb.Error) as exc:
            print(f"  [Parquet] Không đọc được partition ({type(exc).__name__}).", file=sys.stderr)
            v_parquet = None
        v_db = query_db_value(pt, db_url)
        v_api = query_api_value(pt, api_url)

        sources = {"Parquet": v_parquet, "PostgreSQL": v_db, "API": v_api}
        missing = [source for source, value in sources.items() if value is None]
        differences = [source for source, value in sources.items() if value is not None and value != v_parquet]
        if missing:
            status = "THIẾU " + ", ".join(missing)
        elif differences:
            status = "LỆCH " + ", ".join(differences)
        else:
            status = "KHỚP 100% (ĐẠT)"
        if missing or differences:
            all_passed = False

        results.append(
            {
                "stt": i,
                "name": pt["name"],
                "grid_id": pt["grid_id"],
                "date": pt["date"],
                "model": pt["model_alias"],
                "parquet": v_parquet,
                "db": v_db,
                "api": v_api,
                "status": status,
            }
        )

    # Hiển thị bảng tổng hợp
    header = (
        f"{'STT':<4} | {'Mã ô':<22} | {'Ngày':<10} | {'Model':<10} | "
        f"{'Parquet':<10} | {'Postgres':<10} | {'API':<10} | {'Kết quả'}"
    )
    print("\n" + "=" * 95)
    print(header)
    print("-" * 95)
    for r in results:
        p_str = f"{r['parquet']:.4f}" if r["parquet"] is not None else "N/A"
        db_str = f"{r['db']:.4f}" if r["db"] is not None else "N/A"
        api_str = f"{r['api']:.4f}" if r["api"] is not None else "N/A"
        row = (
            f"{r['stt']:<4} | {r['grid_id']:<22} | {r['date']:<10} | {r['model']:<10} | "
            f"{p_str:<10} | {db_str:<10} | {api_str:<10} | {r['status']}"
        )
        print(row)
    print("=" * 95 + "\n")

    if all_passed:
        print(">>> KẾT QUẢ: ĐỐI SOÁT 3 ĐIỂM ĐẠT CHUẨN NGHIỆM THU! (Sai lệch = 0.000000 µg/m³)")
    else:
        print(">>> KẾT QUẢ: CÓ SAI LỆCH HOẶC THIẾU DỮ LIỆU. Vui lòng kiểm tra lại dịch vụ.")

    return all_passed


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Script đối soát 3 điểm (Gói 4)")
    api_port = os.getenv("API_PORT") or "8000"
    parser.add_argument("--api-url", default=os.getenv("API_URL") or f"http://localhost:{api_port}", help="Địa chỉ API")
    parser.add_argument("--db-url", default=os.getenv("DATABASE_URL"), help="Chuỗi kết nối PostgreSQL")
    parser.add_argument("--bundle-dir", type=Path, help="Thư mục đã giải nén gói bàn giao")
    args = parser.parse_args()

    success = run_reconciliation(api_url=args.api_url, db_url=args.db_url, bundle_dir=args.bundle_dir)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
