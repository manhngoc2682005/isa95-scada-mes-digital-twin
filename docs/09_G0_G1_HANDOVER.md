# Bàn giao nâng cấp G0–G1 · 14/10/2026

Đợt nâng cấp đầu tiên tập trung tính đúng và khả năng kiểm chứng của một execution trên chuyền PET. Chưa hoàn thành toàn bộ lộ trình G0–G5.

## Đã triển khai

- Module `mes_erp/production.py`: transaction SQLite `BEGIN IMMEDIATE`, FK, khóa một execution/chuyền, dự trữ vật tư theo BOM, sổ giao dịch kho, completion idempotent, genealogy từ cùng dữ liệu tiêu hao.
- BOM nước và trà riêng. Chặn sản phẩm lon trên chuyền PET chưa có ghép mí. Vật tư mới được tạo với số dư 0; không tự thêm hàng vào kho thật để chạy demo.
- Dispatch một thông điệp chứa recipe/order/execution thay cho ba message độc lập. Có command ID, expiry, phản hồi ACKNOWLEDGED/REJECTED từ simulator; API trả 202 PENDING, không nói máy đã chạy khi mới publish.
- Snapshot execution có sequence, identity, counter và thời gian tích lũy. Bản tin trùng/lùi bị loại; backend khôi phục dữ liệu từ DB và snapshot retained.
- Simulator tích lũy chu kỳ từng chai; phế phẩm tính trên chai. Seed riêng cho quality, không phụ thuộc random cảm biến. Checkpoint được ghi trước khi publish; restart đang chạy chuyển SUSPENDED và cần RESUME.
- RESET giữ nguyên execution/counter; CLEAR_FAULT không giải phóng E-stop. Nút E-stop chỉ là mô phỏng phần mềm, không thay thế mạch an toàn thiết bị thật.
- OEE dùng ideal cycle của sản phẩm và thời gian execution; chưa có lịch ca. Không còn OEE lô cố định 85%. KPI chưa có mẫu số hiện N/A.
- Giao diện có trạng thái nguồn dữ liệu, tuổi dữ liệu, lịch sử command, số dư giữ/khả dụng, sổ kho và nhãn lịch sử chưa đối soát. What-if lấy target hiện hành, kiểm tra giới hạn tốc độ và ghi rõ là ước tính đơn giản.
- Bỏ reject ngẫu nhiên 8% ở cảnh 3D. Cảnh hiện minh họa chuyển động; tracking từng chai và multi-station thuộc G3–G4.
- Khóa phiên bản dependency trực tiếp theo container đã kiểm thử; chưa phải lockfile toàn bộ phụ thuộc gián tiếp.

## Chính sách nghiệp vụ G1

Dự trữ số lượng thử = `ceil(target_good × 1.10)`. Mỗi chai đã thử tiêu hao đầy đủ một bộ BOM, kể cả chai lỗi. Đây là chính sách backflush cuối lệnh, chưa mô hình hóa tiêu hao theo từng công đoạn. Khi vượt ngân sách vật tư hoặc mức bồn quá thấp, simulator dừng lỗi; không ép tồn về 0 và không tự refill vô hạn.

Một execution chưa hoàn tất giữ máy và reservation. Pending command bị mất trước giao hàng không tự được hủy vì chưa biết máy có thực thi hay không. Durable outbox/retry, công cụ đối soát/hủy WIP, phân quyền và lịch ca vẫn là công việc G2–G3. Không xóa DB/checkpoint để giải phóng máy.

## Dữ liệu cũ và bản sao lưu

Baseline ở `backups/baseline_20261014_G0/`. File `database.sqlite3` được tạo bằng SQLite backup API và kiểm tra `integrity_check`; dùng file này khi khôi phục, không dùng bản `.db` copy thô trong thư mục mã nguồn backup.

Migration v2 giữ số dư cũ dưới movement `OPENING_UNVERIFIED`; không suy đoán sửa sai lịch sử. Các WO cũ IN_PROGRESS/PAUSED được chuyển `RECONCILIATION_REQUIRED` và có audit record. Lô cũ hiển thị chưa đối soát, không còn trình bày 85% cũ như số đã xác minh.

Đã thử restore baseline vào SQLite tạm, chạy migration, xác minh toàn vẹn và số dư cũ không đổi. Đây là kiểm chứng backup DB và migration, chưa phải khôi phục toàn bộ Docker/historian.

Khôi phục thủ công nếu cần rollback: dừng riêng MES và simulator; sao lưu trạng thái mới; khôi phục mã `mes_erp`, `simulator`, Dockerfile và compose từ baseline; thay DB bằng `database.sqlite3` nhất quán; khởi động lại bản cũ. Không chạy đồng thời hai phiên simulator/MES dùng cùng client ID. Rollback sẽ quay về lỗi nghiệp vụ đã ghi trong báo cáo; chỉ dùng khi cần phục hồi baseline.

## Chạy và kiểm thử

Kết quả ngày 14/10/2026: 17 kiểm thử lõi/migration/restore + 5 kiểm thử API đều đạt. Kịch bản HTTP–MQTT cách ly đạt sau phiên bản sửa cuối backend/simulator. Python compile và JavaScript syntax checks đạt. Đã restart `simulator` và `mes_erp`; API báo v1.1.0, data_quality GOOD, MQTT connected, historian REACHABLE, last_error null. Cockpit xác nhận OEE N/A khi chưa có execution, lô cũ ghi chưa đối soát, không có nút dispatch trên hai WO cần đối soát; không có lỗi console trong lần quan sát. Không tạo WO thử hoặc ghi stock movement sản xuất lên DB vận hành trong đợt kiểm thử.

Hệ thống đang dùng bind mount nên thay đổi Python cần restart `simulator` và `mes_erp`. Không cần rebuild để dùng code mới khi các phiên bản thư viện trong image đã khớp. Khi dựng máy mới, dùng `docker compose up -d --build`.

Kiểm thử lõi (Python 3.11+, standard library):

```powershell
python mes_erp/tests/test_foundation.py
```

Kiểm thử API với transport giả:

```powershell
docker compose exec -T mes_erp python /app/tests/test_api_guards.py
```

Kiểm thử HTTP/MQTT cách ly:

```powershell
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python /workspace/mes_erp/tests/test_mqtt_e2e.py
```

Test tạo DB/checkpoint tạm, topic MQTT UUID riêng và client ID riêng, không ghi historian hay điều khiển namespace sản xuất. Kiểm tra ACK, validation, khóa dispatch, restart backend, restart simulator/resume, completion và ledger; restart lần nữa không cộng kho lặp; stale source chặn control 503. Các topic retained của test được xóa trong namespace test khi kết thúc.

## Demo tương tác

1. Mở `http://localhost:8050`, đợi nguồn dữ liệu GOOD.
2. Tạo WO mới cho `PROD_WATER_500`, số lượng 12 hoặc 30 và ngày giao hợp lệ.
3. Nạp vào chuyền; quan sát PENDING → ACKNOWLEDGED, dự trữ vật tư, actual count cập nhật vào bảng WO.
4. PAUSE/RESUME hoặc tạo lỗi/xóa lỗi/START; OEE theo execution thay đổi và downtime không cộng hai lần.
5. Khi COMPLETED, xem đúng thành phẩm nước tăng, bốn dòng BOM giảm theo số đã thử, reservation về 0, có một genealogy và năm movement.

Giới hạn còn lại: chưa RBAC/audit người dùng, chưa durable outbox, chưa phân tích lịch sử alarm đầy đủ, chưa material lots/QC hold-release, chưa nhiều trạm/WIP, chưa lịch ca và chưa ERP từ đơn khách hàng đến shipment. FUXA/Grafana chưa được nghiệm thu toàn bộ màn hình trong đợt này. Không tuyên bố đáp ứng đầy đủ ISA-95/PackML hoặc đạt chuẩn hệ thống sản xuất thật.
