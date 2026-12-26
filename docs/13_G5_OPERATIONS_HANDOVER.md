# G5 · Bộ công cụ vận hành và nghiệm thu

Cập nhật 17/10/2026, Asia/Saigon. Cockpit/API giữ phiên bản 1.4.0; đợt này bổ sung công cụ vận hành G5, không đổi các quy tắc nghiệp vụ G0–G4.

## Trạng thái nghiệm thu

| Hạng mục | Bằng chứng / phạm vi |
|---|---|
| Hồi quy G1–G5 | 61/61 unit/API tests PASS trong container |
| Khôi phục trên Windows | 5/5 recovery tests PASS |
| Backup thực | MES + simulator cùng dừng, SQLite backup API, checkpoint, source/config và signing key; checksum SHA-256 và integrity/FK kiểm tra |
| Restore thực | Khôi phục vào staging mới, không ghi đè môi trường đang chạy; đối chiếu hash từng file |
| Lệnh đang chạy | Fixture cách ly: giữ epoch/WIP/dự trữ, restart SUSPENDED, RESUME hoàn tất, completion lặp 10 lần vẫn chỉ 5 movement |
| Tải HTTP ngắn | 6 client, 120 giây thời gian thực, chỉ GET; số đo tại `audit_2026_10_17/http_load_120s.json` |
| AT17 vận hành 2 giờ + CPU/RAM/backlog | **Chưa nghiệm thu**; phép đo ngắn không thay thế |
| Máy sạch / toàn bộ dịch vụ phụ trợ | **Chưa chạy nghiệm thu** |

Đối chiếu hiện trạng tại `audit_2026_10_17/recovery_verification.json`. Script so sánh bảo toàn chỉ phù hợp ngay sau backup, trước khi người dùng tạo nghiệp vụ mới. Chênh lệch sau một giao dịch hợp lệ không tự có nghĩa là hỏng dữ liệu.

Kết quả đo ngày 17/10: 120,08 giây, 1.322 request, không lỗi HTTP, không mẫu STALE. P95 status 32 ms, OEE/orders/alarms/analytics 47 ms, trend 141 ms; max toàn phép đo 266 ms. Đây là dữ liệu demo hiện có, chuyền IDLE, không phải thông lượng của một ca sản xuất. Restore khớp hash toàn bộ 69 file của bundle tại thời điểm tạo; 19 bảng nghiệp vụ/tài khoản giữ nguyên, integrity OK và FK không lỗi. Source toolkit tiếp tục được hoàn thiện sau mốc backup; gói source bàn giao chứa bản cuối.

## Backup lõi có dừng nhất quán

```powershell
.\operations\backup_core.ps1 -Python 'C:\duong-dan\python.exe'
```

Script nhớ các dịch vụ đang chạy, dừng MES/simulator, sao lưu và kiểm tra, sau đó khởi động lại đúng các dịch vụ trước đó trong `finally`. Các dịch vụ khác không bị dừng. Nếu lệnh đang chạy, simulator khởi động lại ở SUSPENDED; operator kiểm tra rồi RESUME qua gateway bình thường. Không tự phát lệnh RESUME sau backup.

Mặc định tạo `backups/core_yyyyMMdd_HHmmss`. Có thể truyền `-Destination` trỏ đến thư mục chưa tồn tại. Python dùng thư viện chuẩn, không cần FastAPI trên host. Không dùng trực tiếp `recovery.py create --quiesced` khi hai tiến trình còn ghi dữ liệu; cờ này là xác nhận của người gọi, không tự dừng dịch vụ.

Bundle gồm SQLite, checkpoint/RNG/command cache, source, cấu hình lõi, key HMAC và bootstrap nếu có. Đây là **backup riêng tư có credential/session**, không phải ZIP để chia sẻ. SHA-256 phát hiện thay đổi ngoài manifest, không phải chữ ký bảo đảm nguồn gốc và không mã hóa dữ liệu.

Không sao lưu InfluxDB/Grafana/FUXA/Node-RED historical volumes hoặc broker retained data. Chỉ config Mosquitto và provisioning Grafana được đưa vào phần nguồn. Muốn khôi phục toàn bộ 7 dịch vụ phải bổ sung backup riêng cho các volume đó.

## Xác minh và phục hồi vào staging

```powershell
python operations/recovery.py verify backups/core_yyyyMMdd_HHmmss
python operations/recovery.py restore backups/core_yyyyMMdd_HHmmss --destination backups/drills/restore_01
```

Restore bắt buộc thư mục mới, từ chối checksum sai, đường dẫn thoát root hoặc target đã tồn tại. Không tự chạy stack hoặc đổi database live. Để chuyển sang bản phục hồi: giữ bản hiện tại, dừng stack gốc trước, kiểm tra manifest/DB/checkpoint, rồi mới đưa thư mục phục hồi vào vận hành. Không chạy đồng thời hai Compose stack dùng cùng container name, port và MQTT client/topic. Lần khởi động đầu cần kiểm tra source freshness, epoch, WIP, outbox UNKNOWN và giao dịch kho; dùng đối soát G2 khi chưa biết lệnh đã được máy nhận.

Bundle thực đã tạo trong đợt này: `backups/core_G5_20261017`; staging: `backups/drills/G5_20261017`. Hai thư mục này giữ riêng tư và không nằm trong gói mã nguồn.

## Đo tải có giới hạn và bằng chứng rõ ràng

```powershell
python operations/load_probe.py --seconds 120 --clients 6 --interval 0.5 --output docs/audit_2026_10_17/http_load_120s_repeat.json
python operations/load_probe.py --seconds 7200 --clients 6 --interval 0.5 --output docs/audit_2026_10_17/http_load_2h.json
```

Tool chỉ cho localhost, 1–32 client, GET status/OEE/orders/alarms/trends/analytics. Mỗi client nghỉ ít nhất 0.1s; mặc định 0.5s sau mỗi request, do đó đây là closed-loop load. Báo cáo số request, lỗi, mẫu STALE, p95 và max cho từng endpoint, thời lượng thực. Điều kiện PASS của probe: không lỗi HTTP, không mẫu STALE và p95 từng endpoint ≤2.000 ms. `full_AT17` luôn false: riêng probe không đo sản xuất, CPU/RAM, backlog hoặc latency render trong trình duyệt.

Để nghiệm thu AT17 cần thêm ca sản xuất liên tục 2 giờ trong môi trường demo riêng, ghi tài nguyên định kỳ, theo dõi outbox/UNKNOWN, tình huống mất broker, kiểm tra kho/QC/WIP sau chạy và tổng hợp báo cáo. Chưa có kết quả đó trong đợt này.

## Đóng gói bàn giao mã nguồn

```powershell
python operations/package_source.py . releases/SCADA_MES_ERP_G5_handover_20261017.zip
```

Gói theo allowlist source/config/docs Markdown. Loại database, checkpoint, bootstrap, runtime signing key, cache và dữ liệu volume; có `SOURCE_MANIFEST.json`, CRC/hash kiểm tra. Timestamps ZIP được cố định để cùng source cho cùng SHA-256. Gói dành cho demo local, vẫn dùng cấu hình demo của các dịch vụ phụ trợ; chưa phải cấu hình an toàn để công khai Internet.

Máy nhận: giải nén, cài Docker Desktop Linux containers, đọc README, chạy `initialize_g2.ps1` để sinh key mới rồi `docker compose up -d --build`. Không tái sử dụng credential/key của bundle riêng tư. Cần Internet để tải image/dependency nếu máy chưa có cache. Quy trình này đã được chuẩn bị nhưng chưa được kiểm chứng trên máy sạch.

## Kiểm thử lại

```powershell
docker compose run --rm --no-deps -v "${PWD}:/workspace" mes_erp python -m unittest discover -s /workspace/mes_erp/tests -p 'test_*.py' -v
python -m unittest discover -s mes_erp/tests -p test_g5_recovery.py -v
```

Test Windows phát hiện và đã sửa vòng đời SQLite connection trong công cụ backup: `sqlite3.Connection` context chỉ commit/rollback, không đóng handle; công cụ dùng `contextlib.closing` để không khóa file khi khôi phục/dọn fixture.
