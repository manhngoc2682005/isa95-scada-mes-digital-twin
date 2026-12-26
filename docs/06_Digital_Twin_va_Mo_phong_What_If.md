# DIGITAL TWIN VÀ MÔ HÌNH MÔ PHỎNG GIẢ ĐỊNH "WHAT-IF"

## 1. Định nghĩa Digital Twin trong Đề tài
Khác với khái niệm đồ họa 3D trực quan thông thường, **Digital Twin (Bản sao số)** trong môi trường công nghiệp sản xuất là một mô hình toán học và logic thời gian thực (Real-time Mathematical & Semantic Shadow):
- Luôn nhận các dòng sự kiện từ dây chuyền vật lý để duy trì trạng thái tương đương (Reported State).
- So sánh liên tục trạng thái thực tế với trạng thái mục tiêu kế hoạch (Desired State).
- Cho phép chạy các kịch bản mô phỏng giả định (**"What-If" Analysis**) nhằm đưa ra dự báo và khuyến nghị điều chỉnh cho người quản lý trước khi áp dụng xuống nhà máy thật.

---

## 2. Đo lường Độ lệch Kế hoạch vs Thực tế (Planned vs Actual Variance)

Hệ thống Digital Twin liên tục tính toán độ lệch:
1. **Độ lệch sản lượng ($\Delta Q$)**:
   $$\Delta Q = Q_{\text{target}} - Q_{\text{actual}}$$
   - $\Delta Q > 0$: Đơn hàng chưa đạt chỉ tiêu, cần tiếp tục sản xuất.
   - $\Delta Q \le 0$: Đơn hàng đã đạt hoặc vượt chỉ tiêu kế hoạch.

2. **Dự báo thời điểm hoàn thành (Estimated Time to Complete - ETC)**:
   $$\text{ETC} = \text{Current Time} + \frac{\Delta Q}{V_{\text{actual}}}$$
   Trong đó $V_{\text{actual}}$ là tốc độ chạy thực tế hiện thời của dây chuyền (chai/phút).
   Nếu máy đang ở trạng thái dừng (`FAULT`, `SUSPENDED`), hệ thống cảnh báo cảnh báo tiến độ bị đóng băng.

---

## 3. Thuật toán Mô phỏng Kịch bản Giả định "What-If"

Trên giao diện Web Cockpit (`http://localhost:8050`), người quản lý có thể kích hoạt tính năng **Mô phỏng Kịch bản Giả định**:

### 3.1. Bài toán đặt ra:
*"Giả sử trạm đóng nắp bị kẹt chai hoặc quá nhiệt bồn chứa dẫn đến dây chuyền phải dừng sửa chữa trong $T_{\text{down}}$ phút. Đơn hàng hiện tại sẽ bị trễ bao nhiêu lâu so với cam kết? Và nếu muốn bù kịp tiến độ để giao hàng đúng giờ, dây chuyền cần phải tăng tốc độ lên bao nhiêu chai/phút?"*

### 3.2. Thuật toán xử lý:
1. **Đầu vào (Input)**:
   - Số lượng sản phẩm còn lại cần hoàn thành: $N_{\text{rem}} = Q_{\text{target}} - Q_{\text{produced}}$.
   - Tốc độ kế hoạch tiêu chuẩn: $V_{\text{plan}}$ (chai/phút).
   - Thời gian dừng sự cố giả lập: $T_{\text{down}}$ (phút).
2. **Tính thời gian tiêu chuẩn dự kiến**:
   $$T_{\text{std}} = \frac{N_{\text{rem}}}{V_{\text{plan}}}$$
3. **Tính thời gian sau sự cố**:
   $$T_{\text{delayed}} = T_{\text{std}} + T_{\text{down}}$$
4. **Tính tốc độ bù tiến độ ($V_{\text{recover}}$)**:
   Nếu thời gian còn lại trong ca cho phép chạy bù:
   $$T_{\text{avail}} = T_{\text{std}} - T_{\text{down}}$$
   - Nếu $T_{\text{avail}} > 0$:
     $$V_{\text{recover}} = \frac{N_{\text{rem}}}{T_{\text{avail}}}$$
     Hệ thống đưa ra khuyến nghị: *"Cần tăng tốc độ băng chuyền từ $V_{\text{plan}}$ lên $V_{\text{recover}}$ chai/phút để hoàn thành đúng hạn kế hoạch."*
   - Nếu $T_{\text{avail}} \le 0$ (Thời gian dừng máy quá dài):
     Hệ thống đưa ra khuyến nghị: *"Thời gian sự cố vượt quá dung sai của ca sản xuất. Không thể bù kịp bằng cách tăng tốc độ máy (tránh nguy cơ mất an toàn và tăng tỷ lệ phế phẩm). Khuyến nghị hệ thống ERP tự động đề xuất dời lịch giao hàng hoặc bố trí tăng ca."*

Kết quả mô phỏng được trả về ngay lập tức qua API `/api/digitaltwin/whatif` và hiển thị trực quan trên giao diện Cockpit.

---

## 4. Module Mô phỏng 3D Dây chuyền & Nhà máy Thời gian thực (3D WebGL Digital Twin)

Nhằm giải quyết triệt để hạn chế thiếu thốn phần cứng vật lý trong môi trường nghiên cứu và bảo vệ đồ án, hệ thống tích hợp **Module Mô phỏng 3D Digital Twin thời gian thực** xây dựng trên nền tảng **Three.js WebGL**, cho phép Hội đồng đánh giá có cái nhìn sống động, chân thực 100% như đang đứng trực tiếp tại phân xưởng sản xuất:

### 4.1. Không gian Nhà máy Số 3D (Smart Factory Floor):
- **Sàn bê tông Epoxy công nghiệp**: Bề mặt phản chiếu ánh sáng và lưới tọa độ kỹ thuật.
- **Hệ thống phân định an toàn (Safety Zoning)**: Vạch kẻ viền an toàn màu vàng (`#ffb300`) bao quanh toàn bộ khu vực làm việc của máy móc, kèm các dải sọc cảnh báo nguy hiểm tại vị trí chuyển động.
- **Kết cấu hạ tầng nhà xưởng**: 4 cột thép chịu lực kích thước lớn có đệm chân chống va đập, tủ điện điều khiển trung tâm PLC / SCADA trang bị màn hình hiển thị số liệu.

### 4.2. Mô hình Động học 5 Phân trạm Sản xuất (Kinematic Stations):
1. **Trạm 1: Cấp phôi chai (Infeed Rotary Table)**: Bàn xoay inox đường kính 3m quay tròn theo tốc độ biến tần, nạp các vỏ chai rỗng trong suốt lên băng tải.
2. **Trạm 2: Chiết rót tự động (Rotary Liquid Filling)**: Khung vòm inox, bồn đệm dịch có ống thủy hiển thị thể tích nước thay đổi theo `tank_level`, cụm 4 vòi chiết rót hạ piston định lượng và hiệu ứng dòng tia chất lỏng (cyan liquid stream) bơm đầy nước vào chai khi đi qua.
3. **Trạm 3: Đóng nắp siết lực (Automated Capping)**: Phễu nắp hình nón, máng cấp nắp tự động và đầu vặn nắp xoay tròn đồng bộ, ép chặt nắp chai vào cổ chai.
4. **Trạm 4: Kiểm định ngoại quan Vision QC & Loại phế phẩm (Reject Diverter)**: Hầm quang học tối, chùm tia quét laser xanh kiểm tra mực nước và độ khít của nắp. Khi phát hiện chai lỗi (phế phẩm mô phỏng ngẫu nhiên):
   - Chùm tia laser lập tức đổi sang màu **ĐỎ**.
   - Cần gạt khí nén (**Pneumatic Reject Pusher**) lập tức phóng ra và gạt chai lỗi văng vào thùng phế phẩm màu đỏ bên cạnh dây chuyền!
5. **Trạm 5: Đóng thùng & Xếp Pallet (Case Packer)**: Bàn tích lũy, các thùng carton đựng 12 chai và cánh tay robot chuyển động gắp sản phẩm hoàn chỉnh vào thùng.

### 4.3. Đèn tháp Cảnh báo Công nghiệp (3-Tier Andon Signal Tower):
- Khi dây chuyền `RUNNING`: Đèn xanh lục sáng rực.
- Khi máy `IDLE` hoặc `SUSPENDED`: Đèn vàng cam sáng.
- Khi xảy ra sự cố `FAULT` hoặc `E_STOP`: Đèn đỏ chớp nháy Strobe liên tục, đèn pha đỏ quét sáng toàn bộ khu vực kẹt chai, báo hiệu cho người vận hành.

### 4.4. Tính năng Tương tác Trực quan Phục vụ Báo cáo:
- **Tương tác 3D tự do**: Xoay 360° bằng chuột trái, Zoom con lăn chuột, Trượt góc nhìn bằng chuột phải.
- **7 Góc quay Camera thiết lập sẵn (Camera Presets)**: Toàn cảnh dây chuyền, Trạm 1 Cấp phôi, Trạm 2 Chiết rót, Trạm 3 Đóng nắp, Trạm 4 Vision QC, Trạm 5 Đóng thùng, và Góc nhìn Người vận hành.
- **Nhấp chuột Tra cứu Máy (Click-to-Inspect)**: Người dùng bấm trực tiếp vào bất kỳ cỗ máy nào trong không gian 3D để hiển thị bảng thông số Hologram thời gian thực (Trạng thái, Tốc độ, Nhiệt độ, Áp suất, Mức bồn).
- **Chế độ Toàn màn hình (⛶ PHÓNG TO)**: Mở rộng mô hình 3D toàn màn hình, hỗ trợ trình chiếu tối đa trên máy chiếu hoặc màn hình hội trường.
- **Chạy hoàn toàn Offline**: Thư viện Three.js và OrbitControls được lưu trữ cục bộ trong thư mục `mes_erp/static/libs/`, không phụ thuộc vào kết nối internet khi bảo vệ đồ án.
