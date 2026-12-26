# Bàn giao G4 · Cockpit vận hành / v1.4

Ngày nghiệm thu: 15/10/2026 (Asia/Saigon). Phạm vi: một dây chuyền PET giả lập, tiếp nối nghiệp vụ G3. Không coi đây là MES/ERP thương mại hoặc chứng nhận tuân thủ ISA-95.

## Màn hình và luồng sử dụng

1. **Tổng quan**: nguồn LIVE/STALE, context nhà máy/chuyền/ca/tài khoản, Good/WIP/cảnh báo và OEE execution. Bấm Good mở hồ sơ lần chạy; WIP mở SCADA; cảnh báo mở nhật ký.
2. **SCADA · Digital Twin**: điều khiển có ACK G2, routing 5 trạm và 4 buffer, 2D/3D, telemetry, lệnh gần nhất, mô phỏng lỗi trạm. Nút thao tác vẫn qua RBAC/CSRF; không có lệnh trực tiếp từ animation.
3. **MES · ERP**: giữ các quy trình SO/MRP/nhập kho/QC/ca/setup/bảo trì/giao hàng/thu hồi G3 và sổ giao dịch kho.
4. **Cảnh báo & xu hướng**: lọc lỗi còn tồn tại, xác nhận bằng ID + ghi chú, xem tốc độ/nhiệt độ/áp suất/công suất/WIP theo 1h–7 ngày.
5. **Phân tích & truy xuất**: chọn cửa sổ thời gian, tìm WO/execution, xuất CSV; mở hồ sơ đến command, lot allocation, stock movement, QC, FG, shipment/customer và cảnh báo. Tổn thất Fault/Blocked/Starved theo từng trạm được lấy từ snapshot cuối của lần chạy.
6. **Kịch bản kế hoạch**: so sánh baseline và tốc độ phương án cho SO chưa chạy. Nhập yield, setup, downtime và thời gian ca còn lại; trả ETA nếu bắt đầu ngay, trễ hạn và các ràng buộc. Công cụ tốc độ đơn giản trước G4 vẫn ở phía dưới, có ghi rõ giới hạn trong kết quả.
7. **Tài khoản & hệ thống**: đăng nhập/đăng xuất, quản trị tài khoản và audit, đường dẫn tới các ứng dụng phụ trợ. Không công bố trạng thái các ứng dụng phụ trợ chỉ dựa vào việc có đường dẫn.

## Cảnh báo và dữ liệu nguồn

`operator_alarms` lưu vòng đời: raised_at, cleared_at, ack_at/by/note. Điều kiện gồm SOURCE_STALE, LINE_FAULT và lỗi từng trạm. Một điều kiện chỉ có một bản ghi đang active; phát sinh lại sau khi clear tạo ID mới. ACK idempotent, giữ nguyên người/ghi chú ACK đầu tiên, có factory audit. Operator, maintenance và admin được ACK; viewer/planner/warehouse/quality không được ACK. ACK không phát lệnh và không xóa lỗi thiết bị.

Snapshot đã xác thực chữ ký, qua kiểm tra nghiệp vụ và mới tối đa 5 giây mới cập nhật alarm/trend. Snapshot retained cũ hoặc timestamp lùi không làm clear lỗi. Mất nguồn chỉ tạo SOURCE_STALE, không suy luận rằng lỗi trạm đã hết. Lỗi đã hết nhưng chưa ACK vẫn được giữ trong lịch sử. API/UI hiển thị tối đa 200 alarm gần nhất; database không xóa lịch sử alarm.

`trend_samples` là read model SQLite độc lập với InfluxDB: giữ bảy ngày rolling từ lúc G4 được triển khai, không tạo lại lịch sử trước đó. Payload chỉ chứa tín hiệu cần cho biểu đồ, không lưu lại toàn bộ envelope/chữ ký. Dữ liệu được bucket theo thời gian, khoảng 1.200 điểm/truy vấn; tốc độ có min/max và mẫu cuối bucket. Đồ thị dùng mẫu cuối, không phải đỉnh cực trị liên tục. LAG của mẫu nguồn đánh dấu gián đoạn >5s và đổi execution, kể cả trong cùng bucket; không nối qua bucket chứa gián đoạn. N/A khác 0, thời gian mẫu cuối được hiển thị. Đây chưa phải historian HA đã kiểm thử tải dài hạn.

## Quy tắc phân tích

Khoảng thời gian chọn lọc theo **created_at của execution** và dùng **toàn bộ bộ đếm tích lũy của các execution đó**. Không gọi kết quả này là OEE đúng riêng một ca hoặc phân đoạn thời gian.

- A = tổng run_sec / tổng planned_sec.
- P = tổng (ideal_cycle × attempted) / tổng run_sec.
- Q = tổng good / tổng attempted; OEE = A × P × Q.
- Thiếu mẫu số trả N/A; không trung bình cộng các phần trăm OEE.
- Fault/Blocked/Starved của các trạm có thể đồng thời; không cộng thành downtime toàn chuyền.
- CSV bảo vệ ô văn bản bắt đầu bằng ký tự công thức spreadsheet; phạm vi lọc khớp analytics.
- Số liệu legacy chưa đối soát không được tự chuyển thành execution hợp lệ.

## Đồng bộ 3D

`twin_state.js` là phép chiếu thuần từ snapshot sang tối đa 37 vị trí: 5 trạm giữ phôi và 4 buffer × 8. Tổng token phải bằng WIP nguồn; thiếu chất lượng GOOD hoặc routing phù hợp thì không hiển thị token. Không có ID riêng từng chai: vị trí là biểu diễn occupancy tổng hợp, không phải tracking vật lý chính xác.

Animation không dịch chuyển chai theo thời gian hoặc tái sinh chai ở đầu chuyền. Máy chỉ có chuyển động minh họa khi trạm tương ứng PROCESSING, không lỗi, nguồn GOOD và chuyền RUNNING. Faceplate đọc trạng thái/counter đúng trạm và báo STALE khi mất nguồn. Hình robot, vòi chiết, camera là minh họa; mô hình không thực hiện AI vision, tính thủy lực, gom carton hoặc pallet.

## What-if

Chỉ áp dụng SO chưa có execution không bị reject, để tránh đếm lại dự trữ/WIP. Cùng yield và setup cho baseline/phương án; số lần thử = ceil(quantity/yield), duration = attempts/speed + setup + downtime. Giới hạn tốc độ 120 chai/phút. Kiểm tra vật tư RELEASED theo ngân sách 10%, ngân sách yield, thời gian ca khai báo, SKU PET, maintenance mở và execution đang chiếm chuyền. ETA/trễ hạn chỉ có nghĩa **nếu bắt đầu ngay**; không dự báo thời gian mua vật tư hay chờ giải phóng chuyền.

Không tối ưu đa đơn, không có lịch ca hữu hạn, không mô phỏng thêm buffer/transit cho what-if, chưa tính WIP đang chạy. Dù kết quả nằm trong các giới hạn đã kiểm tra, vẫn phải mở ca/duyệt setup và qua kiểm tra dispatch G3. Không tạo actuals, reservation hoặc chứng từ từ kịch bản.

## Kiểm chứng

- Python unit/API: **56/56 PASS**; sau tinh chỉnh query khoảng mất mẫu, riêng G4 **9/9 PASS**.
- Node: **7 kiểm tra** phép chiếu WIP PASS, gồm 37 vị trí, tính lặp lại, không sửa nguồn, STALE và tổng WIP sai.
- HTTP–MQTT thật trên namespace UUID + DB/checkpoint/tài khoản tạm: PASS G2/G3 và G4 scenario, quyền ACK, ACK không clear lỗi nguồn, trend, analytics, hồ sơ execution. Không tạo chứng từ thử trong dữ liệu chính.
- Kiểm tra trình duyệt các màn hình G4, điều hướng và empty states trên dữ liệu thật hiện có. Không khẳng định đã thao tác toàn bộ kịch bản nghiệp vụ có dữ liệu qua trình duyệt.
- `audit_2026_10_14/g4_verification.json`: v1.4.0, GOOD, MQTT connected, historian REACHABLE, last_error null, integrity_check OK, không vi phạm FK; 15 bảng nghiệp vụ/tài khoản giữ nguyên so với backup G3.

```powershell
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python -m unittest discover -s /workspace/mes_erp/tests -p 'test_*.py' -v
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python /workspace/mes_erp/tests/test_mqtt_e2e.py
node mes_erp/tests/test_twin_state.cjs
python docs/audit_2026_10_14/verify_g4_deployment.py
```

Script preservation chỉ phù hợp ngay sau nâng cấp trước khi phát sinh nghiệp vụ mới; thay đổi hợp lệ sau đó cũng làm so sánh khác baseline.

## Khôi phục và bước tiếp theo

Backup nhất quán trước G4: `backups/baseline_G3_before_G4/database.sqlite3` và source/checkpoint/runtime cùng thư mục. Nếu cần khôi phục, dừng MES/simulator, sao lưu trạng thái mới, rồi khôi phục source/DB/checkpoint cùng mốc. Không rollback đè lên chứng từ mới. Backup chứa credential/signing key, không chia sẻ công khai.

G5 còn lại: tải/soak dài hạn, diễn tập backup–restore và clean-machine, đo độ trễ/query retention với dữ liệu lớn, đóng gói demo/handover. Chưa có APS đa chuyền, alarm shelving/escalation, tự động gửi thông báo, OEE theo phân đoạn ca, TLS/ACL toàn stack, SSO/MFA hoặc HA.
