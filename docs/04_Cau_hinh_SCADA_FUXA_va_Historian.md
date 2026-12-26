# CẤU HÌNH HỆ THỐNG SCADA / HMI (FUXA) VÀ HISTORIAN (INFLUXDB + GRAFANA)

## 1. Tầng SCADA / HMI với FUXA
FUXA là phần mềm SCADA mã nguồn mở nền tảng web hiện đại viết bằng Node.js và Angular, cho phép lập trình giao diện HMI trực quan kéo thả, hỗ trợ các chuẩn kết nối OPC UA, Modbus, MQTT, Siemens S7.

### Cấu hình FUXA trong Stack hệ thống:
- **Cổng giao diện Web**: `http://localhost:1881`
- **Kết nối Trục dữ liệu**:
  - Giao thức: `MQTTclient`
  - Địa chỉ Broker nội bộ container: `mqtt://industrial_mosquitto:1883`
  - Thiết bị cấu hình: `UNS_Mosquitto_Broker` (ID: `dev_uns_line1`)
- **Danh mục Tags ánh xạ**:
  + `Status` (Ánh xạ từ topic: `enterprise/plant1/area1/line1/machine1/status`, thuộc tính `state`)
  + `GoodCount` (Ánh xạ từ topic: `enterprise/plant1/area1/line1/machine1/production/count`, thuộc tính `good_count`)
  + `ScrapCount` (Ánh xạ từ topic: `enterprise/plant1/area1/line1/machine1/production/count`, thuộc tính `scrap_count`)
  + `Temperature` (Ánh xạ từ topic: `enterprise/plant1/area1/line1/machine1/telemetry`, thuộc tính `temperature`)
  + `Pressure` (Ánh xạ từ topic: `enterprise/plant1/area1/line1/machine1/telemetry`, thuộc tính `pressure`)
  + `MotorSpeed` (Ánh xạ từ topic: `enterprise/plant1/area1/line1/machine1/telemetry`, thuộc tính `motor_speed`)
  + `TankLevel` (Ánh xạ từ topic: `enterprise/plant1/area1/line1/machine1/telemetry`, thuộc tính `tank_level`)

### Script tự động hóa cấu hình:
File `fuxa/setup_fuxa.py` được cung cấp sẵn để giao tiếp qua REST API của FUXA (`POST http://localhost:1881/api/project`), giúp tự động thêm thiết bị và danh mục tags mà không cần thao tác bấm chuột thủ công phức tạp.

---

## 2. Tầng Historian (InfluxDB 2.7)
Khác với cơ sở dữ liệu quan hệ (RDBMS), InfluxDB là cơ sở dữ liệu chuỗi thời gian chuyên dụng (Time-Series Database - TSDB) được thiết kế tối ưu hóa cho hàng triệu điểm đo mỗi giây với dung lượng nén cao và khả năng truy vấn theo khoảng thời gian cực nhanh.

### Thông số kỹ thuật InfluxDB:
- **Cổng Web & API**: `http://localhost:8086`
- **Tổ chức (Organization)**: `industrial_org`
- **Bucket lưu trữ**: `industrial_iot`
- **Tài khoản**: `admin` / Mật khẩu: `Admin12345678!`
- **Token xác thực API**: `my-super-secret-admin-token-1234567890`

### Cấu trúc Measurement trong InfluxDB:
1. **Measurement `telemetry`**:
   - Tags: `line=line1`, `machine=machine1`
   - Fields:
     - `temperature` (Float): Nhiệt độ bồn chiết rót (°C).
     - `pressure` (Float): Áp suất bơm (bar).
     - `tank_level` (Float): Mực dung dịch bồn đệm (%).
     - `motor_speed` (Float): Tốc độ động cơ chính (RPM).
     - `vibration` (Float): Độ rung vòng bi (mm/s).
     - `energy_kw` (Float): Công suất tiêu thụ điện (kW).
2. **Measurement `production`**:
   - Tags: `line=line1`, `order_id=WO-xxxx`
   - Fields: `good_count`, `scrap_count`, `total_count`, `state_code`
3. **Measurement `oee`**:
   - Tags: `line=line1`, `machine=machine1`
   - Fields: `availability`, `performance`, `quality`, `oee`

---

## 3. Dashboard Quản trị Trực quan với Grafana
Grafana là nền tảng phân tích và trực quan hóa dữ liệu công nghiệp số 1 hiện nay.

### Cấu hình Tự động (Auto-Provisioning):
Hệ thống đã cấu hình tự động 100% trong thư mục `grafana/provisioning/`:
- **Datasource (`datasources/influxdb.yml`)**: Tự động kết nối InfluxDB qua ngôn ngữ truy vấn **Flux** với bảo mật Token.
- **Dashboard (`dashboards/dashboards.yml` & `dashboards/oee_and_orders.json`)**: Tự động nạp sẵn bảng điều khiển chuyên nghiệp mang tên **"Smart Factory SCADA & MES Dashboard"**.

### Các thành phần hiển thị trên Grafana Dashboard:
1. **Hàng Gauge đo lường OEE**:
   - **Overall OEE**: Đồng hồ kim đổi màu theo ngưỡng (Dưới 65%: Đỏ, 65-85%: Vàng, Trên 85%: Xanh chuẩn thế giới).
   - **Availability Gauge**: Đo tỷ lệ thời gian máy chạy thực tế trên thời gian kế hoạch.
   - **Performance Gauge**: Đo tốc độ chạy thực tế so với chu kỳ lý thuyết.
   - **Quality Gauge**: Tỷ lệ sản phẩm đạt chuẩn trên tổng sản phẩm làm ra.
2. **Đồ thị chuỗi thời gian (Time-Series Panels)**:
   - **Sản lượng lũy kế**: So sánh đường Good Count (xanh lá) và Scrap Count (đỏ).
   - **Thông số công nghệ**: Biểu đồ đa trục thể hiện biến thiên Nhiệt độ (°C), Áp suất (bar) và Tốc độ máy (RPM).
