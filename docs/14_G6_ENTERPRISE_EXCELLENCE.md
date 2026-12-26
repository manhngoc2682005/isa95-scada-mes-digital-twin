# 14. G6 Enterprise Excellence: Chuẩn Hóa Công Nghiệp Đỉnh Cao (ISA-95 B2MML, PackML, ISO 22400, SPC & 21 CFR Part 11)

> **Mục tiêu:** Đưa hệ thống tích hợp SCADA + MES/ERP vượt xa yêu cầu đồ án thông thường, đạt chuẩn mực kiến trúc của các hệ thống MES/MOM hàng đầu thế giới (Siemens Opcenter, Rockwell FactoryTalk, SAP DMC).

---

## 1. Tổng Quan 6 Nâng Cấp Cấp Độ Tập Đoàn (G6 Upgrades)

| STT | Hạng Mục Nâng Cấp | Tiêu Chuẩn Quốc Tế | Vị Trí Mã Nguồn | Giá Trị Đột Phá |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **ISA-88 / PackML State Model** | ANSI/ISA-TR88.00.02 | [`simulator/process.py`](../simulator/process.py) | Ánh xạ trạng thái máy vật lý sang chuẩn PackML (`IDLE`, `STARTING`, `EXECUTE`, `HELD`, `SUSPENDED`, `STOPPED`) cùng phân loại `ACTING` / `WAIT` và chế độ `PRODUCTION` / `MAINTENANCE`. |
| **2** | **Real-Time Statistical Process Control (SPC)** | ISO 7870 / Western Electric & Nelson Rules | [`simulator/routing.py`](../simulator/routing.py) <br> [`mes_erp/observability.py`](../mes_erp/observability.py) | Giám sát biến thiên thể tích chiết rót (`fill_ml`) và lực siết nắp (`torque_nm`) tại trạm QC, tính toán tức thời **$\mu, \sigma, C_p, C_{pk}$**, cảnh báo vi phạm UCL/LCL và **Nelson Rule 2** (7 điểm liên tiếp lệch 1 phía). |
| **3** | **ISO 22400 / TPM Six Big Losses Waterfall** | ISO 22400-2 / Nakajima TPM | [`mes_erp/observability.py`](../mes_erp/observability.py) | Bóc tách toàn bộ thời gian sản xuất thành thác 6 tổn thất lớn (**L1–L6**: Equipment Failure, Setup/CIP, Idling/Minor Stops, Reduced Speed, Process Defects, Startup Yield) gắn trực tiếp với Availability, Performance, Quality. |
| **4** | **APS Finite Capacity Scheduler & CIP Matrix** | ISA-95 Level 3 Scheduling | [`mes_erp/factory.py`](../mes_erp/factory.py) <br> [`mes_erp/observability_api.py`](../mes_erp/observability_api.py) | Lập lịch hữu hạn tự động cho toàn bộ danh sách lệnh sản xuất theo độ ưu tiên & hạn giao, tự động chèn **thời gian súc rửa đường ống CIP phụ thuộc trình tự chuyển đổi SKU** (`CIP_MATRIX`). |
| **5** | **ISA-95 B2MML V7.0 Payload Export** | ANSI/ISA-95.00.02 (B2MML V7.0) | [`mes_erp/observability.py`](../mes_erp/observability.py) <br> [`mes_erp/observability_api.py`](../mes_erp/observability_api.py) | Xuất hồ sơ thực thi lệnh sản xuất ra chuẩn XML/JSON B2MML V7.0 gồm `ProductionSchedule_Downstream` và `ProductionPerformance_Upstream` sẵn sàng tích hợp SAP S/4HANA. |
| **6** | **FDA 21 CFR Part 11 Cryptographic Audit Hash Chain** | FDA 21 CFR Part 11 / EU GMP Annex 11 | [`mes_erp/factory.py`](../mes_erp/factory.py) <br> [`mes_erp/observability_api.py`](../mes_erp/observability_api.py) | Mỗi bản ghi trong `factory_audit` được băm liên kết chuỗi mật mã **SHA-256** (`prev_hash` $\rightarrow$ `entry_hash`). Bất kỳ hành vi sửa đổi trái phép nào trong SQLite đều bị phát hiện tức khắc qua API `/api/ops/audit-verify`. |

---

## 2. Chi Tiết Kỹ Thuật Từng Cơ Chế

### 2.1. Kiểm Soát Thống Kê Quá Trình (SPC $C_p / C_{pk}$ & Nelson Rule 2)

Tại trạm số 4 (`QC` trong [`simulator/routing.py`](../simulator/routing.py)), mỗi chai đi qua đều được đo lường thể tích chiết rót thực tế (`fill_ml`) và lực siết nắp (`torque_nm`). Tầng MES ([`spc_summary()`](../mes_erp/observability.py)) tính toán năng lực quá trình dựa trên giới hạn kỹ thuật $USL, LSL$ ($\pm 1.5\%$ quanh mục tiêu chiết rót):

$$C_p = \frac{USL - LSL}{6\sigma}, \qquad C_{pk} = \min\left(\frac{USL - \mu}{3\sigma}, \frac{\mu - LSL}{3\sigma}\right)$$

- Khi $C_{pk} \ge 1.33$: Quá trình đạt chuẩn **6-Sigma Capable (`CAPABLE`)**.
- Khi $1.00 \le C_{pk} < 1.33$: Quá trình ở mức cảnh báo sớm (**`MARGINAL`**).
- Khi $C_{pk} < 1.00$ hoặc xuất hiện **Nelson Rule 2** (7 mẫu liên tiếp nằm về một phía của đường trung tâm): Hệ thống đánh dấu **`DRIFT_DETECTED` / `OUT_OF_CONTROL`** để kỹ thuật viên hiệu chỉnh van chiết rót trước khi phát sinh phế phẩm hàng loạt.

### 2.2. Ma Trận Chuyển Đổi CIP Phụ Thuộc Trình Tự (Sequence-Dependent CIP Matrix)

Trong nhà máy đồ uống thực tế, thời gian dừng chuyển đổi lệnh (Changeover) phụ thuộc chặt chẽ vào việc chuyển từ sản phẩm nào sang sản phẩm nào ([`CIP_MATRIX`](../mes_erp/factory.py)):
- **Cùng SKU (`COLA-330` $\rightarrow$ `COLA-330`):** `NONE` — **0 phút**.
- **Nước ngọt có gas sang Nước cam (`COLA-330` $\rightarrow$ `ORANGE-500`):** `SANITIZE_AND_PURGE` — **15 phút**.
- **Nước ngọt/Nước cam sang Nước tinh khiết (`COLA-330` / `ORANGE-500` $\rightarrow$ `WATER-500`):** `FULL_CAUSTIC_CIP` (Súc rửa xút nóng khử màu/mùi hoàn toàn) — **45 phút**.
- **Nước tinh khiết sang Nước ngọt (`WATER-500` $\rightarrow$ `COLA-330`):** `WARM_RINSE` — **10 phút**.

API [`GET /api/ops/schedule`](../mes_erp/observability_api.py) tính toán biểu đồ Gantt hữu hạn (Finite Capacity Schedule), hiển thị rõ thời điểm bắt đầu/kết thúc CIP, thời điểm chạy máy và dự báo chính xác lệnh nào có nguy cơ trễ hạn (`ON_TIME` vs `LATE`).

### 2.3. Chuỗi Băm Mật Mã Chống Giả Mạo (21 CFR Part 11 SHA-256 Hash Chain)

Mỗi khi có sự kiện quan trọng (Dispatch lệnh, Thay đổi Recipe, Tạm dừng/Tiếp tục, Đóng lô, Xác nhận cảnh báo ISA-18.2), hàm [`audit()`](../mes_erp/factory.py) tính toán mã băm mật mã nối tiếp:

$$\text{entry\_hash}_k = \text{SHA256}\left(\text{prev\_hash}_{k-1} \;\|\; \text{action}_k \;\|\; \text{entity\_type}_k \;\|\; \text{entity\_id}_k \;\|\; \text{actor}_k \;\|\; \text{details\_json}_k\right)$$

với $\text{prev\_hash}_1 = \texttt{"GENESIS"}$. Hàm [`verify_audit_chain()`](../mes_erp/factory.py) duyệt toàn bộ sổ cái từ bản ghi đầu tiên đến bản ghi mới nhất để xác minh tính toàn vẹn 100%, hiển thị trực tiếp huy hiệu **21 CFR Part 11 Verified** trên giao diện Cockpit.
