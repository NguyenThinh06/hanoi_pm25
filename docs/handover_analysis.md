# Phân tích từ gói bàn giao

Hai phép phân tích dùng số đo PM2.5 thật trong `pm25-handover-2026-11-04`. Mẫu gồm **7.290 ngày-trạm hợp lệ tại 32 trạm trên 30 ô lưới**, từ tháng 01/2021 đến tháng 09/2026. Quy tắc chọn mẫu giữ các trạm trong phạm vi Hà Nội và các ngày có ít nhất 18 giờ đo hợp lệ.

## Độ phủ trạm và trung bình theo tháng

Notebook chọn cửa sổ dài nhất, tối đa 12 tháng, có ít nhất ba trạm đạt 50% số ngày hợp lệ trong từng tháng. Với gói này, cửa sổ là **11/2025–09/2026** và có **3 trạm cố định**. Số trạm có số đo hợp lệ trong từng tháng của cửa sổ dao động từ 3 đến 6.

Trong tháng **04/2026**, trung bình từ nhóm cố định là **48,09 µg/m³**, còn trung bình từ tất cả trạm có số đo là **42,21 µg/m³**, chênh **+5,88 µg/m³**. Đây là mức chênh tuyệt đối lớn nhất trong cửa sổ. Mỗi trạm đóng góp một giá trị trung bình tháng. Kết quả cho thấy số trung bình thay đổi theo cách chọn trạm, đồng thời ngày có số đo vẫn có thể khác nhau giữa các trạm. [Cách tạo heatmap và biểu đồ xu hướng](../notebooks/README.md#độ-phủ-trạm-từ-gói-bàn-giao)

## Ridge với lịch và tọa độ

```bash
python run.py evaluate-handover-ridge
```

Khi gói được giải nén ở nơi khác, truyền thêm `--bundle-dir`. Ridge dùng 7 biến lịch và tọa độ, với `alpha=1`. GroupKFold chia 5 fold theo mã ô lưới. Bộ chuẩn hóa học từ tập huấn luyện của từng fold, và mọi dự đoán dùng để tính sai số đều đến từ các ô được giữ riêng trong fold đó.

| Chỉ số | Kết quả |
| --- | ---: |
| MAE trên toàn bộ mẫu kiểm thử | 19,04 µg/m³ |
| Macro-MAE, mỗi ô một trọng số | 18,52 µg/m³ |

Đây là mốc tham chiếu cho khả năng suy rộng đến ô chưa thấy khi đầu vào gồm lịch và tọa độ. Các chỉ số lịch sử của XGBoost được ghi từ thí nghiệm riêng. Nếu cần so sánh trực tiếp hai thuật toán, hãy chạy cùng tập đặc trưng, dữ liệu và phép chia fold.

`outputs/evaluation/handover_ridge/` chứa `metrics.json` với cấu hình và mã băm tệp đầu vào, `predictions.parquet` với dự đoán ngoài fold, và `metrics_by_grid.parquet` với sai số của mỗi ô.
