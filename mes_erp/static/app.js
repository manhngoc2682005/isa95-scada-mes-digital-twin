// Bộ điều khiển giao diện Bảng điều hành Sản xuất tích hợp

let currentOrderId = "WO-2026-001";
let currentProduct = "PROD_WATER_500";
let plannedTarget = 500;
let liveData = {};
let identity = {username:null,role:'viewer',csrf:null};

const VI_MAP = {
  // Trạng thái máy & PackML
  IDLE: 'Chờ lệnh',
  STARTING: 'Đang khởi động',
  RUNNING: 'Đang vận hành',
  SUSPENDED: 'Tạm dừng',
  STOPPING: 'Đang giảm tốc',
  STOPPED: 'Đã dừng',
  FAULT: 'Sự cố dừng máy',
  COMPLETED: 'Đã hoàn thành',
  COMPLETE: 'Hoàn tất',
  EXECUTE: 'Đang thực thi',
  HELD: 'Dừng giữ lỗi',
  ABORTED: 'Dừng khẩn cấp',
  UNKNOWN: 'Chưa xác định',

  // Trạm & Trạng thái trạm
  INFEED: 'Trạm 01 · Cấp phôi',
  FILLING: 'Trạm 02 · Chiết rót',
  CAPPING: 'Trạm 03 · Đóng nắp',
  QC: 'Trạm 04 · Kiểm tra CL',
  PACKING: 'Trạm 05 · Đóng thùng',
  PROCESSING: 'Đang gia công',
  BLOCKED: 'Đầy đệm (Chặn)',
  STARVED: 'Chờ phôi',

  // Trạng thái đơn hàng, lô & thực thi
  PLANNED: 'Đã lập kế hoạch',
  DISPATCHING: 'Đang nạp lệnh',
  IN_PROGRESS: 'Đang sản xuất',
  PAUSED: 'Tạm dừng',
  REJECTED: 'Từ chối / Loại bỏ',
  RECONCILIATION_REQUIRED: 'Cần đối soát',
  OPEN: 'Đang mở',
  CLOSE: 'Đóng',
  CLOSED: 'Đã đóng',
  HOLD: 'Tạm giữ chờ kiểm',
  RELEASED: 'Đạt (Cho phép dùng)',
  PART_SHIPPED: 'Giao một phần',
  SHIPPED: 'Đã giao đủ',
  BLOCKED_INCOMPATIBLE_LINE: 'Chặn (Khác dây chuyền)',

  // Nguồn gốc & Giao dịch kho & Đơn vị
  RECEIPT: 'Nhập mua mới',
  PRODUCTION: 'Sản xuất tại xưởng',
  OPENING_UNVERIFIED: 'Tồn đầu kỳ chưa kiểm',
  CONSUMPTION: 'Xuất tiêu hao SX',
  PRODUCTION_RECEIPT: 'Nhập kho thành phẩm',
  PURCHASE_RECEIPT: 'Nhập kho vật tư',
  SHIPMENT: 'Xuất giao khách',
  liters: 'lít',
  pieces: 'cái',
  labels: 'nhãn',
  bottles: 'chai',
  cans: 'lon',

  // Lệnh điều khiển & Trạng thái gửi lệnh
  DISPATCH: 'Nạp lệnh sản xuất',
  START: 'Chạy chuyền',
  PAUSE: 'Tạm dừng',
  RESUME: 'Tiếp tục chạy',
  STOP: 'Dừng máy',
  RESET: 'Đặt lại máy',
  E_STOP: 'Dừng khẩn cấp',
  INJECT_FAULT: 'Mô phỏng lỗi chuyền',
  CLEAR_FAULT: 'Xóa sự cố chuyền',
  INJECT_STATION_FAULT: 'Mô phỏng lỗi trạm',
  CLEAR_STATION_FAULT: 'Khôi phục lỗi trạm',
  PENDING: 'Chờ xác nhận',
  ACKNOWLEDGED: 'Đã xác nhận',
  QUEUED: 'Đang xếp hàng gửi',
  WAITING_ACK: 'Chờ máy phản hồi',
  EXPIRED_NOT_SENT: 'Hết hạn chưa gửi',
  LEGACY: 'Lịch sử cũ',

  // Chất lượng dữ liệu & Lưu trữ lịch sử & Mức cảnh báo
  GOOD: 'Tốt',
  STALE: 'Dữ liệu cũ',
  FINAL: 'Đã chốt sổ',
  NO_EXECUTION: 'Chưa có lần chạy',
  OK: 'Hoạt động tốt',
  REACHABLE: 'Đã kết nối',
  UNAVAILABLE: 'Mất kết nối',
  NOT_INSTALLED: 'Chưa cài đặt',
  WARNING: 'Cảnh báo',
  HIGH: 'Nghiêm trọng',

  // Chế độ vệ sinh đường ống & Nguyên nhân lỗi
  READY: 'Sẵn sàng chạy ngay',
  NONE: 'Không áp dụng',
  HOT_WATER_RINSE: 'Tráng nước nóng',
  SANITIZE_AND_PURGE: 'Khử trùng & xả ống',
  WARM_RINSE: 'Tráng nước ấm',
  FULL_CAUSTIC_CIP: 'Vệ sinh hóa chất 3 bước',
  STANDARD_CIP: 'Vệ sinh tiêu chuẩn',
  BOTTLE_JAM: 'Kẹt chai trên băng tải',
  EMERGENCY_STOP: 'Nhấn nút dừng khẩn cấp',
  MATERIAL_LIMIT: 'Hết ngân sách vật tư / cạn bồn',
  RESTART_REQUIRES_RESUME: 'Khởi động lại - chờ lệnh tiếp tục',
  OVERHEAT: 'Quá nhiệt',
  SENSOR_ERROR: 'Lỗi cảm biến',

  // Vai trò & Nghiệp vụ nhật ký
  viewer: 'Giám sát',
  planner: 'Kế hoạch',
  operator: 'Vận hành',
  admin: 'Quản trị',
  warehouse: 'Thủ kho',
  quality: 'Kiểm định CL',
  maintenance: 'Bảo trì',
  system: 'Hệ thống',
  anonymous: 'Khách chưa đăng nhập',
  SALES_ORDER: 'Tạo đơn khách hàng',
  PLAN: 'Lập lệnh sản xuất',
  SHIFT_OPEN: 'Mở ca sản xuất',
  SHIFT_CLOSE: 'Đóng ca sản xuất',
  CHANGEOVER: 'Xác nhận đổi mặt hàng',
  MAINTENANCE_OPEN: 'Mở phiếu bảo trì',
  MAINTENANCE_CLOSE: 'Đóng phiếu bảo trì',
  LOT_RESERVATION: 'Giữ chỗ lô vật tư',
  QC_RELEASED: 'Duyệt Đạt lô hàng',
  QC_HOLD: 'Tạm giữ lô hàng',
  QC_REJECTED: 'Loại bỏ lô hàng',
  ALARM_ACK: 'Xác nhận cảnh báo',

  // Danh mục Sản phẩm & Nguyên vật liệu / Thành phẩm
  PROD_WATER_500: 'Nước khoáng thiên nhiên 500ml',
  PROD_ENERGY_330: 'Nước tăng lực lon 330ml',
  PROD_TEA_450: 'Trà xanh đóng chai 450ml',
  RM_WATER_BULK: 'Nước tinh khiết bồn trung gian',
  RM_TEA_BULK: 'Dịch trà xanh đã pha',
  RM_ENERGY_BULK: 'Dịch nước tăng lực',
  RM_PET_BOTTLE_500: 'Vỏ chai PET 500ml',
  RM_PET_BOTTLE_450: 'Vỏ chai PET 450ml',
  RM_CAN_330: 'Vỏ lon nhôm 330ml',
  RM_CAP_28MM: 'Nắp chai tiêu chuẩn 28mm',
  RM_CAN_LID: 'Nắp lon ghép mí',
  RM_LABEL_WATER: 'Cuộn nhãn Nước khoáng 500ml',
  RM_LABEL_TEA: 'Cuộn nhãn Trà xanh 450ml',
  RM_LABEL_ENERGY: 'Cuộn nhãn Nước tăng lực 330ml',
  FG_WATER_500: 'Thành phẩm Nước khoáng 500ml',
  FG_TEA_450: 'Thành phẩm Trà xanh 450ml',
  FG_ENERGY_330: 'Thành phẩm Nước tăng lực 330ml',

  // Mã cảnh báo, sự kiện đồng bộ & chứng từ hệ thống
  LINE_FAULT: 'Sự cố dừng dây chuyền',
  SOURCE_STALE: 'Mất kết nối dữ liệu thiết bị',
  STATION_INFEED: 'Sự cố Trạm 01 · Cấp phôi',
  STATION_FILLING: 'Sự cố Trạm 02 · Chiết rót',
  STATION_CAPPING: 'Sự cố Trạm 03 · Đóng nắp',
  STATION_QC: 'Sự cố Trạm 04 · Kiểm tra CL',
  STATION_PACKING: 'Sự cố Trạm 05 · Đóng thùng',
  ENQUEUED: 'Đưa vào hàng đợi gửi',
  EXPIRED: 'Hết hạn chờ phản hồi',
  EPOCH_MISMATCH: 'Đổi phiên nhật ký thiết bị',
  RECONCILIATION_REQUESTED: 'Gửi yêu cầu đối soát',
  RECONCILIATION_WAIT: 'Chờ bằng chứng đối soát',
  RECONCILIATION_EVIDENCE: 'Nhận kết quả đối soát',
  LOGIN: 'Đăng nhập thành công',
  LOGIN_FAILED: 'Đăng nhập thất bại',
  MIGRATION_V2: 'Khởi tạo tồn đầu kỳ',
  MIGRATION_G3: 'Khởi tạo lô tồn đầu kỳ',
  'PET-5ST-V1': 'Quy trình chiết chai 5 trạm',
  DEVICE_JOURNAL_CHANGED: 'Nhật ký thiết bị đã sang phiên mới',
  STALE_COMMAND_SEQUENCE: 'Thứ tự lệnh đã cũ',
  RECONCILED_NOT_EXECUTED: 'Đối soát xác nhận lệnh chưa chạy'
};

const SHORT_ITEM_VI = {
  RM_WATER_BULK: 'Nước tinh khiết',
  RM_TEA_BULK: 'Dịch trà xanh',
  RM_ENERGY_BULK: 'Dịch tăng lực',
  RM_PET_BOTTLE_500: 'Vỏ chai PET 500ml',
  RM_PET_BOTTLE_450: 'Vỏ chai PET 450ml',
  RM_CAN_330: 'Vỏ lon 330ml',
  RM_CAP_28MM: 'Nắp chai 28mm',
  RM_CAN_LID: 'Nắp lon',
  RM_LABEL_WATER: 'Nhãn Nước khoáng 500ml',
  RM_LABEL_TEA: 'Nhãn Trà xanh 450ml',
  RM_LABEL_ENERGY: 'Nhãn Nước tăng lực',
  FG_WATER_500: 'TP Nước khoáng 500ml',
  FG_TEA_450: 'TP Trà xanh 450ml',
  FG_ENERGY_330: 'TP Nước tăng lực 330ml'
};

function viCode(value) {
  if (value == null || value === '') return '—';
  const s = String(value);
  if (VI_MAP[s]) return VI_MAP[s];
  if (s.startsWith('OPENING-')) {
    const item = s.slice(8);
    return 'Lô đầu kỳ · ' + (SHORT_ITEM_VI[item] || VI_MAP[item] || item);
  }
  if (s.startsWith('FG-') && s.length > 12) return 'Lô TP · ' + s.slice(3, 11);
  if (s.startsWith('LOT-') && s.length > 13) return 'Lô SX · ' + s.slice(4, 12);
  if (s.startsWith('RCPT-')) return 'Phiếu nhập · ' + s.slice(5);
  if (s.startsWith('SHIP-')) return 'Phiếu giao · ' + s.slice(5);
  if (/^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(s)) return 'Lần chạy · ' + s.slice(0, 8);
  return s;
}

function viText(value) {
  if (value == null || value === '') return '—';
  const s = String(value);
  if (VI_MAP[s]) return VI_MAP[s];
  const exactPhrases = {
    'Confirmed by execution snapshot': 'Đã xác nhận tự động qua dữ liệu máy gửi lên',
    'ACK timeout; reconciliation required': 'Quá hạn chờ máy phản hồi; cần đối soát',
    'Never renew expiry; keep uncertain reservations': 'Hết hạn chờ phản hồi; giữ nguyên vật tư dự trữ an toàn',
    'Device journal changed; reservation retained': 'Thiết bị đổi phiên nhật ký; giữ nguyên vật tư dự trữ',
    'Envelope still valid or no conclusive evidence': 'Gói lệnh còn hiệu lực hoặc chưa đủ bằng chứng kết luận',
    'Unsupported routing version': 'Phiên bản quy trình trạm không được hỗ trợ'
  };
  if (exactPhrases[s]) return exactPhrases[s];
  const stationAlarm = s.match(/^(INFEED|FILLING|CAPPING|QC|PACKING):\s*(.+)$/);
  if (stationAlarm) {
    const detail = stationAlarm[2] === 'True' ? 'Đang báo lỗi dừng trạm' : viText(stationAlarm[2]);
    return `${VI_MAP[stationAlarm[1]]}: ${detail}`;
  }
  if (/^(GET|POST|PUT|DELETE)\s+\/api\//.test(s)) {
    return s.replace(/^POST\s+/, 'Gửi yêu cầu ').replace(/^GET\s+/, 'Truy vấn ')
      .replace('/api/auth/login', 'đăng nhập').replace('/api/auth/logout', 'đăng xuất')
      .replace('/api/control', 'điều khiển máy').replace('/api/orders', 'lệnh sản xuất')
      .replace('/api/factory/quality', 'duyệt chất lượng').replace('/api/factory/shifts', 'ca sản xuất')
      .replace('/api/factory/setup', 'đổi mặt hàng').replace('/api/factory/receipts', 'nhập kho')
      .replace('/api/factory/shipments', 'xuất giao hàng').replace('/api/factory/sales', 'đơn khách hàng')
      .replace('/api/factory/maintenance', 'phiếu bảo trì').replace('/api/ops/alarms', 'xác nhận cảnh báo');
  }
  return s
    .replace(/IDLE\/STOPPED\/SUSPENDED/g, 'Chờ lệnh / Đã dừng / Tạm dừng')
    .replace(/HOLD\/REJECTED/g, 'Tạm giữ / Loại bỏ')
    .replace(/\bexecution G3\b/gi, 'lần chạy 5 trạm')
    .replace(/\bexecution\b/gi, 'lần chạy')
    .replace(/\bE-stop\b/gi, 'Dừng khẩn cấp')
    .replace(/\bRESET\b/g, 'Đặt lại')
    .replace(/\bSTOP\b/g, 'Dừng máy')
    .replace(/\bfault\b/gi, 'sự cố')
    .replace(/\brelease\b/gi, 'duyệt Đạt')
    .replace(/\bRELEASED\b/g, 'đã duyệt Đạt')
    .replace(/\bchangeover\b/gi, 'đổi mặt hàng')
    .replace(/\bline clearance\b/gi, 'dọn sạch dây chuyền')
    .replace(/\bsetup\b/gi, 'chuẩn bị chuyền')
    .replace(/\bSKU\b/g, 'mặt hàng')
    .replace(/\bFG\b/g, 'thành phẩm')
    .replace(/\bRecipe\b/g, 'Thông số công thức')
    .replace(/\bMQTT\b/g, 'truyền thông');
}

const AUDIT_KEY_VI = {
  lot_id: 'Lô', item_code: 'Vật tư', product_code: 'Mặt hàng', decision: 'Kết luận',
  sample_size: 'Cỡ mẫu', defects: 'Lỗi', reason: 'Ghi chú', quantity: 'Số lượng',
  supplier: 'Nhà cung cấp', customer: 'Khách hàng', sales_id: 'Đơn khách',
  order_id: 'Mã lệnh', shift_id: 'Mã ca', name: 'Tên', action: 'Thao tác',
  station: 'Trạm', clean_verified: 'Đã vệ sinh', line_clearance: 'Đã dọn chuyền',
  routing: 'Quy trình', shipment_id: 'Phiếu giao', receipt_id: 'Phiếu nhập',
  job_id: 'Phiếu bảo trì', note: 'Ghi chú', due_date: 'Hạn giao', status: 'Trạng thái',
  command_id: 'Mã lệnh ĐK', execution_id: 'Lần chạy'
};

function viDetail(raw) {
  if (raw == null || raw === '') return '—';
  const s = String(raw);
  if (s.startsWith('{') && s.endsWith('}')) {
    try {
      const obj = JSON.parse(s);
      return Object.entries(obj).map(([k, v]) => {
        const label = AUDIT_KEY_VI[k] || k;
        const val = typeof v === 'boolean' ? (v ? 'Có' : 'Không') : viCode(viText(v));
        return `${label}: ${val}`;
      }).join(' · ');
    } catch { /* giữ nguyên nếu không phải JSON */ }
  }
  return viText(viCode(s));
}

const viLabel = value => (value == null || value === '') ? '—' : (VI_MAP[value] ?? viCode(value));
window.viLabel = viLabel;
window.viCode = viCode;
window.viText = viText;
window.viDetail = viDetail;

const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const pct = value => value == null ? 'Chưa có' : `${Math.round(value * 100)}%`;

function staleUI() {
  liveData = {...liveData,data_quality:'STALE'};
  document.getElementById('badge-mqtt').textContent = 'TRUYỀN THÔNG: CHƯA XÁC NHẬN';
  document.getElementById('badge-mqtt').className = 'badge badge-warning';
  document.getElementById('twin-sync-status').textContent = 'DỮ LIỆU CŨ / MẤT KẾT NỐI';
  document.getElementById('badge-state').textContent = 'TRẠNG THÁI: CHƯA XÁC NHẬN';
  window.twin3D?.updateState({...liveData, state:'UNKNOWN', data_quality:'STALE', motor_speed:0});
}

async function checkedFetch(url, options) {
  const response = await fetch(url, {...options,headers:{...options?.headers,...(identity.csrf ? {'X-CSRF-Token':identity.csrf} : {})}});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
  return data;
}

function applyPermissions() {
  document.getElementById('identity-status').textContent = identity.username ? `${identity.username} · ${viLabel(identity.role)}` : 'Khách · Chỉ xem';
  document.getElementById('login-form').hidden = !!identity.username;
  document.getElementById('logout-button').hidden = !identity.username;
  document.getElementById('admin-panel').hidden = identity.role !== 'admin';
  document.querySelectorAll('button[onclick^="sendControl"],button[onclick^="injectFault"]').forEach(b => b.disabled = !['operator','admin'].includes(identity.role));
  document.querySelectorAll('button[onclick^="showCreateOrderModal"],button[onclick^="submitCreateOrder"],button[data-order-id]').forEach(b => b.disabled = !['planner','admin'].includes(identity.role));
}

async function refreshIdentity() {
  try { identity = await checkedFetch('/api/auth/me'); } catch { identity = {username:null,role:'viewer',csrf:null}; }
  applyPermissions();
  const feedback = document.getElementById('auth-feedback');
  if (identity.username && feedback.textContent.startsWith('Đăng nhập để')) feedback.textContent = 'Phiên đăng nhập đang hoạt động. Mọi thao tác đều được ghi nhật ký.';
}

document.getElementById('login-form').addEventListener('submit',async event => {
  event.preventDefault();
  try {
    identity = await checkedFetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:document.getElementById('login-user').value,password:document.getElementById('login-password').value})});
    document.getElementById('login-password').value = '';
    document.getElementById('auth-feedback').textContent = 'Đã đăng nhập thành công. Mọi thao tác sẽ được ghi vào nhật ký.';
    applyPermissions();
    if (identity.role === 'admin') await refreshAudit();
  } catch (error) { document.getElementById('auth-feedback').textContent = error.message; }
});

document.getElementById('logout-button').onclick = async () => {
  try {
    await checkedFetch('/api/auth/logout',{method:'POST'});
    await refreshIdentity();
    document.getElementById('auth-feedback').textContent = 'Đã đăng xuất. Bạn đang ở chế độ chỉ xem.';
    document.getElementById('admin-records').textContent = '';
  }
  catch (error) { document.getElementById('auth-feedback').textContent = error.message; }
};

async function refreshAudit() {
  const [users,audit,events] = await Promise.all(['/api/admin/users','/api/admin/audit','/api/admin/integration-events'].map(url => checkedFetch(url)));
  document.getElementById('admin-records').textContent = 'DANH SÁCH TÀI KHOẢN\n'+users.map(u => `${u.username} · ${viLabel(u.role)}`).join('\n')+'\n\nNHẬT KÝ TRUY CẬP\n'+audit.slice(0,20).map(a => `${a.created_at} · ${viLabel(a.actor)} · ${viText(a.action)} · Mã ${a.result}`).join('\n')+'\n\nNHẬT KÝ ĐỒNG BỘ TÍCH HỢP\n'+events.slice(0,20).map(e => `${e.created_at} · ${viLabel(e.kind)} · Mã ${(e.command_id||'').slice(0,8)} · ${viDetail(e.detail)}`).join('\n');
}

document.getElementById('refresh-audit').onclick = () => refreshAudit().catch(e => document.getElementById('auth-feedback').textContent=e.message);

document.getElementById('new-user-form').addEventListener('submit',async event => {
  event.preventDefault();
  try {
    await checkedFetch('/api/admin/users',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:document.getElementById('new-username').value,password:document.getElementById('new-password').value,role:document.getElementById('new-role').value})});
    event.target.reset();
    document.getElementById('auth-feedback').textContent = 'Đã tạo tài khoản mới thành công.';
    await refreshAudit();
  } catch (error) { document.getElementById('auth-feedback').textContent = error.message; }
});

refreshIdentity();
setInterval(refreshIdentity,30000);
setInterval(applyPermissions,1000);
setInterval(() => {
  const now = new Date();
  document.getElementById("live-clock").innerText = now.toTimeString().split(" ")[0];
}, 1000);

// Cập nhật trạng thái dây chuyền & cảm biến mỗi 500ms
async function fetchStatus() {
  try {
    const res = await fetch("/api/status");
    if (!res.ok) throw new Error('Không đọc được trạng thái');
    const data = await res.json();
    liveData = data;
    plannedTarget = data.target_quantity ?? 0;
    document.getElementById('badge-mqtt').textContent = data.mqtt_connected ? 'TRUYỀN THÔNG: ĐÃ KẾT NỐI' : 'TRUYỀN THÔNG: MẤT KẾT NỐI';
    document.getElementById('badge-mqtt').className = 'badge ' + (data.mqtt_connected ? 'badge-success' : 'badge-warning');
    document.getElementById('badge-influx').textContent = 'LƯU TRỮ LỊCH SỬ: ' + viLabel(data.historian).toUpperCase();
    document.getElementById('twin-sync-status').textContent = data.data_quality === 'GOOD' ? `Cập nhật ${data.data_age_seconds.toFixed(1)} giây trước` : 'DỮ LIỆU CŨ / CHƯA XÁC NHẬN';
    if (data.data_quality !== 'GOOD') { staleUI(); return; }

    const stateBadge = document.getElementById("badge-state");
    stateBadge.innerText = `TRẠNG THÁI: ${viLabel(data.state).toUpperCase()}`;
    stateBadge.className = "badge " + (
      data.state === "RUNNING" ? "badge-success" :
      data.state === "FAULT" ? "badge-danger" :
      data.state === "SUSPENDED" ? "badge-warning" : "badge-dark"
    );

    document.getElementById("quick-order-info").innerText = `Lệnh: ${data.order_id || 'Chưa nạp'} (${data.product_code ? viLabel(data.product_code) : '--'})`;
    document.getElementById("line-speed-label").innerText = `${data.motor_speed ? Math.round(data.motor_speed) : 0} chai/phút`;

    // Thông số đo lường
    document.getElementById("val-temp").innerText = `${data.temperature?.toFixed(1) ?? '--'} °C`;
    document.getElementById("val-pressure").innerText = `${data.pressure?.toFixed(2) ?? '--'} bar`;
    document.getElementById("val-tank").innerText = `${data.tank_level?.toFixed(1) ?? '--'} %`;
    document.getElementById("val-speed").innerText = `${data.motor_speed ? Math.round(data.motor_speed) : 0} v/phút`;
    document.getElementById("val-energy").innerText = `${data.energy_kw ?? '--'} kW`;

    // Sản lượng đếm
    document.getElementById("val-good").innerText = data.good_count || 0;
    document.getElementById("val-scrap").innerText = data.scrap_count || 0;
    document.getElementById("val-total").innerText = (data.good_count || 0) + (data.scrap_count || 0);
    document.getElementById("val-target").innerText = data.target_quantity ?? 0;

    const progressPct = data.target_quantity > 0 ? Math.min(100, Math.round(((data.good_count || 0) / data.target_quantity) * 100)) : 0;
    document.getElementById("val-progress-pct").innerText = `${progressPct}%`;
    document.getElementById("progress-fill").style.width = `${progressPct}%`;

    // Đối chiếu tiến độ
    const delta = (data.target_quantity ?? 0) - (data.good_count || 0);
    document.getElementById("twin-delta-qty").innerText = `${delta > 0 ? 'Còn thiếu ' + delta : 'Đủ chỉ tiêu (+' + Math.abs(delta) + ')'} chai`;

    if (!data.execution_id) {
      document.getElementById("twin-etc").innerText = "CHƯA CÓ LỆNH THỰC THI";
    } else if (data.motor_speed > 0 && delta > 0) {
      const minutesRemaining = Math.round(delta / (data.motor_speed || 60));
      const finishTime = new Date(Date.now() + minutesRemaining * 60000);
      document.getElementById("twin-etc").innerText = finishTime.toTimeString().split(" ")[0] + ` (còn ~${minutesRemaining} phút)`;
    } else if (delta <= 0) {
      document.getElementById("twin-etc").innerText = "ĐÃ HOÀN THÀNH";
    } else {
      document.getElementById("twin-etc").innerText = "MÁY ĐANG DỪNG";
    }

    if (window.twin3D) {
      window.twin3D.updateState(data);
    }

  } catch (err) {
    staleUI();
    console.warn("Lỗi đọc trạng thái:", err);
  }
}

// Cập nhật hiệu suất OEE mỗi 1 giây
async function fetchOEE() {
  try {
    const res = await fetch("/api/oee");
    if (!res.ok) return;
    const oee = await res.json();

    document.getElementById("val-oee").innerText = pct(oee.oee);
    document.getElementById("val-a").innerText = pct(oee.availability);
    document.getElementById("val-p").innerText = pct(oee.performance);
    document.getElementById("val-q").innerText = pct(oee.quality);
    document.getElementById('oee-scope').textContent = 'THEO LẦN CHẠY · ' + viLabel(oee.data_quality).toUpperCase();

    const circleOee = document.getElementById("circle-oee");
    if (oee.oee >= 0.85) circleOee.style.borderColor = "#ffffff";
    else circleOee.style.borderColor = "#ea580c";

  } catch (err) {
    console.warn("Lỗi đọc OEE:", err);
  }
}

// Cập nhật Lệnh sản xuất, Tồn kho, Dừng máy & Phả hệ lô mỗi 3 giây
async function fetchOrdersAndInventory() {
  try {
    const resOrders = await fetch("/api/orders");
    if (resOrders.ok) {
      const orders = await resOrders.json();
      const tbody = document.getElementById("orders-tbody");
      tbody.innerHTML = "";
      orders.forEach(o => {
        const tr = document.createElement("tr");
        const statusClass = (
          o.status === "COMPLETED" ? "text-success" :
          o.status === "IN_PROGRESS" ? "text-warning" : "text-muted"
        );
        tr.innerHTML = `
          <td><strong>${escapeHtml(o.order_id)}</strong></td>
          <td>${escapeHtml(viLabel(o.product_code))}</td>
          <td>${o.target_quantity.toLocaleString('vi-VN')}</td>
          <td>${(o.produced_quantity || 0).toLocaleString('vi-VN')}</td>
          <td><span class="${statusClass}">● ${escapeHtml(viLabel(o.status))}</span></td>
          <td>
            ${o.status === "PLANNED" ?
              `<button class="btn btn-sm btn-primary">Nạp vào chuyền</button>` :
              `<span class="muted">--</span>`
            }
          </td>
        `;
        const dispatchButton = tr.querySelector('button');
        if (dispatchButton) {
          dispatchButton.dataset.orderId = o.order_id;
          dispatchButton.disabled = !['planner','admin'].includes(identity.role);
          dispatchButton.addEventListener('click', () => dispatchOrder(o.order_id));
        }
        tbody.appendChild(tr);
      });
    }

    const resInv = await fetch("/api/inventory");
    if (resInv.ok) {
      const inv = await resInv.json();
      const container = document.getElementById("inventory-list");
      container.innerHTML = "";
      inv.forEach(i => {
        const unitLabel = viLabel(i.unit);
        const tag = document.createElement("div");
        tag.className = "inv-tag";
        tag.textContent = `${i.item_name}: ${i.quantity.toLocaleString('vi-VN')} ${unitLabel} · Đang giữ chỗ: ${Number(i.reserved_quantity ?? 0).toLocaleString('vi-VN')} · Chờ duyệt CL: ${Number(i.held_quantity ?? 0).toLocaleString('vi-VN')} · Khả dụng đã duyệt: ${Number(i.available_quantity ?? 0).toLocaleString('vi-VN')}`;
        container.appendChild(tag);
      });
    }

    const resDt = await fetch("/api/downtime");
    if (resDt.ok) {
      const dts = await resDt.json();
      const dtTbody = document.getElementById("downtime-tbody");
      dtTbody.innerHTML = "";
      let totalDt = 0;
      dts.forEach(d => {
        totalDt += (d.duration_sec || 0);
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td>${escapeHtml(d.order_id || '--')}</td>
          <td><code>${d.fault_code}</code></td>
          <td class="text-danger">${escapeHtml(viLabel(d.fault_reason))}</td>
          <td>${d.start_time ? d.start_time.split("T")[1]?.slice(0, 8) : '--'}</td>
          <td><strong>${Math.round(d.duration_sec || 0)} giây</strong></td>
        `;
        dtTbody.appendChild(tr);
      });
      document.getElementById("downtime-total-badge").innerText = `Tổng dừng: ${Math.round(totalDt)} giây`;
    }

    const resGen = await fetch("/api/genealogy");
    if (resGen.ok) {
      const gens = await resGen.json();
      const genTbody = document.getElementById("genealogy-tbody");
      genTbody.innerHTML = "";
      gens.forEach(g => {
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td title="${escapeHtml(g.lot_id)}"><strong>${escapeHtml(viCode(g.lot_id))}</strong></td>
          <td>${escapeHtml(g.order_id)}</td>
          <td>${escapeHtml(viLabel(g.product_code))}</td>
          <td><span class="text-success">${g.good_quantity.toLocaleString('vi-VN')} đạt</span> (${g.scrap_quantity} lỗi)</td>
          <td>${g.data_origin === 'LEGACY_UNVERIFIED' ? 'Lịch sử chưa đối soát' : pct(g.avg_oee)}</td>
          <td>${g.end_time ? g.end_time.split("T")[0] : '--'}</td>
        `;
        genTbody.appendChild(tr);
      });
    }

  } catch (err) {
    console.warn("Lỗi tải danh sách lệnh/tồn kho:", err);
  }
}

// Gửi lệnh điều khiển
async function sendControl(cmd) {
  try {
    const result = await checkedFetch("/api/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command: cmd })
    });
    document.getElementById('command-feedback').textContent = result.message;
    fetchFoundation();
  } catch (err) {
    alert("Lỗi gửi lệnh: " + err);
  }
}

async function injectFault(type) {
  try {
    await checkedFetch("/api/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command: "INJECT_FAULT", type: type })
    });
  } catch (err) {
    alert("Lỗi tạo sự cố: " + err);
  }
}

async function dispatchOrder(orderId) {
  try {
    const result = await checkedFetch(`/api/orders/${encodeURIComponent(orderId)}/dispatch`, { method: "POST" });
    document.getElementById('command-feedback').textContent = result.message;
    fetchFoundation();
    fetchOrdersAndInventory();
  } catch (err) {
    alert("Lỗi nạp lệnh: " + err);
  }
}

// Phân tích giả định bù tiến độ
async function runWhatIf() {
  const dtMin = Number(document.getElementById("whatif-downtime").value);
  const speed = parseFloat(document.getElementById("whatif-speed").value) || 60;

  try {
    const data = await checkedFetch("/api/digitaltwin/whatif", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_quantity: plannedTarget || 500,
        max_speed_bpm: liveData.max_speed_bpm ?? 60,
        planned_speed_bpm: speed,
        simulated_downtime_minutes: dtMin,
        current_produced: parseInt(document.getElementById("val-good").innerText) || 0
      })
    });

    document.getElementById("res-std-dur").innerText = `${data.standard_duration_minutes} phút`;
    document.getElementById("res-delayed-dur").innerText = `${data.delayed_duration_minutes} phút (trễ +${data.estimated_delay_minutes} phút)`;
    document.getElementById("res-req-speed").innerText = data.required_speed_to_recover_bpm == null ? 'Không khả thi' : `${data.required_speed_to_recover_bpm} chai/phút`;
    document.getElementById("res-recommendation").innerText = `KẾT LUẬN DỰ BÁO: ${data.recommendation}`;
    document.getElementById("whatif-result").style.display = "block";
  } catch (err) {
    alert("Lỗi chạy phân tích giả định: " + err);
  }
}

// Hộp thoại tạo lệnh mới
function showCreateOrderModal() {
  const nextDay = new Date(Date.now() + 86400000);
  document.getElementById('new-due-date').value ||= `${nextDay.getFullYear()}-${String(nextDay.getMonth()+1).padStart(2,'0')}-${String(nextDay.getDate()).padStart(2,'0')}`;
  document.getElementById("order-modal").style.display = "flex";
}
function closeCreateOrderModal() {
  document.getElementById("order-modal").style.display = "none";
}

async function submitCreateOrder() {
  const orderId = document.getElementById("new-order-id").value;
  const prodCode = document.getElementById("new-product-code").value;
  const targetQty = parseInt(document.getElementById("new-target-qty").value);
  const dueDate = document.getElementById("new-due-date").value;

  try {
    await checkedFetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        order_id: orderId,
        product_code: prodCode,
        target_quantity: targetQty,
        created_at: new Date().toISOString(),
        due_date: new Date(dueDate + 'T17:00:00').toISOString(),
        status: "PLANNED"
      })
    });
    closeCreateOrderModal();
    fetchOrdersAndInventory();
  } catch (err) {
    alert("Lỗi tạo lệnh: " + err);
  }
}

// Nhật ký lệnh điều khiển & sổ kho
async function fetchFoundation() {
  try {
    const [commands, movements] = await Promise.all([
      checkedFetch('/api/commands'), checkedFetch('/api/stock-movements')
    ]);
    const list = document.getElementById('command-history');
    list.replaceChildren();
    for (const command of commands.slice(0, 6)) {
      const row = document.createElement('p');
      const reasonText = command.reason || command.last_error ? viText(command.reason || command.last_error) : ('Mã ' + command.command_id.slice(0,8));
      row.textContent = `${viLabel(command.command)} · ${viLabel(command.status)} · ${viLabel(command.delivery_state || 'LEGACY')} · Gửi ${command.attempts || 0} lần · Người gửi: ${viLabel(command.actor || 'system')}${command.needs_reconciliation ? ' · CẦN ĐỐI SOÁT' : ''} · ${reasonText}`;
      if (identity.role === 'admin' && command.needs_reconciliation) {
        const button = document.createElement('button');
        button.className = 'btn btn-secondary';
        button.textContent = 'Đối soát thiết bị';
        button.onclick = async () => {
          try {
            await checkedFetch(`/api/admin/commands/${encodeURIComponent(command.command_id)}/reconcile`,{method:'POST'});
            document.getElementById('command-feedback').textContent = 'Đã gửi yêu cầu đối soát nhật ký thiết bị; giữ nguyên vật tư dự trữ đến khi có bằng chứng.';
          } catch (error) { document.getElementById('command-feedback').textContent = error.message; }
        };
        row.appendChild(button);
      }
      list.appendChild(row);
    }
    if (!commands.length) list.textContent = 'Chưa có lệnh điều khiển mới.';
    const ledger = document.getElementById('stock-ledger');
    ledger.replaceChildren();
    for (const entry of movements.slice(0, 20)) {
      const row = document.createElement('p');
      row.textContent = `${viLabel(entry.kind)} · ${viLabel(entry.item_code)} · ${Number(entry.quantity).toLocaleString('vi-VN')} · Chứng từ: ${viCode(entry.reference)}`;
      ledger.appendChild(row);
    }
    if (!movements.length) ledger.textContent = 'Chưa có giao dịch biến động kho.';
  } catch (error) {
    document.getElementById('command-history').textContent = 'Không tải được trạng thái lệnh: ' + error.message;
  }
}

setInterval(fetchFoundation, 2000);
fetchFoundation();
setInterval(fetchStatus, 500);
setInterval(fetchOEE, 1000);
setInterval(fetchOrdersAndInventory, 3000);

fetchStatus();
fetchOEE();
fetchOrdersAndInventory();

// Điều khiển khung mô phỏng 3D
function set3DCamera(viewName) {
  if (window.twin3D) {
    window.twin3D.setCameraView(viewName);
    document.querySelectorAll(".cam-btn").forEach(btn => btn.classList.remove("active"));
    const activeBtn = document.getElementById(`cam-btn-${viewName}`);
    if (activeBtn) activeBtn.classList.add("active");
  }
}

function toggleViewMode(mode) {
  const wrap3D = document.getElementById("factory-3d-wrap");
  const schem2D = document.getElementById("line-schematic-2d");
  const btn3D = document.getElementById("btn-mode-3d");
  const btn2D = document.getElementById("btn-mode-2d");

  if (mode === "3d") {
    wrap3D.style.display = "block";
    schem2D.style.display = "none";
    btn3D.className = "btn btn-sm btn-outline-info active";
    btn2D.className = "btn btn-sm btn-outline-secondary";
    if (window.twin3D) window.twin3D.onWindowResize();
  } else {
    wrap3D.style.display = "none";
    schem2D.style.display = "flex";
    btn3D.className = "btn btn-sm btn-outline-secondary";
    btn2D.className = "btn btn-sm btn-outline-info active";
  }
}

function loadCustomGLB(event) {
  const file = event.target.files && event.target.files[0];
  if (file && window.twin3D) {
    window.twin3D.loadCustomGLB(file);
  }
}

window.addEventListener("DOMContentLoaded", () => {
  try {
    if (typeof Factory3DDigitalTwin !== "undefined") {
      window.twin3D = new Factory3DDigitalTwin("factory-3d-canvas");
    }
  } catch (err) {
    console.error("Không thể khởi tạo mô hình 3D:", err);
  }
});
