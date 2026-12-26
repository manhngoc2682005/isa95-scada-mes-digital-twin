# HỆ THỐNG MES / ERP, QUẢN LÝ ĐƠN HÀNG VÀ TÍNH TOÁN OEE THỜI GIAN THỰC

## 1. Vai trò của MES (Manufacturing Execution System)
Hệ thống MES đóng vai trò trái tim điều hành sản xuất, giải quyết bài toán "Làm cái gì, Làm như thế nào, Ai làm, Đang làm đến đâu, và Hiệu quả ra sao?".

Trong dự án này, Tầng MES & ERP được thiết kế chuẩn mực với backend **FastAPI** hiệu năng cao, tích hợp trực tiếp **Cơ sở dữ liệu SQLite** (`mes_erp/industrial_mes_erp.db`) và giao diện Web Cockpit tương tác thời gian thực tại địa chỉ `http://localhost:8050`.

---

## 2. Mô hình Master Data và Quản lý Kế hoạch Sản xuất (ERP)

### 2.1. Định mức Sản phẩm & Nguyên vật liệu (Product Master & BOM)
Mỗi sản phẩm trong nhà máy đều gắn liền với định mức kỹ thuật rõ ràng:
- **`PROD_WATER_500` (Nước khoáng thiên nhiên 500ml)**:
  + Vỏ chai: 1 chai PET 500ml
  + Nắp: 1 nắp 28mm
  + Nhãn: 1 nhãn nước khoáng
  + Dung dịch: 505 ml nước tinh khiết (bao gồm dung sai hao hụt)
  + Tốc độ thiết kế tiêu chuẩn: 60 chai/phút (Cycle time lý tưởng: 1.0 giây/chai).
- **`PROD_ENERGY_330` (Nước tăng lực 330ml)**:
  + Vỏ lon nhôm 330ml, Nắp khoen, 332 ml dịch, Tốc độ: 80 chai/phút (Cycle time: 0.75 giây/lon).
- **`PROD_TEA_450` (Trà xanh đóng chai 450ml)**:
  + Vỏ PET 450ml, Nắp 28mm, 453 ml dịch, Tốc độ: 55 chai/phút.

### 2.2. Vòng đời Lệnh Sản xuất (Work Order Lifecycle)
Trạng thái của một đơn hàng chuyển dịch theo quy trình chuẩn:
$$\text{PLANNED} \xrightarrow{\text{Dispatch}} \text{IN\_PROGRESS} \xrightarrow{\text{Finish Target}} \text{COMPLETED}$$
- Khi tạo mới, đơn hàng ở trạng thái `PLANNED`.
- Khi người vận hành bấm **"Nạp vào chuyền" (Dispatch)**:
  1. Đơn chuyển sang `IN_PROGRESS`, ghi nhận mốc thời gian bắt đầu (`started_at`).
  2. MES tự động tải Recipe và Target Quantity xuống PLC qua MQTT Topic.
  3. PLC bắt đầu chạy và đếm sản phẩm.
- Khi bộ đếm `good_count` chạm ngưỡng `target_quantity`:
  1. Đơn tự động chuyển sang `COMPLETED`, ghi nhận mốc kết thúc (`completed_at`).
  2. MES tự động thực hiện **Hạch toán kho tự động (Inventory Reconciliation)**: Khấu trừ số lượng phôi chai, nắp, nước tiêu hao từ kho nguyên liệu và cộng sản phẩm hoàn chỉnh vào kho thành phẩm.
  3. Tạo hồ sơ lô hàng xuất xưởng (**Lot Genealogy**).

---

## 3. Thuật toán Tính toán Chỉ số OEE Thời gian thực

OEE (Overall Equipment Effectiveness) là thước đo tiêu chuẩn quốc tế đánh giá hiệu quả sử dụng tài sản nhà máy. Hệ thống tự động thu thập dữ liệu và tính toán OEE định kỳ mỗi giây (1.0s) theo công thức toán học chuẩn:

$$\text{OEE} = A \times P \times Q$$

### 3.1. Tính Độ Sẵn sàng (Availability - A):
Phản ánh mức độ tổn thất thời gian do dừng máy (sự cố hỏng hóc, chờ vật tư, dừng khẩn cấp):

$$A = \frac{\text{Operating Time}}{\text{Planned Production Time}} = \frac{T_{\text{run}}}{T_{\text{run}} + T_{\text{down}}}$$

Trong đó:
- $T_{\text{run}}$: Thời gian máy thực sự chạy sinh công (State = `RUNNING`).
- $T_{\text{down}}$: Tổng thời gian máy bị gián đoạn do sự cố (State = `FAULT` hoặc `SUSPENDED`).

### 3.2. Tính Hiệu suất Vận hành (Performance - P):
Phản ánh mức độ tổn thất tốc độ do máy chạy chậm hơn tốc độ thiết kế:

$$P = \frac{\text{Ideal Cycle Time} \times \text{Total Count}}{\text{Operating Time}} = \frac{T_{\text{ideal}} \times (N_{\text{good}} + N_{\text{scrap}})}{T_{\text{run}}}$$

Trong đó $T_{\text{ideal}} = \frac{60}{\text{Tốc độ thiết kế (bpm)}}$.

### 3.3. Tính Tỷ lệ Chất lượng (Quality - Q):
Phản ánh mức độ tổn thất sản lượng do lỗi chất lượng, phế phẩm:

$$Q = \frac{\text{Good Count}}{\text{Total Count}} = \frac{N_{\text{good}}}{N_{\text{good}} + N_{\text{scrap}}}$$

---

## 4. Tự động Ghi nhận Sự cố Dừng máy (Downtime Tracker)
Khi máy chuyển từ trạng thái `RUNNING` sang `FAULT` hoặc `SUSPENDED`, luồng xử lý sự kiện trong `mes_erp/app.py` tự động:
1. Ghi nhận thời điểm bắt đầu dừng máy (`start_time`), mã lỗi (`fault_code`) và nguyên nhân (`fault_reason`: Kẹt chai, Nút dừng khẩn, v.v.).
2. Khi sự cố được khắc phục (`RESET` hoặc `CLEAR_FAULT`) và máy chuyển về `IDLE` hoặc `RUNNING`, hệ thống tự động chốt thời điểm kết thúc (`end_time`), tính thời lượng dừng máy chính xác theo giây (`duration_sec`) và cộng dồn vào tổng thời gian dừng máy của ca.
3. Toàn bộ nhật ký được hiển thị tại bảng **"Nhật ký Dừng máy & Sự cố (Downtime Logs)"** trên giao diện Web Cockpit.
