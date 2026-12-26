# 02. Đặc Tả Luồng Dữ Liệu Hai Chiều (Bi-Directional Closed-Loop Data Flows)

> **Chuẩn đối chiếu:** ISA-95 Part 2/4 (B2MML V7.0), ISA-88 / PackML (TR88.00.02), Zero-Trust Industrial IoT (HMAC-SHA256)
> **Mã nguồn thực thi:** [`mes_erp/app.py`](../mes_erp/app.py), [`mes_erp/runtime.py`](../mes_erp/runtime.py), [`mes_erp/factory.py`](../mes_erp/factory.py), [`simulator/main.py`](../simulator/main.py), [`simulator/routing.py`](../simulator/routing.py)

---

## 1. Luồng Đi Xuống (Downstream): Lệnh Sản Xuất + Recipe + Transactional Outbox + 2-Phase ACK

Luồng đi xuống đảm bảo **không bao giờ mất lệnh** ngay cả khi Broker MQTT mất kết nối tạm thời và **không bao giờ nạp sai công thức** nhờ chữ ký số HMAC-SHA256 kèm kiểm tra 2 pha (Download $\rightarrow$ Verify $\rightarrow$ ACK).

### 1.1. Sơ Đồ Tuần Tự (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    actor OP as Operator / APS
    participant API as MES/ERP API (app.py)
    participant DB as SQLite WAL (19 Tables)
    participant OUT as Outbox Worker (runtime.py)
    participant UNS as MQTT Broker (Mosquitto)
    participant SIM as Edge Simulator (main.py)
    participant OPC as OPC UA Server (:4840)

    OP->>API: POST /api/orders/{id}/dispatch (X-API-Key, X-Operator-Role)
    API->>DB: Kiểm tra BOM Stock Reservation & Line Exclusivity
    API->>DB: Tạo production_executions (status=DISPATCHING)
    API->>DB: Ghi command_outbox (cmd_id, order_id, recipe, sig=HMAC-SHA256)
    API->>DB: Ghi factory_audit (SHA-256 Hash Chain: prev_hash -> entry_hash)
    API-->>OP: HTTP 200 OK (cmd_id, execution_id, status=DISPATCHING)

    OUT->>DB: Poll command_outbox (status IN PENDING, RETRY)
    OUT->>UNS: Publish spBv1.0/factory/cmd/line1 (QoS 1, HMAC signed)
    OUT->>DB: Update command_outbox (status=SENT)

    UNS->>SIM: Deliver Command JSON
    SIM->>SIM: Verify HMAC-SHA256 Signature & Check cmd_id Idempotency
    SIM->>SIM: Load Recipe (speed, temp, pressure, fill_ml, defect_prob)
    SIM->>OPC: Write ActiveOrderID, ActiveCommandID, Recipe Parameters
    SIM->>UNS: Publish spBv1.0/factory/ack/line1 (status=ACCEPTED, applied_recipe)

    UNS->>API: Subscribed ACK Handler (_on_mqtt_ack)
    API->>DB: Đối chiếu applied_recipe == expected_recipe
    API->>DB: Update command_outbox (status=ACKED)
    API->>DB: Update production_executions (status=RUNNING), production_orders (IN_PROGRESS)
```

### 1.2. Cấu Trúc Bản Tin Lệnh Sản Xuất (`spBv1.0/factory/cmd/line1`)

```json
{
  "cmd_id": "CMD-20261024-8F3A1B2C",
  "execution_id": 14,
  "order_id": "PO-2026-101",
  "action": "START",
  "product_code": "COLA-330",
  "quantity_planned": 500,
  "recipe": {
    "recipe_id": "RCP-COLA-330-V2",
    "version": 2,
    "setpoint_speed": 65.0,
    "setpoint_temp": 4.5,
    "fill_volume_ml": 330.0,
    "pressure_bar": 2.8,
    "defect_probability": 0.02
  },
  "issued_at": "2026-10-24T17:10:00Z",
  "sig": "9f8e7d6c5b4a3f2e1d0c9b8a7f6e5d4c3b2a1f0e9d8c7b6a5f4e3d2c1b0a9f8e"
}
```

### 1.3. Cấu Trúc Bản Tin Phản Hồi 2 Pha (`spBv1.0/factory/ack/line1`)

```json
{
  "cmd_id": "CMD-20261024-8F3A1B2C",
  "execution_id": 14,
  "order_id": "PO-2026-101",
  "status": "ACCEPTED",
  "applied_recipe": {
    "setpoint_speed": 65.0,
    "setpoint_temp": 4.5,
    "fill_volume_ml": 330.0,
    "pressure_bar": 2.8
  },
  "packml_state": "EXECUTE",
  "timestamp": "2026-10-24T17:10:01Z",
  "sig": "3a2b1c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b"
}
```

---

## 2. Luồng Đi Lên (Upstream): Telemetry 5 Trạm + SPC + Idempotent Inbox + Tự Động Đóng Lệnh

Luồng đi lên truyền tải trạng thái thời gian thực mỗi giây từ tầng PLC/Simulator lên MES/ERP và Historian, đồng thời bảo toàn định luật bảo toàn dòng chảy vật lý (Conservation of Flow) qua 5 trạm nối tiếp và kiểm soát thống kê quá trình (SPC).

### 2.1. Sơ Đồ Tuần Tự (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    participant SIM as Edge Simulator (routing.py)
    participant UNS as MQTT Broker (Mosquitto)
    participant NR as Node-RED / Bridge
    participant TSDB as InfluxDB v2 (:8086)
    participant API as MES/ERP Ingest (app.py)
    participant DB as SQLite WAL (19 Tables)

    loop Chu kỳ 1.0 giây (Discrete-Event Tick)
        SIM->>SIM: step_routing(): RINSE -> FILL -> CAP -> QC (SPC) -> PACKING
        SIM->>SIM: Tính PackML State (EXECUTE/HELD/SUSPENDED/STOPPED) & OEE
        SIM->>UNS: Publish spBv1.0/factory/ddATA/line1 (msg_id, journal_epoch, sig)
    end

    par Nhánh Historian (Time-Series)
        UNS->>NR: Subscribe spBv1.0/factory/ddATA/line1
        NR->>TSDB: Write Line Protocol (OEE, Temp, Pressure, SPC Fill/Torque)
    and Nhánh MES/ERP Transactional Ingest
        UNS->>API: Direct MQTT Subscriber / POST /api/scada/ingest
        API->>API: Verify HMAC-SHA256 & Check telemetry_inbox (msg_id)
        API->>API: Check journal_epoch & Stale Counter Guard
        API->>DB: Update production_executions & production_orders (good, defective)
        API->>DB: Sync machine_downtime (Auto-Open / Auto-Close on state transition)
        API->>DB: Evaluate ISA-18.2 Alarm Rules (HIGH_TEMP, LOW_OEE, HIGH_REJECT)
        opt Khi quantity_produced >= quantity_planned
            API->>DB: Auto-Complete Order (status=COMPLETED)
            API->>DB: Consume BOM Stock & Create Product Lot Genealogy (lot_genealogy)
            API->>UNS: Publish Command STOP_COMPLETED
        end
    end
```

### 2.2. Cấu Trúc Bản Tin Telemetry Chuẩn Công Nghiệp (`spBv1.0/factory/ddATA/line1`)

```json
{
  "msg_id": "TEL-1729789810-00412",
  "journal_epoch": 1729789000,
  "timestamp": "2026-10-24T17:10:10Z",
  "order_id": "PO-2026-101",
  "cmd_id": "CMD-20261024-8F3A1B2C",
  "machine_state": "RUNNING",
  "machine_state_code": 2,
  "packml_state": "EXECUTE",
  "packml_code": 6,
  "packml_category": "ACTING",
  "packml_mode": "PRODUCTION",
  "downtime_reason": "NONE",
  "BottlesProduced": 245,
  "BottlesDefective": 4,
  "MotorSpeed": 65.0,
  "Temperature": 4.52,
  "Pressure": 2.79,
  "FillVolume": 330.18,
  "CapTorque": 1.82,
  "OEE": 91.4,
  "Availability": 96.2,
  "Performance": 96.5,
  "Quality": 98.4,
  "stations": [
    {"id": "RINSE", "state": "RUNNING", "processed": 252, "rejected": 0, "wip": 1},
    {"id": "FILL", "state": "RUNNING", "processed": 250, "rejected": 0, "wip": 1},
    {"id": "CAP", "state": "RUNNING", "processed": 249, "rejected": 0, "wip": 0},
    {"id": "QC", "state": "RUNNING", "processed": 249, "rejected": 4, "wip": 0},
    {"id": "PACKING", "state": "RUNNING", "processed": 245, "rejected": 0, "wip": 0}
  ],
  "buffers": [1, 0, 0, 0],
  "spc_samples": [
    {"seq": 249, "fill_ml": 330.18, "torque_nm": 1.82, "rejected": false}
  ],
  "sig": "7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d"
}
```

---

## 3. Luồng Tự Phục Hồi Khi Mất Bản Tin ACK (Device-Truth Reconciliation)

Một điểm yếu kinh điển của các hệ thống tích hợp đơn giản là khi PLC đã nhận được lệnh và bắt đầu chạy, nhưng bản tin `ACK` bị rớt trên mạng khiến lệnh trên MES bị treo ở trạng thái `DISPATCHING` hoặc bị gửi lặp lại gây reset bộ đếm.

Trong hệ thống này ([`mes_erp/runtime.py`](../mes_erp/runtime.py)), hàm `reconcile_from_telemetry()` xử lý triệt để:
1. Nếu `command_outbox` đang ở trạng thái `SENT` (chưa nhận được `ACK`), nhưng gói tin Telemetry đi lên từ Simulator đã mang đúng `order_id` và `cmd_id` (hoặc khớp thông số `MotorSpeed` / `Temperature` của Recipe) và `machine_state == 'RUNNING'`:
2. Hệ thống lập tức thực hiện **Implicit Device-Truth Reconciliation**:
   - Chuyển `command_outbox.status` $\rightarrow$ `ACKED (IMPLICIT_TELEMETRY)`.
   - Chuyển `production_executions.status` $\rightarrow$ `RUNNING`.
   - Ghi nhận sự kiện tự đồng bộ vào sổ cái `factory_audit` kèm chữ ký băm SHA-256.

---

## 4. Chuẩn Giao Tiếp Liên Tầng ERP $\leftrightarrow$ MES Theo ISA-95 B2MML V7.0

Hệ thống cung cấp API chuẩn hóa [`GET /api/ops/executions/{eid}/b2mml`](../mes_erp/observability_api.py) (cài đặt tại [`b2mml_export()`](../mes_erp/observability.py)) xuất toàn bộ vòng đời thực thi ra tài liệu chuẩn **ISA-95.00.02 B2MML-V7.0** gồm 2 phần đối xứng:
- **`ProductionSchedule_Downstream` (`ProductionRequest`):** Chứa `HierarchyScope` (Enterprise $\rightarrow$ Site $\rightarrow$ Area $\rightarrow$ Line), `SegmentRequirement` (thông số Recipe), và `MaterialRequirement` (danh mục vật tư BOM dự kiến).
- **`ProductionPerformance_Upstream` (`ProductionResponse`):** Chứa `SegmentResponse` (`ActualStartTime`, `ActualEndTime`, `ActualData` gồm Good/Defective/OEE), `MaterialActual` (các lô nguyên vật liệu thực tế đã tiêu hao và lô thành phẩm `FG_PRODUCED` truy xuất ngược), cùng `AuditIntegrity.SHA256ChainTip` chứng thực tính toàn vẹn dữ liệu theo FDA 21 CFR Part 11.
