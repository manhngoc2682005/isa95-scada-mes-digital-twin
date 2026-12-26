# Hệ Thống Tích Hợp SCADA – MES/ERP Giả Lập (Dây Chuyền Chiết Rót PET 01)

Hệ thống mô phỏng và tích hợp khép kín hai chiều giữa tầng giám sát/điều khiển dây chuyền sản xuất (**PLC Simulator / OPC UA / FUXA SCADA HMI**) và tầng điều hành sản xuất – hoạch định nguồn lực (**MES / ERP / Digital Twin**) theo kiến trúc phân tầng **ISA-95 + MQTT Unified Namespace (UNS)**.

---

## Mục Lục
1. [Yêu cầu cài đặt & Cách khởi chạy / dừng hệ thống](#1-yêu-cầu-cài-đặt--cách-khởi-chạy--dừng-hệ-thống)
2. [Danh sách cổng truy cập & Tài khoản đăng nhập](#2-danh-sách-cổng-truy-cập--tài-khoản-đăng-nhập)
3. [Hướng dẫn thao tác & Xem bài từ A → Z (Kịch bản chạy thực tế)](#3-hướng-dẫn-thao-tác--xem-bài-từ-a--z-kịch-bản-chạy-thực-tế)
4. [Hướng dẫn xem các phân hệ phụ trợ (FUXA SCADA, Grafana, InfluxDB, Node-RED)](#4-hướng-dẫn-xem-các-phân-hệ-phụ-trợ-fuxa-scada-grafana-influxdb-node-red)
5. [Kiểm thử tự động & Xử lý lỗi thường gặp](#5-kiểm-thử-tự-động--xử-lý-lỗi-thường-gặp)
6. [Danh mục tài liệu thiết kế kỹ thuật (`docs/`)](#6-danh-mục-tài-liệu-thiết-kế-kỹ-thuật-docs)

---

## 1. Yêu Cầu Cài Đặt & Cách Khởi Chạy / Dừng Hệ Thống

### 1.1. Điều kiện tiên quyết
- Hệ điều hành Windows 10/11 (đã bật **WSL 2** và **Virtual Machine Platform**).
- Đã cài đặt **Docker Desktop** và đang mở ở trạng thái **Engine running**.

### 1.2. Khởi chạy toàn bộ hệ thống (Khuyên dùng)
Tại thư mục dự án `SCADA + MES+ERP`, nhấp đúp chuột chạy file:
```text
start_all.bat
```
Script này sẽ tự động thực hiện toàn bộ quy trình:
1. Khởi tạo khóa ký số bảo mật `runtime/mqtt-signing.key` (nếu chưa có) và chuẩn bị dữ liệu sạch cho InfluxDB & FUXA SCADA (`initialize_g2.ps1`).
2. Khởi chạy toàn bộ các container qua Docker Compose.
3. Chờ kết nối giữa `mes_erp` và `simulator` đạt trạng thái `GOOD`, đồng bộ cấu hình màn hình FUXA SCADA HMI (`:1881`) và tự động mở trình duyệt tại `http://localhost:8050`.

*(Cách thay thế bằng dòng lệnh PowerShell)*:
```powershell
powershell -ExecutionPolicy Bypass -File .\initialize_g2.ps1
docker compose up -d --build
python .\fuxa\setup_fuxa.py
```

### 1.3. Dừng hệ thống khi không sử dụng
Nhấp đúp vào file `stop_all.bat` hoặc mở PowerShell tại thư mục dự án và chạy:
```powershell
docker compose down
```

---

## 2. Danh Sách Cổng Truy Cập & Tài Khoản Đăng Nhập

| Phân hệ | Địa chỉ truy cập | Tài khoản / Mật khẩu | Vai trò trong kiến trúc ISA-95 |
| :--- | :--- | :--- | :--- |
| **Bảng Điều Hành MES/ERP & Digital Twin** | `http://localhost:8050` | Xem trong file `mes_erp/bootstrap-admin.txt` *(Username: `admin`)* | **Giao diện chính (Level 3–4):** Quản lý đơn hàng, điều độ APS, điều khiển chuyền, mô phỏng 3D/2D, OEE, cảnh báo, SPC và truy xuất lô. |
| **FUXA Web SCADA HMI** | `http://localhost:1881` | Không cần đăng nhập | **Màn hình SCADA HMI (Level 2):** Giám sát trực quan bồn đệm `TK-101`, 5 trạm, đèn Andon, bộ đếm và đồ thị xu hướng qua MQTT UNS & OPC UA. |
| **Grafana Analytics** | `http://localhost:3000` | `admin` / `Admin123!` | **Phân tích lịch sử (Historian BI):** Đồng hồ OEE ($A, P, Q$) và biểu đồ chuỗi thời gian dài hạn truy vấn từ InfluxDB. |
| **InfluxDB 2.7 Historian** | `http://localhost:8086` | `admin` / `Admin12345678!` | **CSDL Chuỗi thời gian:** Lưu trữ dữ liệu đo lường công nghiệp (`org: industrial_org`, `bucket: industrial_iot`). |
| **Node-RED Industrial Bridge** | `http://localhost:1880` | Không cần đăng nhập | **Luồng tích hợp sự kiện:** Theo dõi và mở rộng luồng xử lý gói tin MQTT UNS. |
| **OPC UA PLC Server** | `opc.tcp://localhost:4841/freeopcua/server/` | Read-Only Gateway | **Tầng PLC / Thiết bị (Level 1):** Cung cấp cây đối tượng `PackagingLine1` cho các phần mềm OPC UA Client (FUXA, UaExpert). |
| **Eclipse Mosquitto Broker** | `localhost:1883` *(WS: `9001`)* | Nội bộ UNS | **Trục truyền thông sự kiện (UNS):** Topic `enterprise/plant1/area1/line1/machine1/#` có ký xác thực HMAC-SHA256. |

---

## 3. Hướng Dẫn Thao Tác & Xem Bài Từ A → Z (Kịch Bản Chạy Thực Tế)

Khi mở trang chính **`http://localhost:8050`**, thanh điều hướng màu đen bên trái gồm **7 khu vực chức năng (`01` → `07`)**. Mặc định khách truy cập chỉ ở chế độ **Chỉ xem (`Khách · Chỉ xem`)**. Để chạy thử dây chuyền và kiểm chứng đầy đủ luồng dữ liệu 2 chiều, bạn thực hiện lần lượt các bước sau:

### Bước 1: Đăng nhập quyền Quản trị (`07 Tài khoản & Hệ thống`)
1. Mở file `mes_erp/bootstrap-admin.txt` trong thư mục dự án để sao chép mật khẩu của tài khoản `admin` (mật khẩu được hệ thống tự sinh bảo mật ở lần khởi tạo đầu tiên).
2. Trên giao diện web `http://localhost:8050`, chọn mục **`07 Tài khoản & Hệ thống`** ở cột menu bên trái.
3. Nhập **Tài khoản** `admin` và **Mật khẩu** vừa sao chép $\rightarrow$ nhấn **`Đăng nhập`**.
   - Huy hiệu trạng thái sẽ đổi sang **`admin · Quản trị`**, mở khóa toàn bộ quyền lập kế hoạch, kiểm định chất lượng, kho và vận hành máy.

---

### Bước 2: Mở khóa liên động sản xuất 3 bước trước khi chạy chuyền (`03 Điều hành & Kho vận`)
Giống như nhà máy đạt chuẩn thực tế, hệ thống **không cho phép nạp lệnh sản xuất bừa bãi** khi vật tư chưa kiểm định chất lượng hoặc chưa bàn giao ca. Bạn vào mục **`03 Điều hành & Kho vận`** để thực hiện 3 thao tác chuẩn bị sau (chỉ mất 1 phút):

1. **Duyệt chất lượng cho 4 lô nguyên vật liệu đầu kỳ (Tab con `Kho & Chất lượng`):**
   - Bấm tab **`Kho & Chất lượng`**. Mặc định các lô tồn đầu kỳ đang ở trạng thái **`Tạm giữ chờ kiểm`**.
   - Tại khung **`Ghi quyết định kiểm định chất lượng`**, lần lượt chọn 4 lô nguyên liệu của sản phẩm Nước khoáng 500ml và duyệt sang **`Đạt (Cho phép dùng)`**:
     - `OPENING-RM_WATER_BULK` (Nước tinh khiết)
     - `OPENING-RM_PET_BOTTLE_500` (Vỏ chai PET 500ml)
     - `OPENING-RM_CAP_28MM` (Nắp chai 28mm)
     - `OPENING-RM_LABEL_WATER` (Nhãn Nước khoáng 500ml)
   - Thông số nhập cho mỗi lô:
     - **Kết luận kiểm định:** `Đạt (Cho phép dùng)`
     - **Cỡ mẫu kiểm tra:** `10` *(số nguyên $\ge 1$)*
     - **Số mẫu lỗi:** `0` *(bắt buộc bằng `0` mới được duyệt Đạt)*
     - **Lý do / biên bản kiểm tra:** `Đạt tiêu chuẩn đầu vào` *(ít nhất 5 ký tự)*
     - Bấm **`Ghi quyết định kiểm định chất lượng`**.

2. **Mở ca sản xuất (Tab con `Ca & Bảo trì`):**
   - Chuyển sang tab **`Ca & Bảo trì`**.
   - Tại khung **`Mở / Đóng ca sản xuất`**:
     - **Mã ca:** `SHIFT-01`
     - **Tên ca / tổ vận hành:** `Ca Sáng Tổ 1`
     - **Thao tác:** `Mở mới` -> bấm **`Mở / Đóng ca sản xuất`**.

3. **Xác nhận vệ sinh & đổi mặt hàng (Tab con `Ca & Bảo trì`):**
   - Ngay bên cạnh là khung **`Xác nhận vệ sinh & đổi mặt hàng`**:
     - **Mặt hàng chuẩn bị chạy:** `Nước khoáng thiên nhiên 500ml` (`PROD_WATER_500`)
     - **Biên bản vệ sinh & chuẩn bị chuyền:** `Đã kiểm tra vệ sinh đường ống`
     - Tích chọn đủ 2 ô **`Đã xác minh vệ sinh đường ống`** và **`Đã dọn sạch vật tư mặt hàng trước`** -> bấm **`Xác nhận vệ sinh & đổi mặt hàng`**.

---

### Bước 3: Phát lệnh sản xuất từ hệ điều hành xuống thiết bị (Luồng đi xuống)
Vẫn tại mục **`03 Điều hành & Kho vận`**, kéo xuống bảng **`DANH SÁCH LỆNH SẢN XUẤT`**:
- **Mẹo xem nhanh trọn vòng đời chốt lô:** Bấm nút **`+ TẠO LỆNH MỚI`**, tạo lệnh mã `WO-DEMO-30`, sản phẩm `Nước khoáng thiên nhiên 500ml`, số lượng mục tiêu **`30`** chai (chỉ mất khoảng **35–40 giây** để chạy hoàn thành 100% đơn hàng và tự động sinh hồ sơ lô thành phẩm). Hoặc bạn có thể chạy trực tiếp lệnh mẫu `WO-2026-001` (`500` chai).
- Bấm nút **`Nạp vào chuyền`** tại dòng lệnh muốn sản xuất.
  - **Cơ chế diễn ra bên dưới:** Hệ thống kiểm tra và giữ chỗ tồn kho lô nhập trước xuất trước theo định mức (+10% dự phòng phế phẩm), ghi lệnh vào bảng `outbox`, ký số `HMAC-SHA256` gửi qua MQTT `/control` xuống `simulator`. Bộ mô phỏng PLC xác thực chữ ký, nạp công thức (tốc độ 60 chai/phút, thể tích 500ml), gửi gói xác nhận `/ack` về hệ điều hành và tự động khởi động dây chuyền (`Đang khởi động` $\rightarrow$ `Đang vận hành`).

---

### Bước 4: Quan sát dây chuyền chạy trực tiếp & Mô phỏng sự cố (`02 Giám sát & Mô phỏng 3D`)
Chuyển sang mục **`02 Giám sát & Mô phỏng 3D`** ở cột menu trái:
1. **Xem dữ liệu thực tế đi lên:**
   - Quan sát **Khung mô phỏng 3D** (có thể xoay chuột, thu phóng, chọn góc nhìn từng trạm `01 Cấp phôi` $\rightarrow$ `05 Đóng thùng`, nhấp trực tiếp vào thiết bị 3D để xem thông số, hoặc bấm **`SƠ ĐỒ 2D`**).
   - Ngay phía trên khung 3D là **5 thẻ trạng thái trạm thực tế (`Trạm 01 · Cấp phôi` $\rightarrow$ `Trạm 05 · Đóng thùng`)** hiển thị phương trình bảo toàn dòng chảy:
     $$\text{Đã đưa vào} = \text{Đạt} + \text{Phế phẩm} + \text{Đang trên chuyền}$$
   - Phía dưới là dải thông số cảm biến cập nhật mỗi 0.5 giây: **Nhiệt độ bồn (°C)**, **Áp suất chiết (bar)**, **Mực dung dịch (%)**, **Tốc độ động cơ (v/phút)** và **Công suất điện (kW)**.
2. **Thử nghiệm các kịch bản điều khiển & Ngừng máy đột xuất:**
   - **Tạm dừng / Tiếp tục:** Bấm **`TẠM DỪNG`** (máy chuyển sang `Tạm dừng`) $\rightarrow$ bấm **`TIẾP TỤC`** để chạy lại.
   - **Ngừng máy sự cố toàn chuyền:** Bấm **`MÔ PHỎNG KẸT CHAI`** $\rightarrow$ máy lập tức dừng ở trạng thái `Sự cố dừng máy`, mở bản ghi thời gian dừng và phát cảnh báo. Để chạy tiếp: bấm **`XÓA SỰ CỐ`** $\rightarrow$ bấm **`CHẠY CHUYỀN`**.
   - **Dừng khẩn cấp:** Bấm **`DỪNG KHẨN CẤP`**. Do có khóa liên động an toàn, bạn phải bấm **`ĐẶT LẠI`** trước để nhả chốt khẩn cấp rồi mới bấm **`CHẠY CHUYỀN`**.
   - **Gây lỗi cục bộ từng trạm (Xem hiệu ứng Tắc nghẽn / Chờ phôi bộ đệm):** Kéo xuống cuối trang `02 Giám sát & Mô phỏng 3D`, ở khung **`Mô phỏng sự cố / khôi phục từng trạm`**, chọn `Trạm 03 · Đóng nắp` và thao tác `Mô phỏng lỗi trạm` $\rightarrow$ các trạm phía sau cạn hàng chuyển sang **`Chờ phôi`**, các trạm phía trước đầy bộ đệm (8/8 chai) chuyển sang **`Đầy đệm (Chặn)`**. Chọn `Khôi phục lỗi trạm` để phục hồi trạm.

---

### Bước 5: Xem Cảnh báo vận hành, Nhật ký Dừng máy & Xu hướng (`04 Cảnh báo & Xu hướng`)
Chuyển sang mục **`04 Cảnh báo & Xu hướng`**:
- **Bảng quản lý cảnh báo vận hành:** Hiển thị mọi cảnh báo phát sinh kèm thời điểm và trạng thái vòng đời (`ĐANG CÓ LỖI / ĐÃ HẾT LỖI` tách biệt với `CHƯA XÁC NHẬN / ĐÃ XÁC NHẬN`). Nhập **Mã số cảnh báo** và **Ghi chú tiếp nhận xử lý** $\rightarrow$ bấm **`Xác nhận tiếp nhận`** để ghi nhận người trực ca đã tiếp nhận xử lý.
- **Đồ thị xu hướng tín hiệu đo lường:** Chọn khoảng thời gian (1 giờ – 7 ngày) và tín hiệu cần soi (`Tốc độ máy`, `Nhiệt độ bồn`, `Áp suất chiết`, `Công suất điện`, `Sản phẩm trên chuyền`). Đồ thị tự động phát hiện và ngắt nét tại các khoảng mất kết nối thay vì nối nội suy sai sự thật.
- **Bảng Nhật ký Dừng máy & Sự cố:** Tự động thống kê từng lần máy dừng, mã lỗi, nguyên nhân tiếng Việt và tổng thời lượng dừng (giây).

---

### Bước 6: Xem Hiệu suất OEE, 6 Tổn thất lớn, Kiểm soát thống kê, Xuất B2MML & Truy xuất Lô (`01`, `05`, `03`)
1. **Tại mục `01 Tổng quan`:**
   - Xem nhanh 3 ô chỉ số lớn (`Sản lượng đạt lần chạy hiện tại`, `Sản phẩm đang trên chuyền`, `Cảnh báo đang kích hoạt`), vòng tròn **Hiệu suất tổng hợp** và **Thanh tiến độ hoàn thành lệnh sản xuất (%)**.
2. **Tại mục `05 Phân tích & Truy xuất`:**
   - Xem **Bảng phân rã 6 Tổn thất lớn trong sản xuất** phân tích chi tiết thời gian tổn thất (Tổn thất thời gian sẵn sàng, Tổn thất tốc độ vận hành, Tổn thất chất lượng).
   - Trong danh sách lần chạy, **bấm trực tiếp vào mã lần chạy** (chữ màu cam có gạch chân) để mở **Hồ sơ chi tiết lần chạy**:
     - Xem thống kê kiểm soát chất lượng **($C_p, C_{pk}$, trung bình ml, giới hạn kiểm soát trên/dưới, cảnh báo lệch xu hướng)**.
     - Xem lịch sử lệnh điều khiển, lô vật tư phân bổ & tiêu hao, bút toán giao dịch kho.
     - Bấm nút **`Xuất hồ sơ chuẩn B2MML (JSON)`** ở góc phải hồ sơ để mở tài liệu trao đổi chuẩn quốc tế giữa các tầng quản lý.
   - Kéo xuống khung **Kiểm định Tính toàn vẹn Sổ nhật ký (Chuỗi băm SHA-256)** $\rightarrow$ bấm **`Kiểm tra tính toàn vẹn`** để kiểm chứng toàn bộ lịch sử thao tác không bị chỉnh sửa trái phép (`TOÀN VẸN TUYỆT ĐỐI`).
   - Khi đơn hàng chạy đủ số lượng (`Đã hoàn thành`), bảng **Truy xuất Phả hệ Lô sản xuất** ở cuối trang sẽ tự động xuất hiện lô vừa hoàn thành kèm hiệu suất trung bình.
3. **Truy vết thu hồi lô 2 chiều & Quy trình Đơn khách → Giao hàng (Mục `03 Điều hành & Kho vận`):**
   - Vào mục `03 Điều hành & Kho vận` $\rightarrow$ tab con **`Truy xuất lô`**, nhập mã lô nguyên liệu (ví dụ `OPENING-RM_CAP_28MM`) hoặc mã lô thành phẩm (`FG-<mã_lần_chạy>`) $\rightarrow$ bấm **`Truy xuất phả hệ lô`** để xem toàn bộ phả hệ từ nguyên liệu đầu vào $\rightarrow$ lệnh sản xuất $\rightarrow$ lô thành phẩm $\rightarrow$ khách hàng nhận hàng.
   - Bạn cũng có thể thử trọn quy trình tại các tab **`Đơn khách & Vật tư`** (tạo đơn đặt hàng khách, bấm `Tính vật tư`, bấm `Lập lệnh SX`) và **`Xuất giao hàng`** (sau khi duyệt `Đạt (Cho phép dùng)` cho lô thành phẩm `FG-...` ở tab `Kho & Chất lượng`).

---

### Bước 7: Xem Lịch trình điều độ, Vệ sinh đường ống & Mô phỏng Kịch bản (`06 Kịch bản & Lịch sản xuất`)
Chuyển sang mục **`06 Kịch bản & Lịch sản xuất`**:
- **Lịch trình điều độ sản xuất & Thời gian vệ sinh đường ống:** Tự động xếp lịch các lệnh sản xuất đang chờ, tự chèn thời gian súc rửa vệ sinh đường ống tùy theo trình tự đổi mặt hàng (ví dụ từ Trà xanh `PROD_TEA_450` quay về Nước khoáng `PROD_WATER_500` cần 45 phút `Vệ sinh hóa chất 3 bước`, trong khi đơn Nước tăng lực lon `PROD_ENERGY_330` tự động được gắn nhãn `Chặn (Khác dây chuyền)`).
- **Khung Đối chiếu Tiến độ & Phân tích Giả định:** Xem độ lệch Kế hoạch so với Thực tế, dự báo thời điểm hoàn thành, và nhập thử thời gian dừng sự cố giả lập (ví dụ `15` phút) $\rightarrow$ bấm **`TÍNH TOÁN PHƯƠNG ÁN BÙ TIẾN ĐỘ`** để hệ thống tính tốc độ cần tăng thêm và kết luận tính khả thi.

---

## 4. Hướng Dẫn Xem Các Phân Hệ Phụ Trợ (FUXA SCADA, Grafana, InfluxDB, Node-RED)

Ngoài giao diện điều hành trung tâm `:8050`, bạn có thể mở song song các phân hệ công nghiệp trong cùng kiến trúc (có sẵn đường dẫn ở cuối mục `07 Tài khoản & Hệ thống`):

1. **Màn hình FUXA Web SCADA HMI (`http://localhost:1881`):**
   - Mở lên sẽ thấy ngay màn hình **`BẢNG GIÁM SÁT SCADA HMI — DÂY CHUYỀN CHIẾT RÓT PET 01`** (cùng tông màu Trắng – Cam – Đen và đã Việt hóa 100%).
   - Khi chuyền đang chạy ở `:8050`, mở song song tab `:1881` sẽ thấy mực bồn `TK-101`, nhiệt độ, áp suất, tốc độ động cơ (`v/p`), đèn tháp trạng thái (`CHẠY / CHỜ / LỖI`), bộ đếm sản lượng (`ĐẠT / LỖI`) và đồ thị xu hướng thời gian thực nhảy số đồng bộ tức thời qua MQTT UNS.
   - Để xem cấu hình Tag MQTT & OPC UA bên trong FUXA: bấm biểu tượng sửa (góc trên bên trái thanh menu FUXA) $\rightarrow$ vào mục **Connections / Devices** sẽ thấy cả 2 kết nối `UNS_Mosquitto_Broker` và `OPCUA_Line1_PLC`.
2. **Bảng phân tích Grafana (`http://localhost:3000`):**
   - Đăng nhập bằng `admin` / `Admin123!`.
   - Mở menu bên trái $\rightarrow$ **Dashboards** $\rightarrow$ chọn **`Smart Factory SCADA & MES Dashboard`**.
   - Xem 4 đồng hồ Gauge OEE (`Overall OEE`, `Availability`, `Performance`, `Quality`) và 2 đồ thị lịch sử sản lượng & thông số chiết rót lấy trực tiếp từ InfluxDB.
3. **InfluxDB Historian (`http://localhost:8086`):**
   - Đăng nhập `admin` / `Admin12345678!` $\rightarrow$ vào mục **Data Explorer** $\rightarrow$ chọn bucket **`industrial_iot`** để truy vấn trực tiếp các chuỗi dữ liệu `telemetry`, `production`, `oee`.
4. **Node-RED (`http://localhost:1880`):**
   - Xem luồng kết nối MQTT Broker (`Industrial SCADA & MES Flow`) và mở tab Debug (biểu tượng con bọ góc phải) để quan sát dòng bản tin JSON thô chảy qua Unified Namespace.

---

## 5. Kiểm Thử Tự Động & Xử Lý Lỗi Thường Gặp

### 5.1. Chạy bộ 65 bài kiểm thử tự động (Unit, Integration & Recovery Tests)
Mở PowerShell tại thư mục dự án và chạy:
```powershell
# Chạy toàn bộ 65 bài kiểm thử (G1 -> G6):
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python -m unittest discover -s /workspace/mes_erp/tests -p "test_*.py" -v

# Chạy kiểm thử vòng lặp End-to-End HTTP <-> Mosquitto MQTT Broker:
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python /workspace/mes_erp/tests/test_mqtt_e2e.py
```

### 5.2. Xử lý các lỗi thường gặp trên Windows
1. **Docker Desktop báo lỗi `Virtual Machine Platform is not enabled`:**
   - Mở PowerShell với quyền **Run as administrator** và chạy:
     ```powershell
     Enable-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -All -NoRestart
     bcdedit /set hypervisorlaunchtype auto
     ```
   - **Restart** lại máy tính Windows để thay đổi có hiệu lực.
2. **Docker Desktop báo `WSL needs updating`:**
   - Mở PowerShell chạy `wsl --update`, chờ hoàn tất rồi bấm **Try Again** trên Docker Desktop.
3. **Di chuyển thư mục dự án sang vị trí khác trên ổ đĩa làm báo lỗi mount `mosquitto.conf`:**
   - Khi đổi đường dẫn thư mục chứa dự án, chạy lệnh xóa container cũ trước rồi bật lại:
     ```powershell
     docker compose down --remove-orphans
     .\start_all.bat
     ```
4. **Ổ `C:` bị đầy sau khi cài Docker Desktop:**
   - Mở **Docker Desktop** $\rightarrow$ **Settings (⚙️)** $\rightarrow$ **Resources** $\rightarrow$ tại mục **Disk image location**, bấm **Browse** chuyển sang thư mục trên ổ đĩa khác còn trống (ví dụ `D:\DockerData`) $\rightarrow$ bấm **Apply & restart**.

---

## 6. Danh Mục Tài Liệu Thiết Kế Kỹ Thuật (`docs/`)

- [`docs/BAO_CAO_TONG_KET_DE_TAI.md`](docs/BAO_CAO_TONG_KET_DE_TAI.md) — Báo cáo tổng kết đối chiếu yêu cầu đề tài, lược đồ CSDL và kịch bản trình diễn bảo vệ.
- [`docs/01_Kien_truc_Tong_the_ISA95_UNS.md`](docs/01_Kien_truc_Tong_the_ISA95_UNS.md) — Sơ đồ kiến trúc 5 tầng ISA-95, ma trận phân định trách nhiệm dữ liệu (SSoT) và cấu trúc kênh MQTT UNS.
- [`docs/02_Luong_Du_lieu_Hai_Chieu.md`](docs/02_Luong_Du_lieu_Hai_Chieu.md) — Đặc tả luồng dữ liệu hai chiều (Downstream Outbox/ACK & Upstream Inbox/Reconciliation).
- [`docs/03_Gia_lap_PLC_va_Truyen_thong_OPCUA.md`](docs/03_Gia_lap_PLC_va_Truyen_thong_OPCUA.md) — Mô hình vật lý 5 trạm nối tiếp, máy trạng thái PackML và cây địa chỉ OPC UA.
- [`docs/04_Cau_hinh_SCADA_FUXA_va_Historian.md`](docs/04_Cau_hinh_SCADA_FUXA_va_Historian.md) — Cấu hình FUXA SCADA HMI, InfluxDB v2 Historian và Grafana Provisioning.
- [`docs/05_He_thong_MES_ERP_va_Tinh_toan_OEE.md`](docs/05_He_thong_MES_ERP_va_Tinh_toan_OEE.md) — Nghiệp vụ quản lý lệnh sản xuất, khấu trừ kho BOM và công thức tính OEE.
- [`docs/06_Digital_Twin_va_Mo_phong_What_If.md`](docs/06_Digital_Twin_va_Mo_phong_What_If.md) — Đồng bộ trạng thái 3D Digital Twin và mô hình dự báo What-If.
- [`docs/07_Danh_gia_Rui_ro_Dong_bo_va_Mo_rong_Nha_May_So.md`](docs/07_Danh_gia_Rui_ro_Dong_bo_va_Mo_rong_Nha_May_So.md) — Phân tích FMEA định lượng rủi ro mất đồng bộ dữ liệu và kiến trúc mở rộng lên Nhà máy số quy mô lớn.
- [`docs/14_G6_ENTERPRISE_EXCELLENCE.md`](docs/14_G6_ENTERPRISE_EXCELLENCE.md) — Đặc tả nâng cao: PackML, SPC ($C_p, C_{pk}$), ISO 22400 Six Big Losses, APS CIP Matrix, B2MML V7.0 và chuỗi băm 21 CFR Part 11 SHA-256.
