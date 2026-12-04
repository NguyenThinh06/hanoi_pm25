# Chạy lại EDA

Các notebook chạy với **Python 3.13**. Tạo môi trường riêng và cài các phiên bản đã kiểm thử từ thư mục gốc repo.

```bash
python3.13 -m venv .venv-eda
source .venv-eda/bin/activate
python -m pip install -r requirements-notebooks.txt
```

Trên PowerShell, dùng `py -3.13 -m venv .venv-eda` và `.\.venv-eda\Scripts\Activate.ps1`.

## Chạy thử với dữ liệu mẫu

```bash
python notebooks/make_sample_data.py
export PM25_DATA_DIR="$PWD/outputs/notebook_sample"
jupyter nbconvert --to notebook --execute --output-dir outputs/notebook_runs notebooks/0[12]*.ipynb
```

Trên PowerShell, đặt `$env:PM25_DATA_DIR = (Resolve-Path outputs/notebook_sample).Path` và truyền hai đường dẫn `.ipynb` rõ ràng vào lệnh `jupyter nbconvert`. Mở các notebook đã chạy trong `outputs/notebook_runs` để xem kết quả. Nếu bộ mẫu đã có, có thể dùng lại hoặc chọn một thư mục trống khác bằng `--output-dir`.

Bộ mẫu cố định gồm 17 ô, 11 trạm giả lập, các ngày đại diện qua bốn mùa và các giá trị thiếu để chạy đủ phần khám phá. Các chỉ số tính trên bộ mẫu dùng để minh họa thao tác. Để chạy phép đánh giá bổ sung với cùng bộ mẫu, cài `requirements.txt` trong môi trường pipeline riêng rồi chạy lệnh sau từ thư mục gốc.

```bash
python run.py evaluate-spatial --train-path outputs/notebook_sample/marts/mart_station_daily_training.parquet \
  --output-dir outputs/notebook_sample_evaluation
```

## Chạy với dữ liệu nghiên cứu

### Độ phủ trạm từ gói bàn giao

Notebook 03 đọc số đo thật trong gói bàn giao đã giải nén. Các tệp cần có là `HANDOVER_MANIFEST.json`, `stations/dim_station.parquet` và `stations/fct_station_daily_observations.parquet`. Nếu giải nén ở nơi khác, đặt `PM25_BUNDLE_DIR` thành đường dẫn tuyệt đối tới thư mục đó.

```bash
jupyter nbconvert --to notebook --execute --output-dir outputs/notebook_runs notebooks/03_handover_station_coverage.ipynb
```

Mở notebook đã chạy trong `outputs/notebook_runs/`. Biểu đồ PNG 220 dpi và bảng CSV nằm trong `outputs/eda_station_coverage/`. Heatmap cho xem tỷ lệ ngày hợp lệ của từng trạm cùng số trạm có dữ liệu mỗi tháng. Biểu đồ so sánh gồm hai đường PM2.5 trung bình tháng và phần cột chênh lệch có mốc 0. Số trạm góp dữ liệu được ghi dưới mỗi tháng.

### EDA đầy đủ với bảng của pipeline

Notebook đọc từ `data/` khi biến `PM25_DATA_DIR` chưa được thiết lập. Trỏ biến này đến một thư mục khác nếu các bảng nghiên cứu đặt ở nơi khác. Các bảng cần có gồm `core/dim_grid_1km.parquet`, `core/dim_station.parquet`, `core/fct_station_daily.parquet`, `staging/stg_openaq_hourly.parquet`, `marts/mart_grid_daily_features.parquet` và `marts/mart_station_daily_training.parquet`.

Nếu chưa có các bảng này, cài `requirements.txt` trong môi trường pipeline và cấu hình `OPENAQ_API_KEY`, `GEE_PROJECT` theo `.env.example`. Dùng quyền truy cập Earth Engine hợp lệ và chạy theo thứ tự sau.

```bash
python run.py fetch-openaq
python run.py dims
python run.py fetch-meteo
python run.py fetch-satellite
python run.py build
```

Chạy lại lệnh `nbconvert` với môi trường notebook sau khi tạo đủ bảng. Gói bàn giao phục vụ dashboard chỉ chứa lớp hình học, số đo trạm, metadata và kết quả ước tính. Để tái tạo đúng số liệu lịch sử khi nguồn ngoài đã cập nhật, cần lưu lại cùng phiên bản bảng đầu vào với lần chạy nghiên cứu.

### Sai số tại ô kiểm thử

Từ thư mục gốc, dùng môi trường đã cài `requirements.txt` để chạy:

```bash
python run.py evaluate-spatial --buffer-km 5
python -m notebooks.plot_spatial_errors
```

Ridge và hai Baseline dùng cùng các ô kiểm thử ở cả hai lượt vùng đệm 0 và 5 km. Nhóm PM2.5 cao gồm các mẫu kiểm thử có số đo từ phân vị 90 của tập huấn luyện tương ứng trở lên.

`outputs/evaluation/spatial_sensitivity/` lưu dự đoán ngoài fold và bảng chỉ số. Các chỉ số gồm MAE chung, MAE với trọng số bằng nhau giữa các ô và độ lệch có dấu. `outputs/spatial_errors/` lưu bản đồ điểm và biểu đồ sai số của hai Baseline. Hình mặc định dùng lượt vùng đệm 0 km. Truyền `--buffer-km 5 --output-dir outputs/spatial_errors_buffer_5` cho lệnh vẽ để xem lượt 5 km.

### Báo cáo từ dữ liệu nghiên cứu

```bash
python run.py research-report
```

Lệnh chạy lại đánh giá theo vị trí rồi tạo `report.md` trong một thư mục riêng dưới `outputs/research_report/`. Báo cáo có bảng độ phủ, kết quả nhóm bụi cao và hình cho hai vùng đệm. Cùng thư mục có mã băm của dữ liệu đầu vào, phiên bản thư viện, danh sách ô kiểm thử theo fold và các dự đoán ngoài fold. Hai notebook EDA dùng cùng cách đếm độ phủ với báo cáo.
