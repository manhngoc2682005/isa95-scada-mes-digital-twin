# BÁO CÁO TỔNG KẾT ĐỀ TÀI
## Thiết Kế & Hiện Thực Hóa Hệ Thống Tích Hợp SCADA Với MES/ERP Giả Lập Theo Chuẩn Công Nghiệp Quốc Tế (ISA-95 / PackML / ISO 22400 / B2MML / 21 CFR Part 11)

---

## 1. Đối Chiếu Mức Độ Đáp Ứng Yêu Cầu Đề Tài & Các Điểm Vượt Kỳ Vọng

| Yêu Cầu Đề Bài | Giải Pháp Đã Hiện Thực Hóa Trong Dự Án | Điểm Vượt Kỳ Vọng (Enterprise Excellence G1–G6) | Tài Liệu & Mã Nguồn Đối Chiếu |
| :--- | :--- | :--- | :--- |
| **1. Xác định dữ liệu trao đổi (Lệnh SX, Recipe, Sản lượng, Thời gian dừng, Trạng thái đơn hàng)** | Định nghĩa đầy đủ từ điển dữ liệu 2 chiều, trạng thái vòng đời đơn hàng (`PLANNED` $\rightarrow$ `DISPATCHING` $\rightarrow$ `IN_PROGRESS` $\rightarrow$ `PAUSED` $\rightarrow$ `COMPLETED`), Recipe có quản lý phiên bản, Downtime tự động mở/đóng theo trạng thái máy. | Bổ sung **ISA-88 PackML State Model** (`EXECUTE`, `HELD`, `SUSPENDED`), dữ liệu **5 trạm vật lý nối tiếp** (`RINSE` $\rightarrow$ `FILL` $\rightarrow$ `CAP` $\rightarrow$ `QC` $\rightarrow$ `PACKING`), dữ liệu kiểm soát thống kê **SPC ($C_p, C_{pk}$)** và xuất chuẩn **ISA-95 B2MML V7.0**. | [`docs/02_Luong_Du_lieu_Hai_Chieu.md`](02_Luong_Du_lieu_Hai_Chieu.md) <br> [`mes_erp/factory.py`](../mes_erp/factory.py) <br> [`simulator/routing.py`](../simulator/routing.py) |
| **2. Thiết kế kiến trúc tích hợp qua Database, OPC UA, API hoặc cơ chế trung gian** | Kết hợp đa giao thức chuẩn công nghiệp: **OPC UA Server** (`:4840`), **MQTT Unified Namespace** (`:1883`), **RESTful API** (`:8050`), **Node-RED Bridge** (`:1880`), **SQLite WAL** (19 bảng) & **InfluxDB v2** (`:8086`). | Chữ ký số **HMAC-SHA256** trên toàn bộ gói tin MQTT UNS (`cmd`, `ack`, `ddATA`), phân quyền **RBAC 4 cấp** (`VIEWER`, `OPERATOR`, `SUPERVISOR`, `ADMIN`), kiến trúc **Dual-Path Ingestion** chống điểm nghẽn đơn. | [`docs/01_Kien_truc_Tong_the_ISA95_UNS.md`](01_Kien_truc_Tong_the_ISA95_UNS.md) <br> [`mes_erp/app.py`](../mes_erp/app.py) <br> [`mes_erp/runtime.py`](../mes_erp/runtime.py) |
| **3. Xây dựng Dashboard hiển thị Kế hoạch – Thực tế, Tiến độ đơn hàng và Truy xuất lô** | Web Cockpit 8 phân hệ tại `:8050` + FUXA Web SCADA `:1881` + Grafana `:3000`: biểu đồ Plan vs Actual, tiến độ đơn hàng thời gian thực, S-Curve, và cây phả hệ truy xuất lô 2 chiều. | Tích hợp **Digital Twin 5 trạm**, **SPC Control Summary ($C_p, C_{pk}$, Nelson Rule)**, **ISO 22400 Six Big Losses Waterfall**, **APS Finite Schedule & CIP Matrix**, và **21 CFR Part 11 SHA-256 Chain Verification**. | [`mes_erp/static/cockpit.js`](../mes_erp/static/cockpit.js) <br> [`mes_erp/observability.py`](../mes_erp/observability.py) |
| **4. Mô phỏng thay đổi lệnh, ngừng máy đột xuất và cập nhật trạng thái lên hệ quản lý** | Hỗ trợ đầy đủ: Đổi lệnh nóng (Changeover), Tạm dừng/Tiếp tục (Pause/Resume), Bơm lỗi dừng máy đột xuất (Fault Injection), Cảnh báo ISA-18.2 (Active/ACK/Cleared). | Tự động tính toán thời gian súc rửa đường ống **CIP phụ thuộc trình tự chuyển đổi SKU**, tự động tạo/đóng bản ghi Downtime và đồng bộ tức thời lên OEE & Six Big Losses. | [`docs/06_Kich_ban_Mo_phong_va_Kiem_thu.md`](06_Kich_ban_Mo_phong_va_Kiem_thu.md) <br> [`simulator/process.py`](../simulator/process.py) |
| **5. Sơ đồ dữ liệu và trách nhiệm của từng lớp hệ thống rõ ràng** | Phân định ranh giới **Single Source of Truth (SSoT)** nghiêm ngặt theo 5 tầng ISA-95 (L0–L4) và sơ đồ thực thể liên kết (ERD) 19 bảng. | Không có hiện tượng "Split-Brain": PLC/Simulator giữ quyền quyết định vật lý (`Device-Truth`), MES giữ quyền quyết định công thức/truy xuất lô, ERP giữ kế hoạch & tồn kho. | [`docs/01_Kien_truc_Tong_the_ISA95_UNS.md`](01_Kien_truc_Tong_the_ISA95_UNS.md) <br> [`docs/03_Thiet_ke_CSDL_va_Luu_tru.md`](03_Thiet_ke_CSDL_va_Luu_tru.md) |
| **6. Đánh giá rủi ro không đồng bộ dữ liệu và biện pháp giảm thiểu** | Phân tích FMEA định lượng (RPN trước & sau) cho 7 nhóm rủi ro mất đồng bộ điển hình giữa SCADA và MES/ERP. | **Cài đặt trực tiếp vào code**: Transactional Outbox, 2-Phase ACK, Device-Truth Reconciliation, Idempotent Inbox, Edge Checkpoint + Journal Epoch Guard, và SHA-256 Audit Chain. | [`docs/07_Danh_gia_Rui_ro_Dong_bo_va_Mo_rong_Nha_May_So.md`](07_Danh_gia_Rui_ro_Dong_bo_va_Mo_rong_Nha_May_So.md) |
| **7. Nêu điều kiện để mở rộng mô hình thành Nhà máy số quy mô lớn** | Xây dựng kiến trúc mở rộng từ 1 dây chuyền lên Đa nhà máy (50+ Lines, 100.000+ Tags) với EMQX Cluster, Kafka, PostgreSQL HA/Citus, K3s Edge và IEC 62443 IDMZ. | Sẵn sàng xuất dữ liệu liên tầng chuẩn **ISA-95 B2MML V7.0** (`/api/ops/executions/{eid}/b2mml`) để tích hợp trực tiếp với SAP S/4HANA hoặc Oracle ERP. | [`docs/07_Danh_gia_Rui_ro_Dong_bo_va_Mo_rong_Nha_May_So.md`](07_Danh_gia_Rui_ro_Dong_bo_va_Mo_rong_Nha_May_So.md) <br> [`docs/14_G6_ENTERPRISE_EXCELLENCE.md`](14_G6_ENTERPRISE_EXCELLENCE.md) |

---

## 2. Sơ Đồ Kiến Trúc Dữ Liệu 19 Bảng (Enterprise MES/ERP Relational Schema)

```mermaid
erDiagram
    production_orders ||--o{ production_executions : "dispatches"
    production_orders ||--o{ production_logs : "records_telemetry"
    production_orders ||--o{ machine_downtime : "tracks_stops"
    production_orders ||--o{ product_lots : "produces_fg_lot"
    production_orders ||--o{ command_outbox : "queues_commands"
    recipes ||--o{ recipe_versions : "versions"
    production_executions }o--|| recipe_versions : "applies_frozen_recipe"
    production_executions ||--o{ execution_Telemetry_snapshots : "captures_stations"
    production_executions ||--o{ shift_handovers : "summarizes_shift"
    product_lots ||--o{ lot_genealogy : "traces_bom_inputs"
    raw_material_lots ||--o{ lot_genealogy : "consumed_in"
    inventory_items ||--o{ bom_items : "defines_bom"
    inventory_items ||--o{ stock_reservations : "reserves_for_order"
    inventory_items ||--o{ stock_movements : "ledgers_io"
    alarm_rules ||--o{ alarm_events : "triggers_isa18_2"
```

### Danh Mục 19 Bảng CSDL SQLite WAL (`industrial_mes_erp.db`)
1. **Nhóm Kế hoạch & Công thức (Level 4/3):** `production_orders`, `recipes`, `recipe_versions`, `shifts`, `shift_handovers`.
2. **Nhóm Thực thi & Đồng bộ Tin cậy (Level 3 $\leftrightarrow$ Level 2):** `production_executions`, `command_outbox`, `telemetry_inbox`, `production_logs`, `execution_telemetry_snapshots`, `runtime_state`.
3. **Nhóm Vật tư, Tồn kho & Phả hệ Lô (Genealogy & BOM):** `inventory_items`, `bom_items`, `raw_material_lots`, `product_lots`, `lot_genealogy`, `stock_reservations`, `stock_movements`.
4. **Nhóm Giám sát Dừng máy, Cảnh báo & Pháp lý (Observability & Compliance):** `machine_downtime`, `alarm_rules`, `alarm_events`, `factory_audit` (chuỗi băm mật mã SHA-256).

---

## 3. Kết Quả Kiểm Thử Tự Động Toàn Diện (Verification Evidence)

Hệ thống được bảo chứng bằng bộ kiểm thử tự động đa tầng (100% PASS):
1. **Unit & Integration Test Suite (`unittest`):** **65 / 65 bài kiểm thử PASS** bao phủ toàn bộ G1 (Discrete-Event 5-station routing & conservation of flow), G2 (Outbox, 2-Phase ACK, Idempotent Inbox, Counter Reset Guard, HMAC), G3 (BOM reservation, Lot Genealogy, RBAC, Line Exclusivity), G4/G5 (ISA-18.2 Alarms, Analytics, Cockpit Twin State) và G6 (SHA-256 Audit Chain Tamper Detection, APS Finite Schedule + CIP Matrix, ISA-95 B2MML V7.0 Export, SPC $C_p/C_{pk}$, ISO 22400 Six Big Losses).
2. **Frontend Digital Twin State Test (`node mes_erp/tests/test_twin_state.cjs`):** Kiểm chứng máy trạng thái giao diện Cockpit đồng bộ chính xác với backend.
3. **End-to-End HTTP $\leftrightarrow$ MQTT Broker Loop (`mes_erp/tests/test_mqtt_e2e.py`):** Kiểm chứng vòng lặp khép kín thực tế qua Mosquitto Broker.

---

## 4. Kịch Bản Trình Diễn Bảo Vệ Đồ Án (5 Phút Live Demo Đỉnh Cao)

1. **Bước 1 — Khởi chạy & Kiểm tra Sức khỏe Hệ thống (`http://localhost:8050`):**
   - Mở giao diện **Industrial MES/ERP & Digital Twin Cockpit** tại `http://localhost:8050`.
   - Quan sát thanh trạng thái hiển thị đầy đủ: trạng thái máy vật lý, chuẩn **PackML State (`EXECUTE` / `IDLE`)**, chỉ số OEE ($A \times P \times Q$), trạng thái kết nối MQTT UNS và huy hiệu **21 CFR Part 11 Audit Chain**.
2. **Bước 2 — Lập lịch Hữu hạn APS & Phát lệnh Sản xuất (Downstream Flow):**
   - Chuyển sang tab **Scenario / APS**, trình chiếu bảng **APS Finite Capacity Schedule & CIP Changeover Matrix** (hệ thống tự động tính thời gian súc rửa đường ống CIP 10–45 phút khi đổi giữa `COLA-330`, `ORANGE-500`, `WATER-500`).
   - Nhấn **Dispatch** một lệnh sản xuất: chỉ rõ lệnh đi vào `command_outbox`, ký số **HMAC-SHA256**, bắn xuống MQTT `spBv1.0/factory/cmd/line1`, Simulator kiểm tra chữ ký, nạp Recipe và trả về `spBv1.0/factory/ack/line1` để chuyển lệnh sang `IN_PROGRESS`.
3. **Bước 3 — Giám sát Digital Twin 5 Trạm & SPC Thời gian thực (Upstream Flow):**
   - Tại tab **Overview / Digital Twin**, quan sát chai di chuyển qua 5 trạm (`RINSE` $\rightarrow$ `FILL` $\rightarrow$ `CAP` $\rightarrow$ `QC` $\rightarrow$ `PACKING`) và các bộ đệm (`B1`–`B4`) bảo toàn tổng số lượng tuyệt đối.
   - Mở chi tiết thực thi (**Execution Detail**), trình chiếu bảng **Real-time SPC ($C_p, C_{pk}$, Nelson Rule)** của thể tích chiết rót (`ml`) và lực siết nắp (`N·m`), cùng nút xuất hồ sơ chuẩn quốc tế **ISA-95 B2MML V7.0 JSON**.
4. **Bước 4 — Mô phỏng Sự cố Đột xuất (Fault Injection), Cảnh báo ISA-18.2 & Six Big Losses:**
   - Nhấn nút **Inject Fault (Jam / Overtemp)** hoặc **Pause**: quan sát trạng thái PackML chuyển tức thì sang `HELD` / `SUSPENDED`, bản ghi `machine_downtime` tự động mở, cảnh báo **ISA-18.2** kích hoạt.
   - Thực hiện **Acknowledge Alarm** và **Resume**: mở tab **Analytics** để trình chiếu bảng phân rã **ISO 22400 / TPM Six Big Losses Waterfall (`L1`–`L6`)** và xác nhận chuỗi băm mật mã **SHA-256 Audit Chain (`VALID: TRUE`)**.
5. **Bước 5 — Truy xuất Phả hệ Lô 2 Chiều (Forward & Backward Lot Genealogy):**
   - Mở tab **Genealogy & Inventory**, chọn một lô thành phẩm (`FG-...`) hoặc lô nguyên liệu (`RM-...`) để hiển thị cây phả hệ truy vết ngược về từng lô vỏ chai, nắp, si-rô đã tiêu hao và lệnh sản xuất tương ứng.
