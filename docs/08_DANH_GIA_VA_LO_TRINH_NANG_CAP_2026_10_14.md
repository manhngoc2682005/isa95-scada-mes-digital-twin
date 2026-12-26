# Đánh giá và thiết kế nâng cấp SCADA–MES–ERP giả lập

Ngày đánh giá: **14/10/2026, Asia/Saigon**.

## 1. Kết luận

Dự án hiện là **bản chứng minh kết nối có giao diện trình diễn**, chưa phải mô hình vận hành nhà máy tích hợp đủ sâu. Có nền tảng tốt để phát triển tiếp: Docker Compose, MQTT, OPC UA, FastAPI, SQLite, InfluxDB, Grafana, FUXA và mô hình Three.js. Tuy nhiên, số liệu giữa máy, lệnh sản xuất, kho và hồ sơ lô chưa nhất quán; nhiều khẳng định trong tài liệu đi xa hơn phần đã cài đặt.

Mục tiêu phù hợp là **một nhà máy đồ uống thu nhỏ, vận hành xuyên suốt với nghiệp vụ và dữ liệu đáng tin cậy**, có trải nghiệm điều hành chuyên nghiệp. Không nên cam kết ngang quy mô, độ sẵn sàng hoặc mức chứng nhận của hệ thống đang dùng tại các tập đoàn khi chưa có kiểm chứng tương ứng.

Giữ phạm vi dây chuyền hiện tại, ưu tiên làm sâu nước đóng chai PET 500 ml và trà PET 450 ml. Sản phẩm lon 330 ml cần khai báo tuyến máy tương thích riêng hoặc changeover có ý nghĩa; không mặc định chai PET và lon dùng nguyên một cấu hình chiết/đóng nắp. Đây là đề xuất phạm vi, chưa phải thay đổi đã triển khai.

## 2. Phương pháp và giới hạn

- Đã đọc backend, simulator, schema SQLite, frontend, cấu hình Docker/MQTT, flow Node-RED, cấu hình FUXA, tài liệu Markdown và trích xuất toàn bộ nội dung PDF thiết kế 8 trang.
- `docker compose ps` xác nhận 7 container đang Up; chỉ Node-RED có trạng thái health hiển thị. Up không chứng minh nghiệp vụ hoạt động đúng.
- Đã gọi GET trên `/api/status`, `/api/oee`, `/api/orders`, `/api/inventory`, `/api/genealogy`, `/api/downtime`; mở cockpit và quan sát bố cục trong panel trình duyệt hẹp. Chưa đánh giá đầy đủ desktop, responsive hoặc hoạt cảnh 3D khi chạy.
- Đã tái hiện 4 lỗi bằng các hàm trích trực tiếp từ mã nguồn, SQLite tạm và MQTT giả. Không khởi động app trong phép thử, không publish vào broker thật, không sửa dữ liệu vận hành.
- Bằng chứng: [evidence.json](audit_2026_10_14/evidence.json). Script tái hiện: [verify_findings.py](audit_2026_10_14/verify_findings.py). Chạy bằng Python 3.11+; không cần thư viện ngoài. Các trường `defect_reproduced` là xác nhận lỗi hiện hữu, không phải hệ thống đạt nghiệm thu.
- Chưa thử ngắt broker/restart dịch vụ thật, tải nhiều người dùng, backup/restore thật, kiểm chứng toàn bộ tag FUXA, truy vấn dữ liệu historian đầu cuối, hay thiết bị vật lý.
- Chưa có bản đề/rubric do giảng viên xác nhận. Ma trận dưới dựa trên yêu cầu người dùng và mục 1.2 của PDF thiết kế nội bộ; không coi tất cả lựa chọn công nghệ trong PDF là bắt buộc.

## 3. Đối chiếu yêu cầu

| Yêu cầu | Hiện trạng có bằng chứng | Còn thiếu để nghiệm thu thuyết phục |
|---|---|---|
| Tích hợp tầng giám sát và quản lý | Có MQTT, OPC UA, API, DB | Quyền sở hữu dữ liệu; phân biệt trách nhiệm ERP/MES/SCADA trong code và sequence diagram |
| Lệnh đi xuống, actuals đi lên | Có order/recipe/control, telemetry/count | ACK, timeout, command ID; MES subscribe actuals nhưng không có nhánh xử lý actuals riêng |
| Order, recipe, downtime, trạng thái | Có trường và bảng cơ bản | Version, validation, vòng đời, ca, reason code, ràng buộc máy |
| Kế hoạch–thực tế, tiến độ | Có target/count, OEE và ETA | Sản lượng DB trong lúc chạy, kế hoạch theo thời gian, due date thực, ca và tổn thất |
| Truy xuất lô | Một bản ghi tổng kết theo WO | Lô vật tư đầu vào, tiêu hao thực, QC, máy/ca/operator, lô thành phẩm và xuất hàng |
| Đổi lệnh và dừng đột xuất | Có dispatch và inject fault | Bảo toàn WIP, changeover, kiểm tra điều kiện, đồng bộ khi khởi động lại |
| Alarm/trend/historian | Có hạ tầng và topic alarm | Vòng đời alarm, ACK, lịch sử, data quality; kiểm chứng truy vấn và mất kết nối |
| Rủi ro đồng bộ và giảm thiểu | Có tài liệu mô tả | Nhiều biện pháp chưa được thực thi và chưa có thử nghiệm failure/recovery |
| Điều kiện mở rộng | Có định hướng | Mốc tải đo được, ngân sách tài nguyên, backup, quyền truy cập, chiến lược triển khai |

## 4. Các phát hiện ưu tiên

P0: sửa trước khi dùng kết quả để bảo vệ tính đúng của tích hợp. P1: cần cho mô hình chuyên nghiệp. P2: tăng chất lượng trình diễn và khả năng mở rộng. Đây là ưu tiên của đợt đánh giá, không phải phân loại sự cố hệ thống sản xuất thật.

| ID | Mức | Phát hiện, bằng chứng và hệ quả | Hướng sửa |
|---|---|---|---|
| F01 | P0 | `mes_erp/app.py:186` hoàn thành mọi sản phẩm bằng mã kho nước/PET500/nắp28 và FG_WATER_500. Tái hiện WO trà: cộng 400 nước, trừ 527 vỏ PET500; không trừ nhãn. | BOM nhiều dòng theo SKU/version, mapping thành phẩm, transaction tồn kho; từ chối BOM không đủ |
| F02 | P0 | `app.py:214` genealogy ghi 202 L cho 400 trà, trong khi kho trừ 181,2 L; số chai genealogy 400 nhưng kho trừ 527. `start_time=end_time`, OEE luôn 0,85. | Lấy consumption từ ledger; thời gian từ execution; OEE tính trên phạm vi lô; không có dữ liệu phải thể hiện thiếu |
| F03 | P0 | `app.py:385` dispatch không khóa một lệnh/máy, không kiểm tra trạng thái hoặc vật tư; đánh IN_PROGRESS trước xác nhận. Tái hiện dispatch hai WO cùng thành công; dữ liệu live cũng có hai WO IN_PROGRESS. | Một execution đang giữ máy; release/reserve trước dispatch; ACK rồi mới running; đổi lệnh có workflow |
| F04 | P0 | `app.py:349` trả SUCCESS dù publish giả trả rc=4. Frontend dispatch luôn thông báo thành công sau parse JSON, không kiểm tra `res.ok`. | ACCEPTED/PENDING/ACKNOWLEDGED/REJECTED/EXPIRED; hiển thị kết quả máy thực thi |
| F05 | P0 | OEE dùng thời gian từ khởi động app, ideal cycle cố định 1 s. Downtime cộng mỗi tick ở `app.py:238`, rồi cộng cả duration khi phục hồi ở `:162`. Counter đổi WO trong khi operating time vẫn tích lũy. | Lịch ca + planned production time; time segments không chồng lặp; cycle chuẩn theo SKU; cùng phạm vi order/shift |
| F06 | P0 | `simulator/plc_simulator.py`, `update_physics`: scrap có xác suất 1,5% mỗi tick ~50 ms. Seed 42, 600 s, 60 bpm: 610 good +151 scrap =761 sản phẩm, scrap 19,84%. | Tích lũy chu kỳ/sự kiện từng chai; mỗi sản phẩm chỉ có một kết quả quality; dùng seed và simulation clock |
| F07 | P0 | Bộ đếm và OEE ở RAM; không có reconciliation khi restart. Live: máy IDLE với WO-SAMPLE-001, DB còn WO-2026-001/002 IN_PROGRESS. Snapshot xác nhận lệch, không đủ chứng minh toàn bộ lịch sử gây ra. | Persist execution/checkpoint; boot/session ID; phát hiện stale; đối soát và ghi trạng thái cần xử lý |
| F08 | P1 | `MAX(0, quantity - ...)` che thiếu tồn; không reservation hoặc movement ledger. | available=on_hand-reserved; giữ vật tư theo lô; issue/return/scrap/receive có chứng từ; rollback nguyên khối |
| F09 | P1 | `digital_twin_3d.js:1429` tự loại chai với random 8%, độc lập simulator. What-if frontend gửi target cố định 500 (`app.js`, `runWhatIf`). Backend chỉ tính số lượng/tốc độ, chưa dùng hạn thực, buffer, changeover hoặc năng lực tối đa. | Cảnh 3D đọc một nguồn state/event; what-if chạy bản sao mô hình độc lập, có ràng buộc năng lực và đầu vào hiện hành |
| F10 | P1 | `index.html:24`, `:25`, `:269`: MQTT CONNECTED, INFLUXDB OK, đồng bộ 100% ghi cố định. API status không trả freshness/quality. | Heartbeat, last_seen, age, chất lượng dữ liệu; UNKNOWN/STALE/DISCONNECTED; health từ probe thực |
| F11 | P1 | OPC UA có node SpeedSetpoint writable nhưng vòng đọc không xử lý nó; nhánh MQTT setpoint được subscribe nhưng chưa xử lý. Command OPC UA lại vòng qua MQTT. | Implement/loại bỏ chức năng chưa hỗ trợ; adapter contract; test write/read-back và trạng thái khi broker mất |
| F12 | P1 | Simulator dùng 8 trạng thái tùy chỉnh; CLEAR_FAULT về IDLE dù `emergency_stop` có thể vẫn true, START không kiểm tra cờ này. | Transition table, guard, interlock, local/remote; mô phỏng E-stop latched và reset riêng; không xem nút web là chức năng an toàn vật lý |
| F13 | P1 | Backend không có auth/RBAC/audit; MQTT anonymous; cổng bind mọi interface; tài khoản/token mẫu trong cấu hình. Frontend chèn dữ liệu order vào `innerHTML` và inline onclick. | Quyền theo vai trò và kiểm tra backend; ACL broker; cấu hình secrets; bind local mặc định; dùng textContent/DOM an toàn. Nguy cơ stored XSS suy ra từ nguồn, chưa khai thác thử |
| F14 | P1 | Model cho phép command/status dạng string tự do, quantity không có giới hạn dương, date dạng string. SQLite khai báo FK nhưng `get_db()` không bật foreign_keys. | Enum, range, timezone-aware datetime, FK/check/unique constraints; không cho client gán trạng thái tùy ý |
| F15 | P1 | Node-RED hiện chỉ kiểm tra nhiệt >30 rồi publish alarm; không hysteresis/lifecycle. Backend không có nhánh lưu alarm. | Alarm instance + active/acknowledged/cleared, deadband, delay, priority, lý do và lịch sử |
| F16 | P2 | Script startup chờ 5 s, dùng `python` host và vẫn in thành công nếu lỗi; PATH hiện không có `python`. Compose dùng image latest và pip không pin; README mô tả cách chạy host khác bản launcher 7 container. | Readiness checks; một đường startup nhất quán; pin phiên bản; migrations, seed có kiểm soát, backup/restore |

Các dữ kiện F01–F04 và F06 có thể đọc chi tiết trong JSON kiểm chứng. Các dòng khác là phân tích mã nguồn hoặc snapshot; không được diễn giải thành kết quả thử toàn bộ failure mode.

## 5. Chuẩn hóa cách mô tả hệ thống

ISA-95 cung cấp mô hình tích hợp hoạt động doanh nghiệp và điều hành sản xuất, gồm cả tài nguyên và trao đổi thông tin; chỉ chia topic thành enterprise/plant/line chưa đủ chứng minh tuân thủ. Tham khảo [ISA-95](https://www.isa.org/standards-and-publications/isa-standards/isa-95-standard) và [mô tả ISA-95 của OPC Foundation](https://reference.opcfoundation.org/specs/OPC-10030/4.2).

PackML có mô hình trạng thái và chuyển trạng thái được định nghĩa. Bộ RUNNING/FAULT tùy chỉnh hiện tại nên gọi là mô hình trạng thái đơn giản lấy cảm hứng từ PackML, cho đến khi có mapping và kiểm chứng. Xem [OPC UA for PackML](https://reference.opcfoundation.org/specs/OPC-30050/6.3). Không đồng nhất ISA-88, PackML, ISA-95 và UNS thành một tiêu chuẩn duy nhất.

Định hướng HMI theo [ISA-101](https://www.isa.org/standards-and-publications/isa-standards/isa-101-standards), vòng đời cảnh báo theo [ISA-18](https://www.isa.org/standards-and-publications/isa-standards/isa-18-series-of-standards), phân vùng và bảo mật theo [ISA/IEC 62443](https://www.isa.org/standards-and-publications/isa-standards/isa-iec-62443-series-of-standards). Đây là nguồn tham chiếu thiết kế công khai, không phải đánh giá tuân thủ toàn văn hoặc chứng nhận.

Tài liệu hiện nêu LWT, store-and-forward, sequence/version, deadband và reconciliation như biện pháp áp dụng; chưa tìm thấy thực thi đầy đủ trong code đã kiểm tra. Cần đổi thành mục tiêu/chưa triển khai. MQTT QoS/retained không tự bảo đảm nghiệp vụ ghi kho đúng một lần. Broker persistence không thay thế bộ đệm bền vững của publisher khi mất mạng.

## 6. Mô hình nhà máy đề xuất

### 6.1. Quy trình xuyên suốt

1. ERP nhận đơn khách hàng: SKU, quantity, ngày giao, ưu tiên.
2. MRP rút gọn tính nhu cầu theo BOM/version, tồn khả dụng và hàng dự kiến về; sinh yêu cầu mua phần thiếu.
3. Kho nhận vật tư theo lot, hạn dùng, trạng thái kiểm nghiệm; QC release hoặc quarantine.
4. Planner xếp WO vào máy/ca hợp lệ, tính thời gian changeover, chốt recipe đã duyệt.
5. MES kiểm tra vật tư, máy, recipe và ca; reserve lot và cấp execution ID.
6. Lệnh dispatch có ID/version; máy nhận, kiểm tra guard và ACK; MES mới xác nhận đã bắt đầu.
7. Máy chạy các trạm: cấp chai → chiết → đóng nắp → kiểm tra → dán nhãn → đóng thùng. Mỗi trạm có công suất, buffer, trạng thái, lỗi và tiêu hao.
8. QC ghi kết quả, sản phẩm lỗi đi scrap/rework/hold theo chính sách; máy sự cố tạo downtime, alarm và yêu cầu bảo trì.
9. MES đối soát good/scrap/WIP và consumption, gửi completion về ERP; QC quyết định lô được phép xuất.
10. ERP nhập đúng SKU thành phẩm, xuất hàng theo lot, tính giá thành giản lược và ghi tiến độ đơn khách hàng.

Ví dụ demo nổi bật: lô nắp đầu vào bị lỗi → tăng reject ở trạm đóng nắp → OEE và ETA thay đổi → QA giữ lô → hệ thống truy ngược vật tư và liệt kê đơn giao bị ảnh hưởng. Sự kiện có quan hệ nhân quả giúp mô phỏng đáng tin hơn các cảm biến ngẫu nhiên độc lập.

### 6.2. Danh mục phân hệ

| Phân hệ | Nội dung bắt buộc trong bản nâng cấp | Bằng chứng người xem có thể kiểm tra |
|---|---|---|
| SCADA | Overview 2D, faceplate từng trạm, PV/SP, Auto/Manual, permissive/interlock, trends, alarm console | Kẹt một trạm làm upstream blocked và downstream starved |
| MES | Dispatch board, routing, execution, WIP, ca, recipe version, downtime reason, OEE, quality | Từ WO mở timeline vận hành và số lượng qua từng công đoạn |
| ERP giả lập | Customer order, BOM, MRP rút gọn, purchase/receipt, stock movements, shipment, costing giản lược | Một đơn xuyên từ nhu cầu đến giao hàng, số dư đối chiếu ledger |
| Quality | Sampling, giới hạn thông số, defect code, hold/release, rework | Lô hold không thể xuất; kết quả đo liên quan process state |
| Traceability | Material lot → consumption → execution → finished lot → shipment | Truy xuôi/ngược với số lượng và chứng từ cụ thể |
| Maintenance | Tài sản, downtime reason, repair ticket, lịch bảo trì theo giờ chạy | Chốt sửa chữa liên quan thời gian dừng và MTTR |
| Analytics | OEE theo ca/SKU, Pareto downtime, plan/actual, yield, năng lượng/đơn vị, đơn trễ | Drill-down từ KPI về dữ liệu gốc và mẫu số tính |
| Simulation | Scenario, clock, seed, fault injection, repeat/reset, simulation speed | Chạy lại cùng scenario cho kết quả lặp lại trong chế độ xác định |
| Administration | User/role, master data, ca, SKU/BOM/recipe, asset limits, cấu hình demo | Các dữ liệu chủ chỉnh tập trung, có version và audit |

## 7. Kiến trúc và dữ liệu đích

```mermaid
flowchart TB
  ERP[ERP giả lập: nhu cầu, vật tư, giao hàng]
  MES[MES: lịch, execution, chất lượng, OEE]
  DB[(Database nghiệp vụ + outbox/inbox)]
  BUS[MQTT UNS: event, command, acknowledgement]
  EDGE[Adapter điều khiển + buffer + đối soát]
  SIM[Simulator nhiều trạm + clock + checkpoint]
  HMI[SCADA HMI: alarm, trend, faceplate]
  HIST[(Historian)]
  VIEW[3D đọc state/event]
  WHATIF[What-if trên snapshot độc lập]
  ERP <-->|Business API| MES
  ERP --> DB
  MES --> DB
  MES <--> BUS
  BUS <--> EDGE
  EDGE <-->|OPC UA hoặc adapter mô phỏng| SIM
  HMI <--> EDGE
  BUS --> HIST
  BUS --> VIEW
  MES --> WHATIF
  SIM --> WHATIF
```

Đề xuất giữ FastAPI thành ứng dụng module hóa: `erp`, `mes`, `quality`, `inventory`, `alarms`, `identity`, `integration`, `simulation`. Ranh giới nghiệp vụ phải rõ nhưng chưa cần tách tất cả thành microservice. Node-RED có thể làm adapter/notification; tránh đặt cùng quy tắc ghi kho ở cả Node-RED và backend.

SQLite có thể phục vụ demo một người nếu dùng transaction và constraints đúng. Chuyển PostgreSQL khi xây reservation, concurrent dispatch, ledger và nhiều vai trò; lựa chọn DB không tự sửa lỗi nghiệp vụ. Giữ Mosquitto, InfluxDB và Grafana; FUXA giữ vai trò HMI được kiểm chứng, cockpit giữ vai trò điều hành liên phân hệ.

Các nhóm bảng cần có:

- Master: site, area, line, equipment, SKU, unit/conversion, BOM/version/items, routing/operation, recipe/version, shift/calendar.
- Planning: customer/sales_order/items, work_order, operation_schedule, material_requirement.
- Execution: execution, operation_run, state_interval, production_event, WIP, downtime, command/acknowledgement.
- Warehouse: material_lot, reservation, stock_movement, finished_lot, shipment/items.
- Quality/maintenance: sample, inspection, defect, quality_disposition, maintenance_order.
- Integration/governance: inbox_event, outbox_event, equipment_checkpoint, user/role, audit_log.

ERP sở hữu nhu cầu và chứng từ kho; MES sở hữu execution và actuals đã xác nhận; simulator sở hữu trạng thái quá trình; historian lưu quan sát theo thời gian. UNS phân phối dữ liệu, không thay thế nguồn dữ liệu gốc và transaction nghiệp vụ.

### 7.1. Hợp đồng thông điệp tối thiểu

Mỗi business event/command có `schema_version`, `event_id` hoặc `command_id`, `correlation_id`, `equipment_id`, `execution_id`, `order_id`, `occurred_at_utc`, `sequence`, `session_id` và payload có đơn vị. Telemetry thêm quality/source timestamp; command thêm expiry và expected version.

- Transaction ghi thay đổi nghiệp vụ cùng outbox. Worker publish lại đến khi giao được.
- Consumer lưu event ID trong inbox có unique constraint; duplicate không sinh thêm movement hoặc tăng counter lần nữa.
- Command timeout không đồng nghĩa chưa thực thi: đối soát theo command ID và trạng thái reported trước khi retry.
- Loại gói cũ trong cùng phiên; phân biệt phiên khởi động lại bằng session/boot ID.
- Không retained lệnh START/STOP; snapshot retained phải có thời điểm và quality.
- ACK broker chỉ xác nhận giao thức. ACK ứng dụng phải chỉ rõ máy đã chấp nhận, từ chối hoặc hoàn thành.

### 7.2. Bất biến cần bảo vệ

- Một tài nguyên đơn năng chỉ có một execution chiếm dụng tại một thời điểm.
- Với phạm vi công đoạn đã định nghĩa: đầu vào = đầu ra tốt + scrap + WIP còn lại + các luồng chuyển khác được ghi nhận; rework có identity tránh đếm hai lần.
- Không giữ vật tư vượt tồn khả dụng; mọi thay đổi tồn có stock movement truy nguồn.
- Mỗi sự kiện completion chỉ được ghi nhận nghiệp vụ một lần, kể cả retry/restart.
- Lô chưa quality release không thể giao khách hàng.
- Dữ liệu hết hạn không được trình bày như số đo hiện thời.

## 8. Độ chân thực của mô phỏng và KPI

Mỗi trạm có thời gian chu kỳ, dung lượng buffer, setup, trạng thái và lỗi. Dùng simulation clock thay wall clock cho chế độ tua nhanh. Theo dõi từng chai hoặc batch token có số lượng, định danh, vật tư và quality. Lỗi được áp lên sản phẩm hoặc phân bố thời gian giữa các sự cố, không áp bừa theo tốc độ render/tick.

Mô hình mức bồn dựa trên thể tích vào/ra và dung tích bồn; bơm/van có tốc độ, trễ và giới hạn. Auto-refill phải tiêu hao nguồn có giới hạn. Chất lượng có thể phụ thuộc tốc độ chiết, sai lệch định lượng, trạng thái đầu đóng nắp; thông số và giả định công bố rõ, chưa gọi là mô hình đã hiệu chuẩn nhà máy thật.

Mỗi sự kiện reject do simulator phát; 3D chỉ thể hiện sự kiện đó. Thêm camera preset, click máy xem faceplate, nhãn trạng thái dễ đọc, mức chi tiết phù hợp máy tính. Cảnh đẹp có giá trị khi số chai, WIP, lỗi và thời gian đồng nhất với MES.

OEE phải định nghĩa phạm vi và policy trước:

- A = Run time / Planned production time.
- P = Ideal cycle time × Total count / Run time; ideal cycle theo SKU/equipment, không dùng tốc độ hiện tại để che mất tổn thất.
- Q = Good count / Total count theo cách hạch toán quality đã chọn.
- Mẫu số bằng 0 hiển thị N/A phù hợp; P >100% cần phát hiện cấu hình/số liệu bất thường trước khi chỉ clamp.
- Break, changeover, planned maintenance và microstop có chính sách rõ. OEE nhiều lệnh tổng hợp từ thời gian và count gốc; không trung bình cộng phần trăm tùy tiện.

What-if nâng cấp cần lịch ca, due date, WIP, vật tư, changeover, maximum speed, quality loss và downtime. Kết quả gồm ETA baseline/scenario, khả thi, năng suất, scrap, năng lượng, chi phí và giả định. Nếu mô hình stochastic, báo khoảng biến thiên qua nhiều seed; không gọi một công thức chia tốc độ là dự báo tối ưu đã kiểm chứng.

## 9. Trải nghiệm giao diện

Tổ chức một ứng dụng có thanh điều hướng, breadcrumb nhà máy/khu vực/chuyền và ngữ cảnh ca/lệnh xuyên suốt. Tách màn hình theo công việc:

1. Tổng quan nhà máy: tình trạng chuyền, đơn có nguy cơ trễ, bottleneck, cảnh báo cần xử lý.
2. SCADA: sơ đồ 2D có dòng vật liệu, trạng thái trạm, faceplate PV/SP, trend, alarm.
3. Điều độ MES: lịch máy/ca, hàng chờ, xung đột tài nguyên, changeover.
4. Chi tiết WO: recipe, vật tư đã cấp, tiến độ công đoạn, timeline, quality và audit.
5. Kho/ERP: chứng từ, tồn khả dụng, MRP, nhập/xuất/giữ vật tư, giao hàng.
6. Chất lượng và genealogy: đồ thị truy lô, inspection, hold/release.
7. Phân tích: chọn khoảng thời gian, drill-down, xuất báo cáo và lý do dữ liệu thiếu.
8. Trung tâm mô phỏng: chọn kịch bản, seed, tốc độ thời gian, inject sự cố, so sánh what-if.
9. Cài đặt: master data, ca, limits, roles và version cấu hình.

Thiết kế nền trung tính, màu nhấn tiết chế; đỏ/vàng dành cho bất thường và mức độ ưu tiên. Trạng thái có cả chữ/icon, đơn vị rõ, số 0 không biến thành '--'. Điều khiển có pending/ACK/reject, quyền và điều kiện cho phép; có bộ lọc, tìm kiếm, loading/empty/error/stale states. Nội dung điều khiển quan trọng không bị tiêu đề hoặc bảng chèn lấn ở panel hẹp. 3D là một view riêng, không lấn át tác vụ operator.

## 10. Lộ trình triển khai theo cổng nghiệm thu

| Giai đoạn | Phần việc | Điều kiện hoàn tất |
|---|---|---|
| G0 – Baseline | Backup DB/config/assets; chốt phạm vi; lưu mẫu số liệu; sửa mô tả tài liệu | Khôi phục được baseline, biết rõ demo nào được hỗ trợ |
| G1 – Tính đúng | F01–F08; validation, execution, ledger, BOM mapping, OEE, simulation cycle | Một WO xuyên suốt, số liệu bảo toàn; 4 phép tái hiện lỗi được chuyển thành regression test với kỳ vọng đúng |
| G2 – Tích hợp bền vững | Command ACK, inbox/outbox, dedup, checkpoint, reconciliation, health, RBAC/audit nền | Duplicate/mất mạng/restart không ghi kho hai lần, không báo thành công giả |
| G3 – Quy trình nhà máy | ERP order/MRP/receipt, nhiều trạm, WIP, ca/changeover, QC/traceability, maintenance | Hoàn thành đơn đến shipment; thiếu vật tư, hold lô, lỗi trạm có hành vi hợp lý |
| G4 – Cockpit chuyên nghiệp | Thiết kế các màn hình chính, alarm/trend, analytics, 3D đồng bộ, what-if | Người xem đi từ KPI đến chứng từ/sự kiện; 3D không tự tạo actuals |
| G5 – Nghiệm thu và bàn giao | E2E, fault recovery, performance, backup/restore, video/script demo, tài liệu | Có kết quả thực đo và phạm vi hạn chế; khởi động demo từ dữ liệu sạch lặp lại được |

Không cần đổi framework, thêm Kubernetes, Kafka hay AI dự đoán ở giai đoạn đầu. Đó là lựa chọn sau khi có nhu cầu đo được. Nếu thời gian hạn chế, G1+G2 và một vertical slice G3 có giá trị hơn nhiều màn hình chưa có nghiệp vụ hoàn chỉnh.

## 11. Bộ kịch bản nghiệm thu đề xuất

Các kịch bản dưới là **chưa chạy** trên bản nâng cấp. Ngưỡng thời gian là mục tiêu thiết kế demo local, phải đo lại trên máy triển khai.

| Mã | Kịch bản | Kết quả bắt buộc |
|---|---|---|
| AT01 | Đơn nước 500 chai, đủ vật tư | Hoàn tất đúng SKU; good/scrap/WIP/tiêu hao đối chiếu; shipment truy về lot |
| AT02 | Sản xuất trà sau nước | BOM và FG đúng trà; setup/recipe version rõ; không tăng FG nước |
| AT03 | Dispatch hai WO đồng thời vào một máy | Một lệnh giữ được máy; lệnh còn lại bị từ chối/đợi có lý do |
| AT04 | Thiếu 20 nắp hoặc lot bị quarantine | Không release thiếu vật tư; tồn không bị ép về 0 để che sai lệch |
| AT05 | Lặp cùng completion 10 lần | Một completion nghiệp vụ và một bộ movement tương ứng |
| AT06 | Mất kết nối sau gửi lệnh, trước ACK | Hiển thị pending/unknown, đối soát theo ID; không khởi động hai execution |
| AT07 | Ngắt broker 60 s rồi nối lại | UI stale trong 5 s theo cấu hình; business event được replay; không duplicate |
| AT08 | Restart MES giữa WO | Khôi phục execution/OEE timeline; không tự nhập kho hoặc mất WO |
| AT09 | Restart simulator giữa WO | Khôi phục checkpoint hoặc yêu cầu reconciliation rõ, không âm thầm reset counter |
| AT10 | Kẹt trạm đóng nắp 120 s | Buffer tăng upstream, downstream starved; downtime tính một lần, phân biệt lỗi gốc |
| AT11 | QC giữ lô | Không xuất lô; người có quyền mới release; audit ghi lý do |
| AT12 | Thu hồi lot nắp đầu vào | Liệt kê đúng execution, lô thành phẩm và shipment bị ảnh hưởng |
| AT13 | So sánh 30/60/90 bpm cùng thời gian | Throughput hợp mô hình, reject theo sản phẩm; cùng seed và cấu hình lặp lại được |
| AT14 | What-if cần vượt tốc độ máy | Báo không khả thi, đề xuất đổi lịch; không khuyến nghị tốc độ vượt giới hạn |
| AT15 | Viewer thử điều khiển; payload sai | Backend từ chối; không publish command; không chèn HTML từ order |
| AT16 | Khôi phục backup vào môi trường riêng | DB, config, recipe và chứng từ đối chiếu được; có log thao tác |
| AT17 | Vận hành 2 giờ và nhiều client mô phỏng | Đo CPU/RAM, latency p95, backlog; mục tiêu UI <=2 s trong tải demo đã công bố |

Đồ án hoàn thiện cần đính kèm: architecture + sequence diagrams, ERD, tag list có unit/quality, state transition table, API/event contracts, matrix quyền, bảng tính KPI mẫu, scenario data, test report và hướng dẫn vận hành/khôi phục.

## 12. Quyết định khuyến nghị

Giữ nền tảng và tài sản đang có. Bắt đầu bằng **vertical slice nước 500 ml: customer order → reserve vật tư → dispatch có ACK → mô phỏng nhiều trạm → actuals/QC → thành phẩm → shipment → traceability**. Sau khi slice này đúng cả happy path và failure path, mở sang trà/changeover và nâng toàn bộ cockpit.

Đó là cách đưa đồ án từ trình diễn kết nối thành một hệ thống giả lập có thể giải thích, kiểm chứng và vận hành một cách thuyết phục. Báo cáo này là kết quả phân tích và thiết kế nâng cấp; mã ứng dụng hiện tại chưa được sửa trong đợt đánh giá.

## Cập nhật triển khai 15/10/2026

Đoạn kết trên mô tả thời điểm đánh giá ban đầu. Hiện đã triển khai G0–G4; trạng thái thực tế và giới hạn nằm trong các tài liệu bàn giao 09–12. G4/v1.4 bổ sung điều hướng cockpit, alarm ACK có audit, trend có gián đoạn nguồn, analytics mở đến chứng từ, phép chiếu WIP cho 3D và what-if tiền sản xuất. Xem [bàn giao G4](12_G4_HANDOVER.md) và [bằng chứng triển khai](audit_2026_10_14/g4_verification.json). G5 kiểm thử tải dài hạn, khôi phục và đóng gói nghiệm thu còn ở phía trước; chưa coi toàn bộ AT01–AT17 đã đạt.

Ngày 17/10/2026: bổ sung [bộ công cụ G5](13_G5_OPERATIONS_HANDOVER.md), backup/restore lõi có checksum và diễn tập lệnh đang chạy; bộ hồi quy 61/61 đạt. Đo tải HTTP 120 giây là phép đo ngắn; AT17 hai giờ và clean-machine chưa nghiệm thu, vì vậy G5 chưa đóng toàn bộ.
