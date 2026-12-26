# 07. Đánh Giá Rủi Ro Đồng Bộ Dữ Liệu (FMEA) & Lộ Trình Mở Rộng Nhà Máy Số

> **Chuẩn đối chiếu:** IEC 60812 (FMEA), ISA-95, IEC 62443-3-3, FDA 21 CFR Part 11
> **Mã nguồn kiểm chứng:** [`mes_erp/runtime.py`](../mes_erp/runtime.py), [`mes_erp/factory.py`](../mes_erp/factory.py), [`simulator/persistence.py`](../simulator/persistence.py), [`mes_erp/tests/test_g2_reliability.py`](../mes_erp/tests/test_g2_reliability.py), [`mes_erp/tests/test_g4_ops.py`](../mes_erp/tests/test_g4_ops.py)

---

## Phần I: Phân Tích Rủi Ro Bất Đồng Bộ Dữ Liệu (FMEA) & Cơ Chế Giảm Thiểu Đã Hiện Thực Hóa Trong Code

Trong tích hợp SCADA $\leftrightarrow$ MES/ERP, mạng công nghiệp bị phân mảnh (network partition), khởi động lại container/PLC, hoặc gửi trùng gói tin QoS 1 là các sự cố tất yếu. Thay vì chỉ nêu lý thuyết, hệ thống đã **cài đặt trực tiếp 7 cơ chế phòng vệ cấp Enterprise vào mã nguồn** và kiểm chứng tự động qua bộ test.

### Bảng FMEA Định Lượng (Risk Priority Number - RPN Trước & Sau Khi Áp Dụng)

| Mã Rủi Ro | Hiện Tượng Lỗi (Failure Mode) | Hậu Quả Nếu Không Xử Lý | RPN Trước ($S \times O \times D$) | Cơ Chế Giảm Thiểu Trong Codebase | File & Test Kiểm Chứng | RPN Sau |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: |
| **RISK-01** | **Mất lệnh sản xuất khi MQTT Broker đứt kết nối** | MES báo đã phát lệnh nhưng PLC không chạy; lệch trạng thái giữa kế hoạch và dây chuyền. | $9 \times 6 \times 7 = \mathbf{378}$ | **Transactional Outbox Pattern** (`command_outbox`) + Exponential Backoff Worker + **2-Phase ACK** (`spBv1.0/factory/ack/line1`). | [`mes_erp/runtime.py`](../mes_erp/runtime.py) <br> [`test_g2_reliability.py`](../mes_erp/tests/test_g2_reliability.py) | **18** |
| **RISK-02** | **Mất gói tin ACK dù PLC đã nhận lệnh và đang chạy** | MES gửi lại lệnh gây reset chu kỳ hoặc treo trạng thái `DISPATCHING`. | $8 \times 5 \times 7 = \mathbf{280}$ | **Device-Truth Reconciliation**: Tự động đối chiếu `cmd_id` & Recipe trên dòng Telemetry đi lên để xác nhận ngầm (`IMPLICIT_TELEMETRY`). | [`mes_erp/runtime.py`](../mes_erp/runtime.py) <br> [`test_g2_reliability.py`](../mes_erp/tests/test_g2_reliability.py) | **16** |
| **RISK-03** | **Gói tin Telemetry bị gửi lặp (MQTT QoS 1 Duplicate / HTTP Retry)** | Cộng dồn trùng sản lượng hoặc tạo nhiều bản ghi Downtime/Lot giả. | $8 \times 7 \times 6 = \mathbf{336}$ | **Idempotent Telemetry Inbox** (`telemetry_inbox` khóa chính `msg_id`) loại bỏ 100% gói tin trùng lặp trước khi xử lý nghiệp vụ. | [`mes_erp/runtime.py`](../mes_erp/runtime.py) <br> [`test_g2_reliability.py`](../mes_erp/tests/test_g2_reliability.py) | **14** |
| **RISK-04** | **Simulator/PLC khởi động lại làm bộ đếm quay về 0 (Counter Reset)** | Sản lượng trên MES bị ghi đè lùi về 0 hoặc bị âm delta. | $9 \times 5 \times 6 = \mathbf{270}$ | **Edge Checkpoint Persistence** (`simulator_state.json`) + **Journal Epoch & Stale Counter Guard** trên MES từ chối bộ đếm lùi cùng epoch. | [`simulator/persistence.py`](../simulator/persistence.py) <br> [`mes_erp/runtime.py`](../mes_erp/runtime.py) | **18** |
| **RISK-05** | **Hai Operator phát lệnh đồng thời hoặc nạp Recipe sai cấu hình** | Hai lệnh chạy chồng chéo trên 1 dây chuyền; chạy sai tốc độ/nhiệt độ chuẩn của SKU. | $9 \times 4 \times 6 = \mathbf{216}$ | **Line Exclusivity Lock** + **Recipe Governance Versioning** + **BOM Reservation Pre-check** trước khi cho phép Dispatch. | [`mes_erp/factory.py`](../mes_erp/factory.py) <br> [`test_g3_factory.py`](../mes_erp/tests/test_g3_factory.py) | **12** |
| **RISK-06** | **Giả mạo gói tin điều khiển hoặc Telemetry trên MQTT UNS** | Kẻ tấn công bơm lệnh `STOP` hoặc sửa số liệu sản lượng/nhiệt độ trên Broker. | $10 \times 4 \times 8 = \mathbf{320}$ | **HMAC-SHA256 Payload Signing** (`sig`) trên mọi gói tin `cmd`, `ack`, `ddATA` + **RBAC Middleware** (`VIEWER`, `OPERATOR`, `SUPERVISOR`, `ADMIN`). | [`mes_erp/runtime.py`](../mes_erp/runtime.py) <br> [`simulator/main.py`](../simulator/main.py) | **20** |
| **RISK-07** | **Sửa đổi trái phép lịch sử vận hành / Audit Log trong CSDL** | Mất khả năng truy vết pháp lý khi xảy ra sự cố chất lượng lô hàng (Recall). | $9 \times 3 \times 8 = \mathbf{216}$ | **FDA 21 CFR Part 11 Tamper-Evident SHA-256 Hash Chain** (`prev_hash` $\rightarrow$ `entry_hash`) + API kiểm định `/api/ops/audit-verify`. | [`mes_erp/factory.py`](../mes_erp/factory.py) <br> [`test_g4_ops.py`](../mes_erp/tests/test_g4_ops.py) | **9** |

---

## Phần II: Điều Kiện & Kiến Trúc Mở Rộng Thành Nhà Máy Số Quy Mô Lớn (Enterprise Digital Factory Scale-Up)

Khi chuyển từ mô hình 1 dây chuyền chiết rót sang **Nhà máy số đa dây chuyền / đa nhà máy (Multi-Site, 50+ Lines, 100.000+ Tags)** như tại các tập đoàn FMCG/Dược phẩm hàng đầu (Nestlé, Unilever, Coca-Cola, Siemens), kiến trúc hiện tại đã được thiết kế sẵn theo mô hình **ISA-95 + Unified Namespace (UNS)** nên không cần đập đi xây lại mà mở rộng theo 5 trụ cột định lượng sau:

### 1. Sơ Đồ Kiến Trúc Mở Rộng Đa Nhà Máy (Enterprise Multi-Site UNS Architecture)

```mermaid
flowchart TB
    subgraph CLOUD["Enterprise Cloud / Data Center (Level 4 & Cross-Site Analytics)"]
        ERP_SAP["SAP S/4HANA / Oracle ERP<br/>(B2MML V7.0 API Gateway)"]
        EMQX_ENT["Enterprise MQTT Cluster (EMQX / HiveMQ)<br/>spBv1.0/{enterprise}/{site}/{area}/{line}"]
        KAFKA["Apache Kafka / Redpanda<br/>(High-Throughput Event Streaming)"]
        TIMESCALE["TimescaleDB / InfluxDB Clustered<br/>(Long-Term Historian & AI Training)"]
    end

    subgraph SITE_A["Nhà Máy A - Bắc Ninh (Site Edge Cluster - K3s High Availability)"]
        EDGE_BROKER_A["Local MQTT Broker Bridge<br/>(Store-and-Forward Buffer)"]
        MES_CLUSTER_A["MES Microservices + PostgreSQL HA<br/>(Outbox/Inbox + 21 CFR Part 11)"]
        PLC_A1["Line 1: Bottling (OPC UA / S7)"]
        PLC_A2["Line 2: Canning (OPC UA / EtherNet-IP)"]
    end

    subgraph SITE_B["Nhà Máy B - Bình Dương (Site Edge Cluster - K3s High Availability)"]
        EDGE_BROKER_B["Local MQTT Broker Bridge<br/>(Store-and-Forward Buffer)"]
        MES_CLUSTER_B["MES Microservices + PostgreSQL HA<br/>(Outbox/Inbox + 21 CFR Part 11)"]
        PLC_B1["Line 1: Aseptic Cartons"]
    end

    PLC_A1 <--> EDGE_BROKER_A
    PLC_A2 <--> EDGE_BROKER_A
    EDGE_BROKER_A <--> MES_CLUSTER_A
    EDGE_BROKER_A <==>|MQTT Bridge TLS 1.3| EMQX_ENT

    PLC_B1 <--> EDGE_BROKER_B
    EDGE_BROKER_B <--> MES_CLUSTER_B
    EDGE_BROKER_B <==>|MQTT Bridge TLS 1.3| EMQX_ENT

    EMQX_ENT --> KAFKA --> TIMESCALE
    ERP_SAP <==>|ISA-95 B2MML V7.0 JSON/XML| MES_CLUSTER_A
    ERP_SAP <==>|ISA-95 B2MML V7.0 JSON/XML| MES_CLUSTER_B
```

### 2. Ma Trận Chuyển Đổi Công Nghệ Theo Quy Mô (Scale-Up Sizing Matrix)

| Thành Phần Kiến Trúc | Quy Mô Hiện Tại (1–3 Dây Chuyền / Lab-Pilot) | Quy Mô Nhà Máy Đơn (10–25 Dây Chuyền, ~25.000 Tags) | Quy Mô Tập Đoàn Đa Nhà Máy (50+ Dây Chuyền, 100.000+ Tags) |
| :--- | :--- | :--- | :--- |
| **Cấu trúc Topic UNS** | `spBv1.0/factory/{type}/line1` | `spBv1.0/{site}/{area}/{type}/{line}` | Chuẩn **Sparkplug B 3.0** đầy đủ (`NBIRTH`, `DBIRTH`, `NDATA`, `DDATA`, `DCMD`, `NDEATH`) với Schema Registry. |
| **MQTT Broker (UNS Core)** | Eclipse Mosquitto đơn lẻ (Docker) | EMQX / HiveMQ CE cụm 2 Node Active-Active tại Edge | Cụm **EMQX Enterprise** tại mỗi nhà máy nối Bridge TLS 1.3 lên Cloud Broker + **Apache Kafka** cho luồng phân tích lớn. |
| **CSDL Giao Dịch MES** | SQLite 3 (Chế độ `WAL` + `NORMAL` sync, đáp ứng tốt < 500 TPS) | **PostgreSQL 16 HA** (Patroni + pgBouncer) giữ nguyên 100% lược đồ 19 bảng (`command_outbox`, `telemetry_inbox`, `factory_audit`). | **PostgreSQL Distributed (Citus)** tại từng Site + Đồng bộ lô lớn qua **ISA-95 B2MML V7.0** (`/api/ops/executions/{eid}/b2mml`) lên SAP S/4HANA. |
| **Tầng Kết Nối PLC / Edge** | Python Discrete-Event Simulator (`asyncua` + `paho-mqtt`) | **Industrial Edge Gateway** (Kepware / Ignition Edge / Node-RED Industrial) đọc PLC Siemens S7-1500, Rockwell ControlLogix qua OPC UA PubSub. | **Hardware Edge Appliances** (Siemens Industrial Edge / Dell NativeEdge) chạy K3s quản lý tập trung qua GitOps (ArgoCD). |
| **Bảo Mật Công Nghiệp (IEC 62443)** | HMAC-SHA256 Payload Signing + API Key RBAC + SHA-256 Audit Chain | Phân vùng mạng **Purdue DMZ (IDMZ)** bằng Firewall công nghiệp + OPC UA Basic256Sha256 Certificates + mTLS cho MQTT. | Tích hợp **Active Directory / OIDC (Keycloak)**, Hardware Security Module (HSM / TPM 2.0) lưu khóa ký lệnh tại PLC/Edge, SIEM tập trung. |
| **Hạ Tầng Triển Khai & HA** | Docker Compose 7 dịch vụ trên 1 Host | Cụm **Kubernetes (K3s) 3 Node** tại phòng Server nhà máy (Autonomous Site Operation khi đứt cáp quang Internet). | Đa cụm Kubernetes (**Multi-Cluster GitOps**) với cơ chế Store-and-Forward chịu đựng mất kết nối WAN tối đa **72 giờ** không gián đoạn sản xuất. |
