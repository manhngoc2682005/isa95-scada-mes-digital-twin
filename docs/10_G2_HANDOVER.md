# G2 — Tích hợp bền vững và quản trị nền

Ngày triển khai: 14/10/2026. Phiên bản MES 1.2.0. Phạm vi: một dây chuyền PET giả lập, SQLite, một MES worker và một simulator.

## Cơ chế đã triển khai

- **Transactional outbox:** reservation + execution + command + envelope + actor cùng transaction. Crash trước commit không giữ vật tư mồ côi. Worker ghi attempt trước publish, retry sau 1/2/4/8 giây, TTL 30 giây không gia hạn.
- **Inbox:** `(journal_epoch, execution_id, sequence)` duy nhất, hash payload và thời điểm nhận cùng commit với actuals và stock movements. Snapshot lùi/duplicate không ghi sổ lại.
- **Checkpoint thiết bị:** epoch và high-water command sequence được lưu bền vững. Duplicate ID trả lại kết quả cũ; lệnh đến trễ có sequence thấp hơn bị từ chối. Nhật ký kết quả G2 không tự xóa theo số lượng. Restart khi đang chạy chuyển SUSPENDED, cần RESUME.
- **ACK và đối soát:** ACK cùng command/execution/epoch mới được áp dụng. TTL hết mà chưa từng thử gửi → EXPIRED_NOT_SENT, có thể giải phóng reservation. Đã thử gửi nhưng thiếu ACK → UNKNOWN, giữ reservation. Admin hỏi nhật ký thiết bị; kết quả đã lưu được phát lại. Bằng chứng chưa thực thi chỉ được chấp nhận khi cùng epoch, đúng request ID và envelope đã hết hạn. Epoch đổi/mất checkpoint cần điều tra thủ công; không có nút ép giải phóng.
- **Khôi phục quyết định:** EXPIRED_NOT_SENT và bằng chứng reconciliation được tiếp tục xử lý sau crash trước ACK transaction.
- **HMAC SHA-256:** ký theo topic + payload trên control, status, ack, query và reconciliation. Envelope sửa nội dung/đổi topic/không ký bị chặn. OPC UA chuyển read-only để tránh đi vòng qua gateway MES. FUXA vẫn có thể xem OPC UA; điều khiển qua Cockpit đăng nhập.
- **RBAC:** backend kiểm tra quyền trên mọi thao tác, cookie HttpOnly/SameSite Strict, CSRF token cho mutation, so sánh Origin khi browser gửi Origin. PBKDF2-SHA256 600.000 vòng; session lưu hash token và hết hạn 8 giờ; logout thu hồi session. Throttling chung 30 lần login/15 phút cho demo local.
- **Audit:** ghi tài khoản, HTTP action/kết quả và các bước outbox/reconciliation. Không ghi password/token vào audit. Đây là audit trong SQLite, chưa phải kho log bất biến chống quản trị viên sửa.

## Phân quyền

| Vai trò | Xem dữ liệu | Tạo/nạp WO | Điều khiển | Tạo tài khoản, audit, đối soát |
|---|---|---|---|---|
| Khách / viewer | Có | Không | Không | Không |
| planner | Có | Có | Không | Không |
| operator | Có | Không | Có | Không |
| admin | Có | Có | Có | Có |

Đăng nhập với tài khoản trong `mes_erp/bootstrap-admin.txt`. File sinh ngẫu nhiên một lần; không nhúng thông tin đăng nhập vào frontend. Mỗi người nên dùng tài khoản riêng. Tài khoản chưa có giao diện đổi mật khẩu/khóa và SSO/MFA; thuộc đợt quản trị tiếp theo. Cần giữ riêng file bootstrap và key; không đưa vào báo cáo công khai hay Git. `.dockerignore` loại dữ liệu và bootstrap khỏi image.

## Vận hành

Chạy `start_all.bat`, hoặc chạy `initialize_g2.ps1` rồi `docker compose up -d --build`. Script khởi tạo giữ nguyên key đã có. Docker mount common và signing key read-only cho MES/simulator. Không thay key độc lập hoặc xóa checkpoint để xử lý UNKNOWN.

1. Đăng nhập admin, tạo tài khoản planner/operator nếu cần.
2. Planner tạo WO nước 500 ml số lượng nhỏ và nạp chuyền.
3. Theo dõi QUEUED → WAITING_ACK → ACKNOWLEDGED; PENDING không phải thành công thực thi.
4. Operator tạm dừng/tiếp tục; mỗi lệnh có actor và số lần gửi.
5. Nếu thấy UNKNOWN, admin chọn **Đối soát thiết bị**. Giữ nguyên dữ liệu nếu nguồn chưa đủ bằng chứng.
6. Sau completion, sổ kho có 4 dòng tiêu hao BOM và 1 dòng FG. Replay không thêm movement.

## Kiểm thử

Kết quả nghiệm thu: **34/34 kiểm thử unit/API đạt**, HTTP–MQTT E2E đạt, JavaScript syntax check đạt. Health sau triển khai: version 1.2.0, GOOD, MQTT connected, historian REACHABLE, last_error null. Đã kiểm tra đăng nhập admin và màn hình audit bằng trình duyệt; khách bị khóa nút điều khiển/tạo WO. So sánh SQLite với baseline xác nhận đơn hàng, tồn kho, stock movements và genealogy giữ nguyên; integrity_check OK, không lỗi foreign key. Bằng chứng trong `docs/audit_2026_10_14/g2_verification.json` và `g2_cockpit.png`.

Chạy từ root, dùng container và database tạm:

```powershell
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python -m unittest discover -s /workspace/mes_erp/tests -p 'test_*.py' -v
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python /workspace/mes_erp/tests/test_mqtt_e2e.py
```

Bộ E2E tạo topic UUID, DB, key, bootstrap, checkpoint và process riêng. Tạm dừng simulator test bằng SIGSTOP để gây mất ACK, restart backend khi lệnh còn PENDING, rồi SIGCONT. Kiểm tra retry, quyền bốn vai trò, CSRF, logout, restart simulator/resume và sổ kho không trùng. Không dừng broker hoặc simulator chính. Bộ unit tiêm lỗi commit, crash giữa các pha, timeout chưa gửi/đã gửi, epoch mismatch, đối soát âm/dương, lệnh đến trễ và chữ ký sửa nội dung.

## Backup và rollback

Baseline trước G2: `backups/baseline_G1_before_G2/`, gồm source G1 và `database.sqlite3` được backup bằng SQLite API, integrity_check OK. Trước rollback cần dừng MES/simulator và tạo backup **mới** của database, checkpoint và key hiện hành. Khôi phục source/compose G1 và DB baseline vào đường dẫn DB được cấu hình; restore checkpoint tương ứng nếu baseline có. Không ghép DB cũ với checkpoint đã chạy thêm. Rollback về baseline làm mất nghiệp vụ phát sinh sau baseline, vì vậy không thực hiện tự động.

## Giới hạn nghiệm thu

Đây là mô phỏng tích hợp có cơ chế tin cậy và phân quyền nền; chưa đạt tiêu chuẩn triển khai tập đoàn hoặc chứng nhận an toàn/ISA-95/IEC 62443. HMAC xác thực nhưng không mã hóa MQTT; broker vẫn anonymous, các màn hình phụ trợ chưa có cùng RBAC. Cổng compose và tài khoản phụ trợ cần hardening trước khi đưa ra mạng ngoài. Đối soát hết hạn dùng đồng hồ chung của các container trên cùng Docker host; đa thiết bị cần kiểm soát clock skew/NTP. SQLite, inbox và journal chưa có retention/archiving/HA; session và audit chưa có SSO/MFA. G3 tiếp tục nhập kho theo chứng từ, lô vật tư/WIP, routing và chất lượng.
