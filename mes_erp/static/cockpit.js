/* Điều hướng 7 phân hệ vận hành, kiểm soát thống kê, 6 tổn thất lớn, lịch điều độ & kiểm định chuỗi băm nhật ký. */
window.addEventListener('DOMContentLoaded',()=>{
  const $=id=>document.getElementById(id), esc=escapeHtml, vi=v=>window.viLabel?window.viLabel(v):(v??'—');
  const main=document.querySelector('main.dashboard-grid');
  const pages={};
  const labels={
    overview:'Tổng quan',
    scada:'Giám sát & Mô phỏng 3D',
    factory:'Điều hành & Kho vận',
    alarms:'Cảnh báo & Xu hướng',
    analytics:'Phân tích & Truy xuất',
    scenario:'Kịch bản & Lịch sản xuất',
    settings:'Tài khoản & Hệ thống'
  };
  const nav=document.createElement('nav');nav.className='ops-nav';nav.setAttribute('aria-label','Không gian làm việc');
  nav.innerHTML='<div class="ops-mark">CHUYỀN 01<span>GIÁM SÁT · ĐIỀU HÀNH</span></div>'+Object.entries(labels).map(([id,label],i)=>`<button data-page="${id}"><small>0${i+1}</small>${label}</button>`).join('')+'<p>DÂY CHUYỀN CHIẾT RÓT PET<br>5 trạm · 4 bộ đệm hữu hạn<br>Đồng bộ hai chiều thời gian thực</p>';
  document.querySelector('.app-layout').prepend(nav);

  const context=document.createElement('div');context.className='ops-context';context.innerHTML='<span>NHÀ MÁY 01 / KHU VỰC CHIẾT RÓT / <b>DÂY CHUYỀN 01</b></span><span id="ops-context-state">Đang đọc trạng thái nguồn…</span>';
  main.before(context);

  Object.entries(labels).forEach(([id,label])=>{
    const p=document.createElement('section');p.className='ops-page';p.id='page-'+id;p.hidden=true;
    p.innerHTML=`<div class="ops-heading"><div><span class="eyebrow">NHÀ MÁY 01 / DÂY CHUYỀN CHIẾT RÓT PET 01</span><h2>${label}</h2></div><span class="badge badge-info">CHUẨN CÔNG NGHIỆP · v1.4</span></div>`;
    pages[id]=p;
  });

  const move=(selector,page)=>{const el=document.querySelector(selector);if(el)pages[page].append(el);};
  move('.foundation-panel','settings');move('#factory-workspace','factory');
  move('.command-bar','scada');move('.visual-line-panel','scada');move('.oee-panel','overview');
  const orderPanel=document.querySelector('#orders-table')?.closest('.panel');
  if(orderPanel) pages.factory.append(orderPanel);
  move('.twin-panel','scenario');
  const downPanel=document.querySelector('#downtime-tbody')?.closest('.panel');
  if(downPanel) pages.alarms.append(downPanel);
  const gene=document.querySelector('#genealogy-tbody')?.closest('.panel');if(gene)pages.analytics.append(gene);
  move('.system-links','settings');
  main.replaceChildren(...Object.values(pages));

  const feedback=$('command-feedback');pages.scada.querySelector('.command-bar').append(feedback);
  pages.scada.append($('command-history').closest('details'));
  pages.scada.querySelector('.command-bar').after($('factory-stations'));
  pages.scada.append($('station-form'));
  pages.factory.append($('stock-ledger').closest('details'));

  pages.overview.insertAdjacentHTML('afterbegin',`<section class="ops-hero"><span class="eyebrow">TRẠM ĐIỀU HÀNH SẢN XUẤT TÍCH HỢP</span><h1>Giám sát &amp; Điều hành Dây chuyền Chiết rót PET 01</h1><p>Theo dõi sản lượng thời gian thực, phát lệnh sản xuất hai chiều xuống thiết bị, kiểm soát thống kê chất lượng chiết rót và xác thực tính toàn vẹn nhật ký vận hành.</p><button class="btn btn-primary" id="open-live">Mở màn hình giám sát trực tiếp →</button></section><div class="ops-kpis"><button id="kpi-good"><small>SẢN LƯỢNG ĐẠT LẦN CHẠY HIỆN TẠI</small><strong>—</strong><span>Xem hồ sơ chi tiết &amp; xuất dữ liệu →</span></button><button id="kpi-wip"><small>SẢN PHẨM ĐANG TRÊN CHUYỀN</small><strong>—</strong><span>5 trạm nối tiếp · 4 bộ đệm →</span></button><button id="kpi-alarms"><small>CẢNH BÁO ĐANG KÍCH HOẠT</small><strong>—</strong><span>Mở bảng cảnh báo →</span></button></div><p id="ops-health-note" class="ops-note"></p>`);
  pages.scada.insertAdjacentHTML('beforeend','<p class="ops-note">Mô hình 3D hiển thị trực quan số lượng chai đang nằm tại từng trạm và bộ đệm từ dữ liệu máy gửi lên; không tự sinh số liệu ảo. Khi mất kết nối quá 5 giây, chuyển động tự dừng để phản ánh đúng trạng thái thực.</p>');
  pages.alarms.insertAdjacentHTML('afterbegin',`<section class="panel"><div class="panel-header"><h2>Bảng quản lý cảnh báo vận hành</h2><label><input id="alarm-active" type="checkbox"> Chỉ hiện cảnh báo chưa hết lỗi</label></div><p>Xác nhận = người trực ca đã tiếp nhận xử lý. Cảnh báo chỉ chuyển sang Hết lỗi khi thiết bị thực sự được khắc phục.</p><div id="ops-alarms" class="table-wrap"></div><form id="alarm-ack-form" class="ops-form"><label>Mã số cảnh báo<input name="alarm_id" type="number" min="1" required></label><label>Ghi chú tiếp nhận xử lý<input name="note" minlength="3" maxlength="500" required></label><button class="btn btn-primary">Xác nhận tiếp nhận</button></form><p id="alarm-feedback" role="status"></p></section><section class="panel"><div class="panel-header"><h2>Đồ thị xu hướng tín hiệu đo lường</h2><select id="trend-hours" aria-label="Khoảng xu hướng"><option value="1">1 giờ gần nhất</option><option value="8">8 giờ gần nhất</option><option value="24">24 giờ gần nhất</option><option value="168">7 ngày gần nhất</option></select><select id="trend-signal" aria-label="Tín hiệu"><option value="motor_speed">Tốc độ máy · chai/phút</option><option value="temperature">Nhiệt độ bồn · °C</option><option value="pressure">Áp suất chiết · bar</option><option value="energy_kw">Công suất điện · kW</option><option value="wip_count">Sản phẩm trên chuyền · chai</option></select></div><div id="ops-trend"></div><p id="trend-note" class="ops-note"></p></section>`);
  pages.analytics.insertAdjacentHTML('afterbegin',`<section class="panel"><div class="panel-header"><h2>Phân tích hiệu suất các lần chạy &amp; 6 Tổn thất lớn</h2><select id="analytics-hours" aria-label="Khoảng phân tích"><option value="24">24 giờ qua</option><option value="168">7 ngày qua</option><option value="720">30 ngày qua</option><option value="8760">365 ngày qua</option></select><a class="btn btn-secondary" id="ops-export" href="/api/ops/export.csv?hours=24">Tải bảng CSV</a></div><p id="analytics-summary"></p><p id="analytics-note" class="ops-note"></p><div id="ops-losses" class="table-wrap"></div><label>Tìm kiếm theo mã lệnh hoặc mã lần chạy<input id="execution-search" placeholder="Nhập mã lệnh hoặc mã lần chạy"></label><div id="ops-executions" class="table-wrap"></div></section><section class="panel" id="execution-detail"><h2>Hồ sơ chi tiết lần chạy &amp; Kiểm soát chất lượng thống kê</h2><p>Bấm chọn một mã lần chạy ở bảng trên để xem lịch sử lệnh, lô vật tư tiêu hao, biến động kho, độ ổn định thể tích chiết rót và xuất hồ sơ liên tầng.</p></section><section class="panel"><div class="panel-header"><h2>Kiểm định Tính toàn vẹn Sổ nhật ký (Chuỗi băm SHA-256)</h2><button class="btn btn-sm btn-primary" id="btn-verify-chain" type="button">Kiểm tra tính toàn vẹn</button></div><div id="audit-chain-status" class="ops-note">Đang kiểm tra tính toàn vẹn chuỗi nhật ký…</div></section>`);
  pages.scenario.insertAdjacentHTML('afterbegin',`<section class="panel"><div class="panel-header"><h2>Lịch trình điều độ sản xuất &amp; Thời gian vệ sinh đường ống</h2><button class="btn btn-sm btn-secondary" id="btn-refresh-schedule" type="button">Làm mới lịch trình</button></div><p class="ops-note">Tự động xếp lịch các lệnh sản xuất đang chờ, chèn thời gian súc rửa vệ sinh đường ống khi chuyển đổi giữa các mặt hàng và cảnh báo nguy cơ trễ hạn giao.</p><div id="aps-schedule-output" class="table-wrap">Đang tải lịch điều độ…</div></section><section class="panel"><h2>Mô phỏng năng lực đáp ứng trước sản xuất (Đơn khách → Vật tư → Hạn giao)</h2><p>So sánh tốc độ chuẩn và phương án điều chỉnh trên đơn đặt hàng chưa chạy; không làm thay đổi số liệu thực tế.</p><form id="ops-scenario" class="ops-form"><label>Mã đơn khách hàng<input name="sales_id" required placeholder="Nhập mã đơn khách"></label><label>Tốc độ chuẩn · chai/phút<input name="baseline_speed" type="number" value="60" min="1" max="120" required></label><label>Tốc độ phương án · chai/phút<input name="scenario_speed" type="number" value="70" min="1" max="120" required></label><label>Tỷ lệ đạt dự kiến · %<input name="yield_percent" type="number" value="98" min="1" max="100" step="0.1" required></label><label>Đổi mặt hàng · phút<input name="setup_minutes" type="number" value="10" min="0" required></label><label>Dừng bảo dưỡng · phút<input name="downtime_minutes" type="number" value="15" min="0" required></label><label>Thời lượng ca còn lại · phút<input name="shift_minutes" type="number" value="480" min="1" required></label><button class="btn btn-primary">So sánh phương án</button></form><div id="scenario-output" role="status"></div></section>`);

  Object.values(pages).forEach(p=>p.prepend(p.querySelector('.ops-heading')));

  function show(id){if(!pages[id])id='overview';Object.entries(pages).forEach(([key,p])=>p.hidden=key!==id);nav.querySelectorAll('button').forEach(b=>{b.classList.toggle('selected',b.dataset.page===id);b.setAttribute('aria-current',b.dataset.page===id?'page':'false');});history.replaceState(null,'','#'+id);window.scrollTo({top:0,behavior:'instant'});requestAnimationFrame(()=>window.twin3D?.onWindowResize());}
  nav.addEventListener('click',e=>{const b=e.target.closest('[data-page]');if(b)show(b.dataset.page);});
  $('open-live').onclick=$('kpi-wip').onclick=()=>show('scada');$('kpi-alarms').onclick=()=>show('alarms');
  $('kpi-good').onclick=()=>{show('analytics');if(liveData.execution_id)openDetail(liveData.execution_id);};

  const fmt=v=>v==null?'Chưa có':Number(v).toLocaleString('vi-VN',{maximumFractionDigits:2});
  const date=v=>v?new Date(typeof v==='number'?v*1000:v).toLocaleString('vi-VN'):'—';
  const LOSS_CAT_VI = {'Availability Loss':'Tổn thất thời gian sẵn sàng','Performance Loss':'Tổn thất tốc độ vận hành','Quality Loss':'Tổn thất chất lượng'};
  const CODE_COLS = new Set(['status','command','kind','decision','severity','cip_type','station','item_code','product_code','lot_id','condition','actor','ack_by']);
  const TEXT_COLS = new Set(['reason','message','note','ack_note']);
  const DATE_COLS = new Set(['created_at']);

  function table(columns,rows){
    return rows.length
      ? `<table class="data-table"><thead><tr>${columns.map(c=>`<th>${esc(c[1])}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${columns.map(c=>{const col=c[0],raw=r[col];const val=raw==null||raw===''?'—':DATE_COLS.has(col)?date(raw):CODE_COLS.has(col)?(window.viCode?window.viCode(raw):vi(raw)):TEXT_COLS.has(col)&&window.viText?window.viText(raw):typeof raw==='number'?fmt(raw):raw;return `<td${CODE_COLS.has(col)&&raw&&val!==String(raw)?` title="${esc(raw)}"`:''}>${esc(val)}</td>`;}).join('')}</tr>`).join('')}</tbody></table>`
      : '<p class="ops-empty">Chưa có bản ghi trong phạm vi này.</p>';
  }

  let executions=[];
  function renderExecutions(){
    const q=$('execution-search').value.toLowerCase();
    const filtered=executions.filter(e=>(e.execution_id+' '+e.order_id+' '+vi(e.status)).toLowerCase().includes(q));
    $('ops-executions').innerHTML=table([['execution_id','Lần chạy'],['order_id','Mã lệnh'],['status','Trạng thái'],['good','Sản phẩm đạt'],['scrap','Phế phẩm']],filtered);
    $('ops-executions').querySelectorAll('tbody tr').forEach((tr,idx)=>{
      const id=filtered[idx]?.execution_id;
      if(!id) return;
      const b=document.createElement('button');b.className='ops-link';b.textContent=window.viCode?window.viCode(id):id;b.title=id;b.onclick=()=>openDetail(id);tr.firstElementChild.replaceChildren(b);
    });
  }

  async function openDetail(id){
    try{
      const d=await checkedFetch('/api/ops/executions/'+encodeURIComponent(id));
      const spc=d.spc||{};
      const spcHtml=spc.sample_count?`<div class="ops-note"><b>Kiểm soát chất lượng thống kê (Chiết rót &amp; Đóng nắp):</b> ${spc.sample_count} mẫu đo · Trung bình: <b>${fmt(spc.mean_ml)} ml</b> (Mục tiêu ${fmt(spc.target_ml)} ml, Giới hạn kiểm soát trên/dưới: ${fmt(spc.ucl_ml)} / ${fmt(spc.lcl_ml)} ml) · Độ lệch chuẩn: ${fmt(spc.std_ml)} · <b>Chỉ số năng lực Cp: ${fmt(spc.cp)} / Cpk: ${fmt(spc.cpk)}</b> · Mẫu vượt ngưỡng: ${spc.out_of_control} · Cảnh báo lệch xu hướng: <b>${spc.nelson_rule_alert?'CÓ':'KHÔNG'}</b></div>`:'';
      $('execution-detail').innerHTML=`<div class="panel-header"><h2>Lệnh sản xuất: ${esc(d.execution.order_id)}</h2><a class="btn btn-sm btn-secondary" target="_blank" href="/api/ops/executions/${encodeURIComponent(id)}/b2mml">Xuất hồ sơ chuẩn B2MML (JSON)</a></div><p>${esc(window.viCode?window.viCode(id):id)} · Trạng thái: <b>${esc(vi(d.execution.status))}</b> · Hiệu suất tổng hợp: <b>${pct(d.metrics.oee)}</b></p>${spcHtml}`+[
        ['commands','Lịch sử lệnh điều khiển',[['command','Lệnh'],['status','Kết quả'],['created_at','Thời điểm'],['reason','Ghi chú']]],
        ['materials','Lô vật tư phân bổ & tiêu hao',[['lot_id','Lô vật tư'],['item_code','Vật tư'],['reserved','Dự trữ'],['consumed','Đã tiêu hao'],['status','Trạng thái CL']]],
        ['movements','Bút toán giao dịch kho',[['item_code','Vật tư / Thành phẩm'],['kind','Loại giao dịch'],['quantity','Số lượng']]],
        ['finished_lots','Lô thành phẩm nhập kho',[['lot_id','Lô thành phẩm'],['quantity','Số lượng'],['status','Trạng thái CL']]],
        ['shipments','Phiếu xuất giao khách hàng',[['shipment_id','Mã phiếu giao'],['customer','Khách hàng'],['lot_id','Lô thành phẩm'],['quantity','Số lượng']]],
        ['quality_decisions','Quyết định kiểm định chất lượng',[['lot_id','Lô hàng'],['decision','Kết luận'],['reason','Biên bản'],['actor','Người duyệt']]],
        ['alarms','Cảnh báo phát sinh trong lần chạy',[['condition','Loại cảnh báo'],['message','Nội dung'],['ack_by','Người tiếp nhận']]]
      ].map(([key,title,cols])=>`<h3>${title}</h3>${table(cols,d[key])}`).join('');
      const snapshot=d.routing[0]?.latest_snapshot?JSON.parse(d.routing[0].latest_snapshot):null;
      if(snapshot?.stations){
        $('execution-detail').insertAdjacentHTML('beforeend','<h3>Thời gian tổn thất tích lũy tại từng trạm (giây)</h3>'+table([['station','Trạm thiết bị'],['fault_sec','Dừng lỗi (giây)'],['blocked_sec','Đầy đệm bị chặn (giây)'],['starved_sec','Chờ phôi (giây)']],snapshot.stations.map(s=>({...s,fault_sec:fmt(s.fault_sec),blocked_sec:fmt(s.blocked_sec),starved_sec:fmt(s.starved_sec)})))+'<p class="ops-note">Các trạm nối tiếp có thể bị chặn hoặc chờ phôi đồng thời, nên không cộng ngang các cột này thành tổng thời gian dừng cả chuyền.</p>');
      }
      $('execution-detail').scrollIntoView({block:'start',behavior:'smooth'});
    }catch(e){$('execution-detail').textContent=e.message;}
  }

  $('execution-search').oninput=renderExecutions;

  async function refreshAnalytics(){
    try{
      const hours=$('analytics-hours').value;const d=await checkedFetch('/api/ops/analytics?hours='+hours);executions=d.executions;
      $('analytics-summary').textContent=`Tổng ${executions.length} lần chạy · Sản phẩm đạt: ${fmt(d.good)} · Phế phẩm: ${fmt(d.scrap)} · Sẵn sàng ${pct(d.availability)} / Hiệu suất ${pct(d.performance)} / Chất lượng ${pct(d.quality)} · Tổng hợp ${pct(d.oee)}`;
      $('analytics-note').textContent=d.note;$('ops-export').href='/api/ops/export.csv?hours='+hours;
      if(d.six_big_losses?.losses){
        $('ops-losses').innerHTML='<h3>Bảng phân rã 6 Tổn thất lớn trong sản xuất</h3>'+table([['category','Nhóm tổn thất'],['name','Hạng mục tổn thất'],['seconds','Thời gian tổn thất (giây)']],d.six_big_losses.losses.map(l=>({...l,category:LOSS_CAT_VI[l.category]||l.category,name:l.name.replace(/\s*\([^)]*\)/g,''),seconds:fmt(l.seconds)})));
      }
      renderExecutions();
    }catch(e){$('analytics-note').textContent='Không tải được dữ liệu phân tích: '+e.message;}
  }

  async function verifyAuditChain(){
    try{
      const v=await checkedFetch('/api/ops/audit-verify');
      $('audit-chain-status').innerHTML=`Kết quả kiểm định: <b>${v.intact?'TOÀN VẸN TUYỆT ĐỐI (KHÔNG CÓ CHỈNH SỬA TRÁI PHÉP)':'PHÁT HIỆN DỮ LIỆU BỊ CAN THIỆP'}</b> · Thuật toán: Chuỗi băm liên kết SHA-256 · Tổng số bản ghi: <b>${v.total_records}</b> · Mã băm đầu chuỗi: <code>${esc(String(v.head_hash).slice(0,24))}…</code>`;
    }catch(e){$('audit-chain-status').textContent='Không kiểm định được chuỗi băm: '+e.message;}
  }

  async function refreshSchedule(){
    try{
      const s=await checkedFetch('/api/ops/schedule');
      $('aps-schedule-output').innerHTML=`<p>Tổng số lệnh đang xếp lịch: <b>${s.total_orders}</b> · Tổng thời gian vệ sinh chuyển đổi mặt hàng: <b>${fmt(s.total_cip_changeover_minutes)} phút</b></p>`+table([['sequence','Thứ tự'],['order_id','Mã lệnh'],['product_code','Mặt hàng'],['remaining_quantity','Cần sản xuất'],['cip_type','Chế độ vệ sinh ống'],['cip_minutes','Vệ sinh (phút)'],['run_minutes','Chạy máy (phút)'],['planned_end','Dự kiến xong'],['on_time','Tiến độ hạn giao']],s.schedule.map(b=>({...b,planned_end:date(b.planned_end),on_time:b.on_time?'ĐÚNG HẠN':'TRỄ HẠN / BỊ CHẶN'})));
    }catch(e){$('aps-schedule-output').textContent='Không tải được lịch điều độ: '+e.message;}
  }

  $('btn-verify-chain').onclick=verifyAuditChain;
  $('btn-refresh-schedule').onclick=refreshSchedule;

  async function refreshAlarms(){
    try{
      const d=await checkedFetch('/api/ops/alarms?active='+$('alarm-active').checked);
      $('ops-alarms').innerHTML=table([['id','Mã số'],['severity','Mức độ'],['message','Nội dung cảnh báo'],['raised','Thời điểm phát sinh'],['state','Trạng thái vòng đời'],['ack_by','Người tiếp nhận'],['ack_note','Ghi chú xử lý']],d.map(a=>({...a,raised:date(a.raised_at),state:(a.cleared_at?'ĐÃ HẾT LỖI':'ĐANG CÓ LỖI')+(a.ack_at?' / ĐÃ XÁC NHẬN':' / CHƯA XÁC NHẬN')})));
      const active=await checkedFetch('/api/ops/alarms?active=true');
      $('kpi-alarms').querySelector('strong').textContent=active.length;
    }catch(e){$('ops-alarms').textContent='Chưa tải được danh sách cảnh báo: '+e.message;$('kpi-alarms').querySelector('strong').textContent='—';}
  }

  async function refreshTrend(){
    try{
      const d=await checkedFetch('/api/ops/trends?hours='+$('trend-hours').value);const key=$('trend-signal').value;const points=d.points.filter(p=>Number.isFinite(p[key]));
      if(!points.length){$('ops-trend').innerHTML='<p class="ops-empty">Chưa có mẫu tín hiệu trong khoảng thời gian này.</p>';return;}
      const lo=Math.min(...points.map(p=>p[key])),hi=Math.max(...points.map(p=>p[key]));const start=points[0].stamp,end=points.at(-1).stamp;
      const x=p=>50+840*(p.stamp-start)/(end-start||1),y=p=>185-155*(p[key]-lo)/(hi-lo||1);let path='';
      points.forEach((p,i)=>path+=`${i===0||p.gap_before?'M':'L'}${x(p).toFixed(2)},${y(p).toFixed(2)} `);
      $('ops-trend').innerHTML=`<svg viewBox="0 0 920 230" role="img" aria-label="Biểu đồ ${esc(key)}"><path d="M50 20V185H900" stroke="#111111" stroke-width="1.5" fill="none"/><line x1="50" y1="102.5" x2="900" y2="102.5" stroke="#d8d8d2" stroke-dasharray="4 4"/><text x="6" y="30">${fmt(hi)}</text><text x="6" y="185">${fmt(lo)}</text><path d="${path}" stroke="#ea580c" fill="none" stroke-width="2.2"/>${points.length===1?`<circle cx="50" cy="185" r="4" fill="#ea580c"/>`:''}<text x="50" y="218">${esc(date(start))}</text><text x="680" y="218">${esc(date(end))}</text></svg>`;
      $('trend-note').textContent=`${d.note} Đang hiển thị ${points.length} điểm lấy mẫu (chu kỳ gộp ${fmt(d.bucket_seconds)} giây; mẫu mới nhất cách đây ${fmt(d.last_age_seconds)} giây; lưu trữ tối đa 7 ngày).`;
    }catch(e){$('trend-note').textContent='Không tải được đồ thị xu hướng: '+e.message;}
  }

  $('alarm-active').onchange=refreshAlarms;$('analytics-hours').onchange=refreshAnalytics;$('trend-hours').onchange=$('trend-signal').onchange=refreshTrend;
  $('alarm-ack-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{await checkedFetch('/api/ops/alarms/'+f.get('alarm_id')+'/ack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({note:f.get('note')})});$('alarm-feedback').textContent='Đã ghi nhận tiếp nhận cảnh báo. Trạng thái thiết bị giữ nguyên.';refreshAlarms();}catch(e){$('alarm-feedback').textContent=e.message;}};
  $('ops-scenario').onsubmit=async e=>{e.preventDefault();const body=Object.fromEntries(new FormData(e.target));Object.keys(body).filter(k=>k!=='sales_id').forEach(k=>body[k]=Number(body[k]));try{const d=await checkedFetch('/api/ops/scenario',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});$('scenario-output').innerHTML=`<h3>${d.feasible?'Phương án khả thi trong giới hạn kiểm tra':'Phương án có ràng buộc chưa đáp ứng'}</h3><p>Thời gian chuẩn: <b>${fmt(d.baseline_minutes)} phút</b> → Phương án mô phỏng: <b>${fmt(d.scenario_minutes)} phút</b> · Chênh lệch: ${fmt(d.delta_minutes)} phút</p><p>Dự kiến hoàn thành nếu bắt đầu ngay: ${esc(date(d.estimated_finish_if_started_now))} · Trễ hạn: ${fmt(d.late_minutes)} phút</p><ul>${[...d.constraints,...d.assumptions].map(s=>`<li>${esc(window.viText?window.viText(s):s)}</li>`).join('')}</ul>${table([['item_code','Vật tư cần dùng'],['required','Nhu cầu (gồm dự phòng)'],['available_released','Khả dụng đã duyệt'],['shortage','Còn thiếu']],d.materials)}`;}catch(e){$('scenario-output').textContent=window.viText?window.viText(e.message):e.message;}};

  function refreshContext(){
    const good=liveData.data_quality==='GOOD' && Date.now()-Date.parse(liveData.timestamp)<5000;
    $('ops-context-state').textContent=`${good?'TRỰC TUYẾN':'CHƯA ĐỒNG BỘ'} · Lệnh: ${liveData.order_id||'Chưa nạp'} · Máy: ${vi(liveData.state||'UNKNOWN')} (Chuẩn trạng thái: ${vi(liveData.packml_state)||'—'}) · Người dùng: ${identity.username||'Khách'} (${vi(identity.role)}) · Ca: ${factoryData?.shifts?.find(s=>!s.ended_at)?.name||'Chưa mở'}`;
    $('kpi-good').querySelector('strong').textContent=good?fmt(liveData.good_count):'—';
    $('kpi-wip').querySelector('strong').textContent=good?fmt(liveData.wip_count):'—';
    $('ops-health-note').textContent=good?'Luồng dữ liệu thiết bị có chữ ký bảo mật hợp lệ · Bấm vào ô Sản lượng đạt để mở hồ sơ chi tiết, thống kê chất lượng và xuất dữ liệu liên tầng.':'Dữ liệu từ thiết bị chưa đủ mới để khẳng định trạng thái chuyền. Vui lòng kiểm tra kết nối hoặc xem bảng cảnh báo.';
    $('alarm-ack-form').querySelector('button').disabled=!['admin','operator','maintenance'].includes(identity.role);
  }

  show(location.hash.slice(1));refreshContext();refreshAlarms();refreshTrend();refreshAnalytics();verifyAuditChain();refreshSchedule();
  setInterval(refreshContext,1000);setInterval(()=>{refreshAlarms();if(!pages.alarms.hidden)refreshTrend();if(!pages.analytics.hidden){refreshAnalytics();verifyAuditChain();}if(!pages.scenario.hidden)refreshSchedule();},5000);
});
