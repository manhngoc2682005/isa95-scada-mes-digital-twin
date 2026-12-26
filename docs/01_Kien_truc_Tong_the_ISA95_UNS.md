# KIẾN TRÚC TỔNG THỂ HỆ THỐNG (ISA-95, B2MML & UNIFIED NAMESPACE — G6 ENTERPRISE)

## 1. Bối cảnh & Triết lý Thiết kế Chuẩn Tập đoàn
Trong các nhà máy sản xuất hiện đại (như dây chuyền đồ uống tốc độ cao sử dụng **Siemens Opcenter / WinCC OA / SAP S/4HANA PP-PI** hoặc **Rockwell FactoryTalk**), bài toán tích hợp giữa tầng Tự động hóa (OT) và tầng Quản trị (IT) đòi hỏi **3 trụ cột kỹ thuật bắt buộc**:
1. **Ranh giới trách nhiệm rõ ràng (Separation of Ownership)** theo chuẩn **ISA-95 (IEC 62264)**.
2. **Không gian tên hợp nhất (Unified Namespace - UNS)** kết hợp xác thực mật mã **HMAC-SHA256** trên trục truyền thông sự kiện **MQTT**.
3. **Bảo toàn giao dịch nguyên tử (Transactional Integrity)** qua cơ chế **Transactional Outbox**, **Idempotent Inbox**, **Device Checkpoint Epoch** và **Giao thức Đối soát Bằng chứng (Evidence-based Reconciliation)**.

Hệ thống trong dự án này (phiên bản **G6 / v1.4+ Enterprise**) hiện thực hóa trọn vẹn cả 3 trụ cột trên cho một nhà máy chiết rót và đóng chai PET 5 công đoạn.

---

## 2. Sơ đồ Kiến trúc Đa Tầng & Luồng Tích hợp (ISA-95 Level 0 – Level 4)

```mermaid
flowchart TB
  subgraph L4["LEVEL 4: ERP & SUPPLY CHAIN (mes_erp/factory.py)"]
    SO["Đơn hàng khách (Customer Orders)"]
    MRP["Hoạch định vật tư (MRP + 10% Scrap Budget)"]
    WH["Quản lý Lô & Kho (Receipts / Lots / Shipments)"]
    B2MML["Hợp đồng B2MML V7.0 (Schedule ↓ / Performance ↑)"]
  end

  subgraph L3["LEVEL 3: MES / MOM CORE (mes_erp/production.py & observability.py)"]
    APS["Điều độ Hữu hạn APS & Ma trận CIP"]
    EXEC["Quản lý Thực thi (Execution & FIFO Lot Reservation)"]
    QMS["Kiểm soát Chất lượng (IQC / FQC / SPC X-bar Cp-Cpk)"]
    OEE["Động cơ OEE & ISO 22400 Six Big Losses"]
    AUDIT["Chuỗi băm Nhật ký Bất biến (21 CFR Part 11 SHA-256 Chain)"]
  end

  subgraph INTEG["TRANSACTIONAL INTEGRATION LAYER (mes_erp/integration.py & common/wire.py)"]
    OUTBOX[("SQLite Transactional Outbox\n(Retry 1/2/4/8s, TTL 30s)")]
    INBOX[("SQLite Idempotent Inbox\nUnique(epoch, execution_id, seq)")]
    RECON["Bộ Đối soát Thiết bị (Evidence Reconciliation)"]
  end

  subgraph BUS["UNIFIED NAMESPACE (Mosquitto MQTT Broker :1883)"]
    TOPIC["Topic Tree: enterprise/plant1/area1/line1/machine1/#\nKý xác thực HMAC-SHA256 trên toàn bộ gói điều khiển & trạng thái"]
  end

  subgraph L2["LEVEL 2: SCADA, HISTORIAN & 3D DIGITAL TWIN"]
    COCKPIT["Smart Factory Cockpit (:8050)\n7 Không gian Điều hành"]
    TWIN3D["3D WebGL Digital Twin\n(Phép chiếu thuần 37 vị trí WIP)"]
    FUXA["FUXA Web SCADA (:1881)\nGiám sát HMI"]
    HIST[("InfluxDB 2.7 (:8086) +\nSQLite Rolling Trend + Grafana (:3000)")]
  end

  subgraph L01["LEVEL 0-1: DETERMINISTIC PLC & 5-STATION PROCESS (simulator/)"]
    PACKML["Máy trạng thái ISA-88 / PackML\n(IDLE, STARTING, EXECUTE, HELD, ABORTED, SUSPENDED, COMPLETE)"]
    ROUTING["5 Trạm nối tiếp & 4 Buffer hữu hạn (PET-5ST-V1)\nINFEED → FILLING → CAPPING → QC → PACKING"]
    CHK[("Atomic Checkpoint & RNG Seed\n(simulator_checkpoint.json + fsync)")]
    OPC["OPC UA Server (:4841)\nRead-Only Telemetry Gateway"]
  end

  SO --> MRP --> WH
  SO --> APS --> EXEC
  EXEC <--> QMS
  EXEC --> OEE
  EXEC --> B2MML
  WH --> AUDIT
  QMS --> AUDIT
  EXEC <--> OUTBOX
  INBOX --> EXEC
  OUTBOX <-->|"Signed Command / Query"| TOPIC
  TOPIC <-->|"Signed ACK / Status / Reconciliation"| INBOX
  RECON <--> OUTBOX
  TOPIC <--> L01
  PACKML <--> ROUTING
  ROUTING <--> CHK
  L01 --> OPC --> FUXA
  TOPIC --> HIST
  L3 <--> COCKPIT
  COCKPIT <--> TWIN3D
```

---

## 3. Phân định Trách nhiệm & Quyền Sở hữu Dữ liệu (Data Ownership Matrix)

Một hệ thống công nghiệp chuẩn tập đoàn không cho phép các phân hệ ghi đè dữ liệu của nhau tùy tiện. Mỗi thực thể dữ liệu chỉ có **duy nhất một Nguồn sự thật (Single Source of Truth - SSOT)**:

| Tầng ISA-95 | Phân hệ & File Mã nguồn | Dữ liệu Sở hữu Độc quyền (Master / Authoritative Data) | Trách nhiệm Nghiệp vụ Cốt lõi |
| :--- | :--- | :--- | :--- |
| **Level 4 (ERP)** | [factory.py](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/factory.py)<br>[factory_api.py](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/factory_api.py) | `products`, `bom_items`, `customer_orders`, `receipts`, `material_lots`, `shipments`, `stock_movements` | Nhận đơn khách hàng (SO); tính nhu cầu vật tư MRP (kèm 10% ngân sách phế phẩm); nhập kho nguyên liệu theo lô; xuất hàng thành phẩm (Shipment) và khóa xuất hàng nếu lô nguyên liệu bị thu hồi. |
| **Level 3 (MES/MOM)** | [production.py](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/production.py)<br>[observability.py](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/observability.py)<br>[security.py](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/security.py) | `production_orders`, `executions`, `reservations`, `material_allocations`, `shift_sessions`, `changeovers`, `maintenance_jobs`, `quality_decisions`, `factory_audit` | Điều độ năng lực hữu hạn (APS & CIP Matrix); kiểm tra điều kiện sẵn sàng của chuyền (Ca mở + Đúng SKU Setup + Không có phiếu bảo trì mở + Đủ lô `RELEASED`); phân bổ lô FIFO; tính OEE, 6 tổn thất lớn (ISO 22400), SPC ($C_p, C_{pk}$); bảo vệ chuỗi băm nhật ký 21 CFR Part 11. |
| **Lớp Tích hợp (Integration Bus)** | [integration.py](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/integration.py)<br>[wire.py](file:///d:/project/SCADA%20+%20MES+ERP/common/wire.py) | `commands`, `outbox`, `inbox_snapshots`, `reconciliation_requests`, `integration_events` | Đảm bảo gửi lệnh bền vững (Outbox retry); xác thực chữ ký HMAC-SHA256; lọc bỏ bản tin trùng hoặc lùi sequence (Idempotent Inbox); đối soát bằng chứng khi mất gói ACK. |
| **Level 2 (SCADA / Historian / Twin)** | [observability.py](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/observability.py)<br>[cockpit.js](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/static/cockpit.js)<br>[twin_state.js](file:///d:/project/SCADA%20+%20MES+ERP/mes_erp/static/twin_state.js) | `operator_alarms`, `trend_samples`, InfluxDB bucket `industrial_iot` | Giám sát trạng thái thời gian thực; quản lý vòng đời cảnh báo (Raised / Cleared tách biệt với Acknowledged); vẽ đồ thị xu hướng có phát hiện khoảng đứt kết nối (Gap Detection); đồng bộ mô hình 3D từ WIP thực tế. |
| **Level 0–1 (PLC / Process)** | [plc_simulator.py](file:///d:/project/SCADA%20+%20MES+ERP/simulator/plc_simulator.py)<br>[process.py](file:///d:/project/SCADA%20+%20MES+ERP/simulator/process.py)<br>[routing.py](file:///d:/project/SCADA%20+%20MES+ERP/simulator/routing.py) | `simulator_checkpoint.json` (`journal_epoch`, `command_highwater`, `sequence`, `stations`, `buffers`, `spc_samples`) | Mô phỏng vật lý tất định (deterministic step $\le 50\text{ ms}$) qua 5 trạm và 4 buffer; thực thi liên động an toàn (E-Stop latch); lưu checkpoint bền vững trước khi phát bản tin; cung cấp OPC UA Server Read-Only. |

---

## 4. Cấu trúc Không gian Tên Hợp nhất (Unified Namespace - UNS) & Bảo mật Đường truyền

Toàn bộ thông điệp MQTT tuân theo phân cấp ISA-95:
$$\text{enterprise} / \text{plant1} / \text{area1} / \text{line1} / \text{machine1} / \langle \text{channel} \rangle$$

| Kênh (Channel) | Chiều | QoS / Retain | Bảo mật HMAC | Chức năng & Hợp đồng dữ liệu |
| :--- | :---: | :---: | :---: | :--- |
| `/control` | MES $\rightarrow$ PLC | QoS 1, Retain=False | **Có (`_signature`)** | Gửi lệnh `DISPATCH`, `START`, `PAUSE`, `RESUME`, `STOP`, `RESET`, `E_STOP`, `INJECT_STATION_FAULT`, `CLEAR_STATION_FAULT` kèm `command_id`, `expected_epoch`, `command_sequence`, `expires_at`. |
| `/ack` | PLC $\rightarrow$ MES | QoS 1, Retain=False | **Có (`_signature`)** | Phản hồi kết quả xử lý lệnh tại thiết bị: `ACKNOWLEDGED` hoặc `REJECTED` kèm `reason` và `journal_epoch`. |
| `/status` | PLC $\rightarrow$ MES | QoS 1, Retain=True | **Có (`_signature`)** | Snapshot toàn diện của dây chuyền (chu kỳ 500ms & ngay sau mỗi lệnh): trạng thái PackML, bộ đếm `good_count`, `scrap_count`, `started_units`, `wip_count`, 4 `buffers`, 5 `stations`, mẫu `spc_samples` và thời gian tích lũy. |
| `/query` | MES $\rightarrow$ PLC | QoS 1, Retain=False | **Có (`_signature`)** | Truy vấn nhật ký thiết bị khi lệnh rơi vào trạng thái `UNKNOWN` (quá hạn 30s chưa nhận được ACK). |
| `/reconciliation` | PLC $\rightarrow$ MES | QoS 1, Retain=False | **Có (`_signature`)** | Trả về bằng chứng thực thi từ bộ nhớ bền vững của PLC (`result` đã lưu hoặc cờ `absent=True`). |
| `/telemetry` | PLC $\rightarrow$ SCADA | QoS 0, Retain=False | Không | Phát thông số cảm biến tần suất cao (Nhiệt độ, Áp suất, Mức bồn, Độ rung, Công suất kW) cho HMI. |
| `/availability` | PLC $\rightarrow$ UNS | QoS 1, Retain=True | Không | Thông điệp Last Will & Testament (LWT): tự động báo `{"online": false}` khi mất kết nối TCP. |
| `/oee` | MES $\rightarrow$ UNS | QoS 0, Retain=False | Không | Xuất bản chỉ số OEE đã tính toán từ MES cho các bảng hiển thị phụ trợ. |
