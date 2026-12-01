#!/usr/bin/env bash
# ==============================================================================
# Script khởi động toàn bộ hệ thống PM2.5 Hà Nội bằng 1-chạm (Docker Compose)
# ==============================================================================
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

compose_args=(up -d --wait --wait-timeout "${PM25_WAIT_TIMEOUT:-900}")
for arg in "$@"; do
    case "$arg" in
        --build) compose_args+=(--build) ;;
        --full-data) export IMPORT_SMOKE_MONTH=all ;;
        *) echo "Cách dùng: ./run.sh [--build] [--full-data]" >&2; exit 2 ;;
    esac
done

echo "================================================================================"
echo "     PM2.5 HÀ NỘI — KHỞI ĐỘNG TOÀN BỘ HỆ THỐNG 1-CHẠM (DOCKER COMPOSE)          "
echo "================================================================================"

# 1. Kiểm tra Docker
echo -e "\n[1/5] Kiểm tra Docker Engine..."
if ! docker info >/dev/null 2>&1; then
    echo "LỖI: Docker chưa được bật hoặc người dùng không có quyền chạy docker." >&2
    exit 1
fi
echo "  -> Docker Engine đang hoạt động tốt."

# 2. File .env
echo -e "\n[2/5] Kiểm tra file cấu hình .env..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "  -> Đã tự động tạo file .env từ .env.example."
else
    echo "  -> File .env đã tồn tại."
fi

# 3. Gói dữ liệu (tự động tải từ GitHub Release nếu chưa có)
echo -e "\n[3/5] Kiểm tra gói dữ liệu bàn giao (Parquet & Geometry)..."
BUNDLE_NAME="pm25-handover-2026-11-04.tar.gz"
BUNDLE_TAR="handover_bundles/${BUNDLE_NAME}"
BUNDLE_URL="https://github.com/NguyenThinh06/hanoi_pm25/releases/download/v1.0.0/${BUNDLE_NAME}"
BUNDLE_SHA256="0013bae87171042c3822347ff0fc4509ea9da2d95108b41296adc0069dc2b8f0"

if [ ! -f "HANDOVER_MANIFEST.json" ]; then
    if [ ! -f "$BUNDLE_TAR" ]; then
        echo "  -> Chưa có gói dữ liệu. Đang tự động tải từ GitHub Release (~86MB)..."
        echo "     $BUNDLE_URL"
        mkdir -p handover_bundles
        if command -v curl >/dev/null 2>&1; then
            dl_ok=0; curl -fL --retry 3 -o "${BUNDLE_TAR}.part" "$BUNDLE_URL" && dl_ok=1
        else
            dl_ok=0; wget -O "${BUNDLE_TAR}.part" "$BUNDLE_URL" && dl_ok=1
        fi
        if [ "$dl_ok" -ne 1 ]; then
            rm -f "${BUNDLE_TAR}.part"
            echo "  [LỖI] Không tải được gói dữ liệu. Vui lòng tải thủ công:" >&2
            echo "    $BUNDLE_URL" >&2
            echo "  rồi đặt vào thư mục 'handover_bundles/' và chạy lại ./run.sh" >&2
            exit 1
        fi
        mv -f "${BUNDLE_TAR}.part" "$BUNDLE_TAR"
    fi

    if command -v sha256sum >/dev/null 2>&1; then
        actual_sha=$(sha256sum "$BUNDLE_TAR" | awk '{print $1}')
    else
        actual_sha=$(shasum -a 256 "$BUNDLE_TAR" | awk '{print $1}')
    fi
    if [ "$actual_sha" != "$BUNDLE_SHA256" ]; then
        echo "  [LỖI] Checksum SHA256 của $BUNDLE_TAR không khớp (file hỏng hoặc tải dở)." >&2
        echo "  Hãy xóa file này rồi chạy lại ./run.sh" >&2
        exit 1
    fi

    echo "  -> Đang giải nén gói dữ liệu..."
    if ! tar -xzf "$BUNDLE_TAR" || [ ! -f "HANDOVER_MANIFEST.json" ]; then
        echo "Giải nén gói bàn giao thất bại." >&2
        exit 1
    fi
    echo "  -> Giải nén hoàn tất."
else
    echo "  -> Dữ liệu bàn giao đã sẵn sàng."
fi

# 4. Khởi động và chờ PostGIS, importer, API và dashboard.
echo -e "\n[4/5] Khởi động Docker Compose và chờ nạp dữ liệu..."
if ! docker compose "${compose_args[@]}"; then
    echo "Hệ thống chưa sẵn sàng. Kiểm tra bằng: docker compose logs importer api frontend" >&2
    exit 1
fi

# 5. Lấy cổng thực tế, kể cả khi đã đổi trong .env.
frontend_address=$(docker compose port frontend 80)
api_address=$(docker compose port api 8000)
dashboard_url="http://localhost:${frontend_address##*:}"
echo -e "\n[5/5] Hệ thống đã sẵn sàng."
echo "  Giao diện Dashboard : $dashboard_url"
echo "  Tài liệu API Swagger: http://localhost:${api_address##*:}/docs"
echo "  Kiểm tra sức khỏe   : $dashboard_url/health"
