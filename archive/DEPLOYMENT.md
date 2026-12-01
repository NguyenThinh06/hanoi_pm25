# Hướng dẫn Triển khai & Vận hành Hệ thống PM2.5 Hà Nội (Gói 4)

> Tài liệu hướng dẫn tích hợp, khởi động 1-chạm, kiểm thử end-to-end, đối soát 3 điểm và sao lưu phục hồi toàn bộ hệ thống phục vụ người dùng cuối.

---

## 1. Kiến trúc Hệ thống Tích hợp (Architecture)

Hệ thống được đóng gói hoàn chỉnh bằng **Docker Compose** với 3 dịch vụ chính chạy trên mạng nội bộ cách ly `hanoi_pm25_net`:

```mermaid
flowchart LR
    User(["👤 Người dùng / Trình duyệt"]):::client
    
    subgraph DockerHost["Docker Host (Hệ thống PM2.5 Hà Nội)"]
        subgraph FrontendContainer["Container: hanoi_pm25_frontend (Port 80)"]
            Nginx["Nginx Reverse Proxy & Web Server"]
            Static["React Dashboard UI (dist/)"]
        end
        
        subgraph ApiContainer["Container: hanoi_pm25_api (Port 8000)"]
            FastAPI["FastAPI App (uvicorn)"]
            Cache["RAM Cache (TTL 300s)"]
            Pool["Connection Pool (psycopg)"]
        end
        
        subgraph DbContainer["Container: hanoi_pm25_db (Port 5432)"]
            PostGIS[("PostgreSQL 16 + PostGIS")]
            Volume[("Volume: hanoi_pm25_postgres_data")]
        end
    end

    User -->|"HTTP :80"| Nginx
    Nginx -->|"Giao diện tĩnh"| Static
    Nginx -->|"Proxy /api/* & /health"| FastAPI
    FastAPI --> Cache
    FastAPI --> Pool
    Pool -->|"TCP :5432"| PostGIS
    PostGIS --- Volume

    classDef client fill:#e0f2fe,stroke:#0284c7,stroke-width:2px;
```

### Các dịch vụ trong Docker Compose:

| Dịch vụ | Tên Container | Image / Build | Cổng ngoài | Vai trò |
|---|---|---|---|---|
| **`db`** | `hanoi_pm25_db` | `postgis/postgis:16-3.4` | `5432` | Lưu trữ không gian ô lưới, trạm quan trắc và 15,15 triệu dòng prediction. |
| **`api`** | `hanoi_pm25_api` | Build từ `./Dockerfile` (Python 3.12-slim) | `8000` | Backend FastAPI, phục vụ 7 endpoint REST chuẩn Hợp đồng v1. |
| **`frontend`** | `hanoi_pm25_frontend` | Build từ `./frontend/Dockerfile` (Nginx Alpine) | `80` | Nginx phục vụ web tĩnh React và reverse proxy chuyển tiếp `/api` sang backend. |

---

## 2. Khởi động từ bản clone mới

Chạy `bash run.sh` hoặc `.\run.ps1` từ repo. Script tạo `.env`, tải và giải nén gói bàn giao khi cần. Compose chờ PostGIS sẵn sàng, chạy importer rồi kiểm tra API và dashboard qua `/health`.

Dashboard dùng cổng 80 và API dùng cổng 8000 theo mặc định. Script in URL theo các cổng đã cấu hình. Khi cần build lại image, dùng `bash run.sh --build` hoặc `.\run.ps1 -Build`.

---

## 3. Quy trình Nạp dữ liệu vào Database (Data Ingestion)

Sau khi cơ sở dữ liệu khởi động lần đầu, chạy script import dữ liệu bàn giao:

### Cách 1: Nạp thử nghiệm nhanh (Smoke Test 1 tháng — Khuyến nghị)

`bash run.sh` hoặc `.\run.ps1` nạp tháng `2024-01` theo cấu hình mẫu. Chọn tháng khác bằng `IMPORT_SMOKE_MONTH=YYYY-MM` trong `.env`.
Nạp dữ liệu không gian, trạm quan trắc và partition tháng `2024-01` của cả 2 model (~220.000 dòng):

```powershell
python scripts/import.py --bundle-dir . --smoke-month 2024-01
```

### Cách 2: Nạp toàn bộ dữ liệu lịch sử

Dùng `bash run.sh --full-data` hoặc `.\run.ps1 -FullData`. Compose cập nhật dữ liệu trong volume hiện có và khởi động lại API để tải danh sách ngày mới. Có thể tăng `PM25_WAIT_TIMEOUT` (giây) trong môi trường gọi script nếu máy cần thêm thời gian nạp.
Lệnh gọi importer trực tiếp nạp 15.154.780 dòng trong 69 tháng cho mỗi mô hình.

```powershell
python scripts/import.py --bundle-dir . --smoke-month all
```

> [!NOTE]
Script `import.py` cập nhật bản ghi hiện có theo khóa `(grid_id, date, model_id)` bằng `ON CONFLICT DO UPDATE`. Chạy lại cùng gói giữ nguyên số bản ghi.

---

## 4. Biên bản & Kịch bản Đối soát 3 Điểm Bắt buộc

Theo [hợp đồng bàn giao](HANDOVER.md), script kiểm tra ba điểm mẫu trong tháng 01/2024. Mỗi điểm đạt khi Parquet, PostgreSQL và `GET /api/map` cùng trả về một giá trị hữu hạn bằng nhau.

### Chạy kiểm tra tự động:
```powershell
python scripts/verify_reconciliation.py --bundle-dir . --api-url http://localhost
```

`--bundle-dir` trỏ đến thư mục đã giải nén chứa `predictions/`. Script đọc `DATABASE_URL` từ môi trường hoặc `.env`. Dùng URL dashboard đã in khi chạy nếu đã đổi cổng. CI tự tạo một bộ bàn giao giả lập hai tháng để kiểm tra cả chế độ demo và nạp đầy đủ.

### Kết quả mẫu đạt tiêu chuẩn nghiệm thu:
```text
===================================================================================================
STT  | Mã ô                  | Ngày       | Model      | Parquet    | Postgres   | API        | Kết quả
---------------------------------------------------------------------------------------------------
1    | grid_584000_2324000    | 2024-01-15 | baseline2  | 35.7200    | 35.7200    | 35.7200    | KHỚP 100% (ĐẠT)
2    | grid_585000_2324000    | 2024-01-15 | baseline1  | 29.4100    | 29.4100    | 29.4100    | KHỚP 100% (ĐẠT)
3    | grid_574000_2322000    | 2024-01-20 | baseline2  | 42.1500    | 42.1500    | 42.1500    | KHỚP 100% (ĐẠT)
===================================================================================================

>>> KẾT QUẢ: ĐỐI SOÁT 3 ĐIỂM ĐẠT CHUẨN NGHIỆM THU! (Sai lệch tuyệt đối = 0.000000 µg/m³)
```

*Trên giao diện React Dashboard, khi click vào ô `grid_584000_2324000`, phần **"Giá trị API"** hiển thị chính xác số thực `35.72`, trùng khớp hoàn toàn với số liệu từ Parquet và Database.*

---

## 5. Quy trình Sao lưu & Phục hồi Cơ sở Dữ liệu

Kịch bản sao lưu và phục hồi được tự động hóa hoàn toàn thông qua container Docker:

### 5.1. Sao lưu (Backup - `pg_dump` định dạng nén `-Fc`)
* **Trên Windows PowerShell:**
  ```powershell
  .\scripts\backup_restore.ps1 -Action backup -BackupFile "backups/hanoi_pm25_latest.dump"
  ```
* **Trên Linux / macOS / Bash:**
  ```bash
  ./scripts/backup_restore.sh backup backups/hanoi_pm25_latest.dump
  ```

### 5.2. Phục hồi (Restore - `pg_restore --clean`)
* **Trên Windows PowerShell:**
  ```powershell
  .\scripts\backup_restore.ps1 -Action restore -BackupFile "backups/hanoi_pm25_latest.dump"
  ```
* **Trên Linux / macOS / Bash:**
  ```bash
  ./scripts/backup_restore.sh restore backups/hanoi_pm25_latest.dump
  ```

---

## 6. Xử lý Sự cố & Vận hành Thường nhật (Troubleshooting)

### Kiểm tra log thời gian thực của các dịch vụ:
```powershell
docker compose logs -f api       # Xem log FastAPI
docker compose logs -f frontend  # Xem log Nginx
docker compose logs -f db        # Xem log PostgreSQL
```

### Xung đột cổng:
* Nếu cổng `80` hoặc `8000` trên máy chủ đã bị chiếm bởi ứng dụng khác (ví dụ IIS, Apache):
  Sửa trong file `.env`:
  ```ini
  FRONTEND_PORT=8080
  API_PORT=9000
  ```
  Sau đó khởi động lại: `docker compose up -d`.

### Tắt và dọn dẹp hệ thống:
```powershell
docker compose down             # Dừng containers nhưng bảo toàn dữ liệu volume
docker compose down -v          # Dừng và xóa toàn bộ dữ liệu volume (khi muốn nạp lại từ đầu)
```
