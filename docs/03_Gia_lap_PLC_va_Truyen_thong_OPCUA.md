# MÔ HÌNH HÓA QUÁ TRÌNH, PLC GIẢ LẬP VÀ TRUYỀN THÔNG OPC UA

## 1. Giới thiệu Dây chuyền Đóng gói & Chiết rót Tự động (Bottling Line)
Để đảm bảo đề tài có tính thực tiễn cao, hệ thống không chỉ phát sinh các số ngẫu nhiên đơn giản mà mô hình hóa một dây chuyền công nghiệp thực tế gồm 5 phân trạm nối tiếp nhau:

```
[ Trạm 1: Cấp Phôi Chai ] ──> [ Trạm 2: Chiết Rót ] ──> [ Trạm 3: Đóng Nắp ] ──> [ Trạm 4: Kiểm Định QC ] ──> [ Trạm 5: Đóng Thùng ]
       (Infeed)                   (Filling)                  (Capping)                   (Vision QC)                  (Packaging)
```

1. **Trạm 1 (Cấp phôi chai)**: Băng tải tiếp nhận vỏ chai rỗng, cảm biến quang phát hiện chai để đồng bộ nhịp nạp.
2. **Trạm 2 (Chiết rót dung dịch)**: Hệ thống van chiết rót định lượng theo thể tích Recipe (mặc định 500ml). Bồn đệm cấp dịch được giám sát nhiệt độ (24 - 30°C), áp suất bơm (2.0 - 2.5 bar), và mực bồn (tự động nạp khi dưới 20%).
3. **Trạm 3 (Đóng nắp siết lực)**: Cơ cấu vặn nắp tự động, kiểm soát lực siết (torque).
4. **Trạm 4 (Kiểm tra chất lượng bằng Camera Vision QC)**: Kiểm tra mực nước và độ khít của nắp. Mô phỏng tỷ lệ phế phẩm thực tế khoảng 1.5% (do nắp lệch hoặc thể tích nằm ngoài dung sai cho phép).
5. **Trạm 5 (Đóng thùng & Xếp Pallet)**: Tách riêng chai đạt chuẩn (Good Count) đưa vào thùng carton và đẩy chai lỗi vào khay phế phẩm (Scrap Count).

---

## 2. Máy Trạng thái Chuẩn Công nghiệp ISA-88 / PackML

Mô hình điều khiển PLC tuân thủ nghiêm ngặt máy trạng thái chuẩn **PackML (Packaging Machine Language)** theo chuẩn ISA-88:

```
                  ┌─────────────┐
                  │   STOPPED   │ (Mã: 0)
                  └──────┬──────┘
                   START │ ▲ STOP
                         ▼ │
                  ┌─────────────┐
                  │  STARTING   │ (Mã: 1)
                  └──────┬──────┘
                         ▼
       ┌──────────>┌─────────────┐<─────────┐
       │   CLEAR   │   RUNNING   │ (Mã: 2)  │ RESUME
       │   FAULT   └──────┬──────┘          │
       │                  │                 │
       │         FAULT    │ PAUSE           │
       │       INJECTION  ▼                 │
┌──────┴──────┐    ┌─────────────┐    ┌─────┴───────┐
│    FAULT    │    │  SUSPENDED  │    │  STOPPING   │ (Mã: 6)
│   (Mã: 5)   │    │   (Mã: 4)   │    └─────────────┘
└─────────────┘    └─────────────┘
```

### Bảng Định nghĩa Trạng thái:

| Mã | Trạng thái | Ý nghĩa kỹ thuật | Hành vi vật lý của hệ thống |
| :---: | :--- | :--- | :--- |
| **0** | `STOPPED` | Máy dừng hoàn toàn. | Động cơ ngắt điện, van đóng, tốc độ = 0 RPM. |
| **1** | `STARTING` | Khởi động tăng tốc. | Động cơ tăng tốc dần theo dốc (ramp-up) đạt tốc độ Recipe. |
| **2** | `RUNNING` | Vận hành sản xuất bình thường. | Băng chuyền chạy ổn định, chai được cấp, chiết rót, kiểm định và đếm sản phẩm. |
| **3** | `IDLE` | Sẵn sàng chờ lệnh. | Chuyền đang ở trạng thái không lỗi, chờ nạp lệnh sản xuất mới. |
| **4** | `SUSPENDED` | Tạm dừng có kiểm soát. | Động cơ giảm tốc dừng hẳn, giữ nguyên bộ đếm và vị trí chai trên chuyền. |
| **5** | `FAULT` | Sự cố dừng khẩn cấp / Báo động. | Đèn tháp còi đỏ kích hoạt, ghi nhận mã sự cố (ví dụ: `BOTTLE_JAM`, `E_STOP`), ngắt liên động an toàn. |
| **6** | `STOPPING` | Đang hãm dừng. | Giảm tốc theo dốc (ramp-down) về 0. |
| **7** | `COMPLETED` | Đã hoàn thành đơn hàng. | Bộ đếm đạt đủ `target_quantity`, máy tự động chuyển về nghỉ và gửi báo cáo chốt lô. |

---

## 3. Kiến trúc Cây Địa chỉ OPC UA Server

OPC UA (Open Platform Communications Unified Architecture) là tiêu chuẩn giao tiếp độc lập nền tảng, mã hóa mạnh mẽ hàng đầu cho tự động hóa nhà máy.

### Thông số kỹ thuật OPC UA Server trong dự án:
- **Giao thức**: `opc.tcp`
- **Địa chỉ Endpoint**: `opc.tcp://127.0.0.1:4841/freeopcua/server/` (hoặc `opc.tcp://0.0.0.0:4841/freeopcua/server/`)
- **Tên Namespace URI**: `http://smartfactory.iot/line1/` (Namespace Index: `ns=2`)
- **Cây Đối tượng (Address Space Node Hierarchy)**:

```
Root
└── Objects
    └── 2:PackagingLine1
        ├── Variables (Read-Only Telemetry):
        │   ├── 2:Status            (String: "RUNNING", "FAULT", ...)
        │   ├── 2:StatusCode        (Int32: 0..7)
        │   ├── 2:GoodCount         (Int32)
        │   ├── 2:ScrapCount        (Int32)
        │   ├── 2:Temperature       (Float: °C)
        │   ├── 2:Pressure          (Float: bar)
        │   ├── 2:MotorSpeed        (Float: RPM)
        │   └── 2:TankLevel         (Float: %)
        │
        └── Variables (Writable Control Faceplate):
            ├── 2:Command           (String: ghi "START", "STOP", "RESET", ...)
            └── 2:SpeedSetpoint     (Float: ghi tốc độ mong muốn)
```

### Khả năng Tích hợp Phần cứng thật:
Bất kỳ phần mềm SCADA nào (FUXA, Ignition, Siemens WinCC, Wonderware InTouch) hay OPC Client (UaExpert, Python OPC UA Client) đều có thể kết nối trực tiếp đến endpoint này để đọc dữ liệu và ghi lệnh điều khiển một cách tức thì.
Khi lắp đặt PLC thật (ví dụ Siemens S7-1500 tích hợp sẵn OPC UA Server), kỹ sư chỉ cần đổi Endpoint IP trong file cấu hình sang địa chỉ IP thực của PLC mà không cần viết lại bất kỳ dòng code xử lý dữ liệu nào của tầng trên.
