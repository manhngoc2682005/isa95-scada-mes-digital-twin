# G3 — Quy trình nhà máy PET từ đơn khách đến shipment

Phiên bản 1.3.0, bắt đầu 14/10 và chốt bàn giao 15/10/2026. Kế thừa outbox/inbox, ACK, checkpoint, HMAC, session/CSRF và audit G2.

## Luồng nghiệp vụ thực thi

```mermaid
flowchart LR
  SO[Đơn khách] --> MRP[MRP theo BOM và 10% dự phòng]
  MRP --> GR[Phiếu nhập + lô HOLD]
  GR --> IQC[QC nguyên liệu]
  IQC --> RL[Lô RELEASED]
  SO --> WO[Lập WO]
  RL --> RES[Giữ vật tư theo lô FIFO]
  WO --> RES
  SHIFT[Ca mở + setup SKU + hết bảo trì] --> RES
  RES --> EX[Execution 5 trạm + WIP]
  EX --> FG[Tiêu hao theo lô + FG HOLD]
  FG --> FQC[QC thành phẩm]
  FQC --> SHIP[Shipment]
  RL -.truy xuất.-> EX
  EX -.truy xuất.-> SHIP
```

- Đơn khách có customer, SKU, quantity, due date có múi giờ; lập WO idempotent với mã `WO-<sales_id>`.
- MRP tính nhu cầu BOM cho `ceil(quantity × 1.10)` lần thử; chỉ xét lượng chưa giữ của lô RELEASED. Đây là tính nhu cầu cho toàn đơn, không phải MRP đa tầng/APS; khi WO đã giữ vật tư, lượng giữ của chính WO không được cộng lại vào khả dụng.
- Phiếu nhập idempotent theo mã chứng từ; gửi lại cùng nội dung không cộng kho lần hai, đổi nội dung cùng ID bị 409. Chỉ nhập raw material/packaging; thành phẩm phải phát sinh từ execution.
- Lô nhập mới và FG mới đều HOLD. QC lưu người quyết định, cỡ mẫu, số lỗi, lý do; chính sách demo acceptance zero: sample > 0 và defects = 0 mới release. Đây là quyết định nhập tay có audit, không phải kết quả từ thiết bị phòng kiểm nghiệm.
- Dispatch mới bắt buộc có ca mở, changeover đúng SKU, không phiếu bảo trì OPEN, đủ vật tư tổng và lô RELEASED. Allocation theo FIFO cùng transaction với reservation, execution và outbox. Thiếu một vật tư rollback toàn bộ.
- Completion chốt tiêu hao lô theo BOM snapshot đã giữ; FG HOLD có liên kết execution. Dự trữ phần dư được trả. Trùng snapshot/ACK không ghi lại kho.
- Shipment bắt buộc lô FG từ production, đúng SKU, đủ tồn, chưa vượt số lượng đơn, QC release và tất cả lô nguyên liệu đã dùng không bị HOLD/REJECTED. Shipment idempotent, đơn cập nhật PART_SHIPPED/SHIPPED.
- Truy xuất hai chiều: lot nguyên liệu → executions → FG → shipments/customer; từ FG xem các lô đầu vào. Giữ lại lô nguyên liệu sau khi đã giao vẫn hiển thị shipment bị ảnh hưởng, không tự thu hồi hàng vật lý.

## Mô hình 5 trạm và bảo toàn WIP

`INFEED → FILLING → CAPPING → QC → PACKING`, 4 buffer, mỗi buffer tối đa 8 đơn vị; mỗi trạm giữ tối đa 1 đơn vị. Chu kỳ trạm theo recipe, bước tích phân ≤ 50 ms. Chỉ trạm QC sinh reject theo seed, chỉ PACKING tăng good. Nạp mới bị giới hạn bởi target và ngân sách vật tư để khi hoàn tất WIP bằng 0.

`started_units = good_count + scrap_count + wip_count`

`wip_count = tổng 4 buffer + số trạm đang giữ sản phẩm`

MES kiểm tra hai đẳng thức, capacity, ngân sách và routing version trước khi commit snapshot. Checkpoint lưu từng buffer, progress, busy, lỗi và counter trạm. Restart chuyển SUSPENDED và giữ WIP; RESUME tiếp tục lô hiện tại.

Lỗi CAPPING khiến buffer upstream đầy/BLOCKED, downstream chạy hết phôi rồi STARVED. Nhật ký trạng thái cuối cùng của routing nằm trong factory_executions; thời gian fault/blocked/starved tích lũy riêng từng trạm. OEE hiện vẫn theo execution/dây chuyền G1: trạng thái RUNNING có thể chứa trạm lỗi và trạm khác còn chạy; tác động còn phản ánh ở performance. Chưa xây dựng OEE riêng từng trạm hoặc sổ sự kiện alarm đầy đủ (G4).

## Ca, changeover và bảo trì

Ca mở/đóng thủ công, lưu thời gian UTC và người thao tác; chỉ một ca mở, không đóng/đổi ca khi execution chưa kết thúc. Setup lưu SKU và biên bản, bắt buộc xác nhận vệ sinh + line clearance; không đổi khi execution còn hoạt động. Đây là checklist có audit, chưa mô hình hóa thời lượng CIP hay lịch ca tự động.

Phiếu bảo trì có mã, trạm, triệu chứng, OPEN/CLOSED và kết quả sửa chữa. OPEN khóa dispatch mới; START/RESUME hoặc CLEAR_STATION_FAULT liên quan cũng bị chặn cho đến khi đóng phiếu. Mở phiếu không tự phát E-stop hoặc tự xác nhận đã sửa máy; operator điều khiển qua gateway có ACK. Đây chưa phải CMMS/predictive maintenance.

## Phân quyền bổ sung

| Vai trò | Thao tác G3 |
|---|---|
| planner | Tạo đơn khách, lập WO, dispatch |
| warehouse | Phiếu nhập, shipment |
| quality | HOLD/RELEASED/REJECTED lô, nhập kết quả QC |
| operator | Mở/đóng ca, setup, điều khiển/lỗi trạm |
| maintenance | Mở/đóng phiếu bảo trì |
| admin | Tất cả thao tác và tạo tài khoản |
| viewer / khách | Chỉ xem |

Quyền kiểm tra tại backend, không chỉ bằng nút disabled. Admin hiện hữu G2 giữ nguyên mật khẩu/session; không tạo lại credential.

## Demo nước 500 ml (không cần sửa SQLite)

1. Đăng nhập admin, hoặc dùng các tài khoản riêng đã được admin tạo.
2. **Ca / Bảo trì**: OPEN ca `SHIFT-DEMO-01`, tên `Ca trình diễn`; setup `PROD_WATER_500`, ghi lý do và tick cả hai xác nhận vệ sinh/clearance.
3. **Đơn hàng / MRP**: SO `SO-DEMO-01`, khách demo, 12 chai, hạn giao ngày mai. Bấm MRP và Lập WO.
4. **Kho / QC**: nhập 4 lô khác nhau, mỗi phiếu mã riêng: `RM_WATER_BULK` 7.07 liters, `RM_PET_BOTTLE_500` 14 pieces, `RM_CAP_28MM` 14 pieces, `RM_LABEL_WATER` 14 labels. MRP tính 14 lần thử, BOM nước 0.505 L/lần. Chọn từng lô và RELEASED với mẫu 1, lỗi 0, lý do rõ.
5. Từ bảng WO nạp `WO-SO-DEMO-01`; quan sát routing/WIP. Có thể tạo lỗi CAPPING từ tab Ca / Bảo trì; clear lỗi để tiếp tục. Với đơn lớn hơn, thấy buffer đầy và downstream thiếu phôi rõ hơn.
6. Sau completion, lô `FG-<execution_id>` ở HOLD. QC RELEASED thành phẩm với mẫu 3, lỗi 0, lý do; tab Giao hàng lập shipment 12 chai.
7. Tab Truy xuất nhập mã lô nắp: thấy execution, FG, shipment và khách hàng. HOLD lô nắp rồi thử giao phần còn lại của một đơn giao nhiều đợt: backend chặn.
8. Muốn chạy trà: tạo SO mới, nhập vật tư theo MRP, setup trà sau khi execution trước hoàn tất; FG trà không cộng vào FG nước.

Tồn kho trước G3 không bị chỉnh số dư. Chỉ bổ sung lô `OPENING-<item>` với nguồn OPENING_UNVERIFIED, trạng thái HOLD. Khuyến nghị demo bằng lô nhập mới để có chứng từ; nếu release tồn đầu phải tự xác minh và ghi lý do, việc đó không khôi phục nguồn gốc đã mất. Lệnh cũ RECONCILIATION_REQUIRED vẫn giữ nguyên.

## Kiểm thử và triển khai

Kết quả chốt: **47/47 kiểm thử unit/API đạt** (17 nền G1, 12 tích hợp G2, 12 nghiệp vụ/routing G3, 6 API guards); HTTP–MQTT E2E đạt. JavaScript syntax check đạt; đã mở cả 5 tab G3 trên trình duyệt, không có lỗi console sau tải lại. Health triển khai 1.3.0: GOOD, MQTT connected, historian REACHABLE, last_error null. DB integrity_check OK, không vi phạm foreign key. So sánh baseline xác nhận users, đơn hàng, inventory, stock movements và genealogy giữ nguyên; tổng lượng của 6 lô mở đầu khớp tồn kho và khả dụng QC bằng 0 khi còn HOLD. Chưa tạo chứng từ thử trong dữ liệu chính.

Bằng chứng: `docs/audit_2026_10_14/g3_verification.json`, `g3_cockpit.png`; script read-only `verify_g3_deployment.py` đối chiếu baseline trước khi người dùng phát sinh nghiệp vụ mới.

```powershell
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python -m unittest discover -s /workspace/mes_erp/tests -p 'test_*.py' -v
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python /workspace/mes_erp/tests/test_mqtt_e2e.py
```

E2E dùng topic UUID, DB, checkpoint, key và tài khoản tạm. Đi từ SO/MRP/receipt/QC qua routing thật trên simulator, restart backend lúc chờ ACK, restart simulator lúc có WIP, đến QC FG/shipment/recall. Không nhập kho, tạo đơn hay chạy máy trong dữ liệu chính. Unit test lỗi CAPPING 120 giây dùng thời gian mô phỏng, không phải chờ vật lý 120 giây.

Backup trước G3: `backups/baseline_G2_before_G3/`, DB nhất quán `database.sqlite3` integrity_check OK. Source và checkpoint đã lưu cùng thư mục. Khôi phục phải dừng hai dịch vụ, sao lưu trạng thái mới trước, phục hồi DB/checkpoint/source cùng mốc; không rollback tự động sau khi phát sinh chứng từ mới.

## Giới hạn còn lại

Phạm vi hoàn thành là quy trình G3 cho một chuyền PET, chưa phải ERP/MES thương mại. Backflush vẫn tiêu hao tất cả BOM theo đơn vị đã thử lúc completion; WIP được giữ vật tư và truy xuất nhưng chưa định giá kế toán hoặc trừ kho theo từng trạm. Trạm PACKING đếm chai đạt, chưa gom carton/pallet. Chưa có hạn dùng/FEFO, multi-warehouse, PO approval, hóa đơn, tài chính, đa chuyền/APS, SSO/MFA, TLS/ACL toàn stack, retention hoặc HA. Thử nghiệm hiện tại không thay thế G5 kiểm thử tải dài hạn/clean-machine/hardware. G4 tiếp tục cải thiện cockpit, alarm/trend, phân tích và đồng bộ hình ảnh 3D với routing.
