// Phân hệ nghiệp vụ nhà máy: Đơn hàng khách, Kho & Kiểm soát chất lượng, Ca/Bảo trì, Giao hàng & Truy xuất lô
const factoryRoot = document.getElementById('factory-workspace');
for (const [role,label] of [['warehouse','Thủ kho vật tư & thành phẩm'],['quality','Kiểm soát chất lượng'],['maintenance','Kỹ thuật bảo trì']]) {
  document.getElementById('new-role').add(new Option(label,role));
}

factoryRoot.innerHTML = `
  <div class="panel-header"><h2>NGHIỆP VỤ ĐIỀU HÀNH NHÀ MÁY</h2><span class="badge badge-info">ĐƠN HÀNG → LÔ VẬT TƯ → GIAO HÀNG</span></div>
  <p class="muted">1. Mở ca &amp; chuẩn bị mặt hàng → 2. Đơn khách &amp; tính vật tư → 3. Nhập kho &amp; duyệt chất lượng → 4. Lập lệnh &amp; nạp chuyền → 5. Duyệt thành phẩm → 6. Xuất giao hàng.</p>
  <p id="factory-feedback" role="status" aria-live="polite">Các lô tồn đầu kỳ đang ở trạng thái Tạm giữ chờ kiểm định, cần duyệt Đạt trước khi đưa vào sản xuất.</p>
  <nav class="factory-tabs" aria-label="Phân hệ nhà máy"></nav>
  <div id="factory-stations" class="station-grid"></div>
  <section data-factory-page="sales"><h3>Đơn đặt hàng của khách &amp; hoạch định nhu cầu vật tư</h3><div id="sales-form"></div><div id="sales-table"></div><div id="mrp-table"></div></section>
  <section data-factory-page="materials" hidden><h3>Nhập kho theo chứng từ &amp; kiểm soát chất lượng lô hàng</h3><div id="receipt-form"></div><div id="quality-form"></div><div id="lots-table"></div></section>
  <section data-factory-page="operations" hidden><h3>Quản lý ca làm việc · Đổi mặt hàng · Phiếu bảo trì</h3><div id="shift-form"></div><div id="setup-form"></div><div id="maintenance-form"></div><div id="station-form"></div><div id="operations-table"></div></section>
  <section data-factory-page="shipping" hidden><h3>Xuất kho giao hàng từ lô thành phẩm đạt chất lượng</h3><div id="shipment-form"></div><div id="shipments-table"></div></section>
  <section data-factory-page="trace" hidden><h3>Truy xuất nguồn gốc hai chiều &amp; khoanh vùng thu hồi lô</h3><div id="trace-form"></div><div id="trace-result"></div><details><summary>Nhật ký nghiệp vụ gần nhất</summary><div id="factory-audit"></div></details></section>`;

const pages = [
  ['sales','Đơn khách & Vật tư'],
  ['materials','Kho & Chất lượng'],
  ['operations','Ca & Bảo trì'],
  ['shipping','Xuất giao hàng'],
  ['trace','Truy xuất lô']
];
for (const [key,label] of pages) {
  const button = document.createElement('button'); button.className='btn btn-secondary'; button.textContent=label;
  button.onclick = () => {
    factoryRoot.querySelectorAll('[data-factory-page]').forEach(p=>p.hidden=p.dataset.factoryPage!==key);
    factoryRoot.querySelectorAll('.factory-tabs button').forEach(b=>b.classList.toggle('selected',b===button));
  };
  factoryRoot.querySelector('nav').append(button);
}
factoryRoot.querySelector('nav button').classList.add('selected');

const message = text => document.getElementById('factory-feedback').textContent=text;
let factoryData = null;

const config = {
  sales: {target:'sales-form',roles:['planner'],path:'/api/factory/sales',title:'Tạo đơn đặt hàng khách',fields:[['sales_id','Mã đơn khách'],['customer','Tên khách hàng'],['product_code','Mặt hàng','products'],['quantity','Số lượng đặt','number'],['due_date','Hạn giao hàng','datetime-local']]},
  receipt: {target:'receipt-form',roles:['warehouse'],path:'/api/factory/receipts',title:'Nhập kho vật tư (lô chờ duyệt)',fields:[['receipt_id','Mã phiếu nhập'],['lot_id','Mã lô nhà cung cấp'],['supplier','Nhà cung cấp'],['item_code','Vật tư nhập','items'],['quantity','Số lượng nhập','number']]},
  quality: {target:'quality-form',roles:['quality'],path:'/api/factory/quality',title:'Ghi quyết định kiểm định chất lượng',fields:[['lot_id','Lô cần kiểm định','lots'],['decision','Kết luận kiểm định',['HOLD','RELEASED','REJECTED']],['sample_size','Cỡ mẫu kiểm tra','number'],['defects','Số mẫu lỗi','number'],['reason','Lý do / biên bản kiểm tra']]},
  shift: {target:'shift-form',roles:['operator'],path:'/api/factory/shifts',title:'Mở / Đóng ca sản xuất',fields:[['shift_id','Mã ca'],['name','Tên ca / tổ vận hành'],['action','Thao tác',['OPEN','CLOSE']]]},
  setup: {target:'setup-form',roles:['operator'],path:'/api/factory/setup',title:'Xác nhận vệ sinh & đổi mặt hàng',fields:[['product_code','Mặt hàng chuẩn bị chạy','products'],['reason','Biên bản vệ sinh & chuẩn bị chuyền'],['clean_verified','Đã xác minh vệ sinh đường ống','checkbox'],['line_clearance','Đã dọn sạch vật tư mặt hàng trước','checkbox']]},
  maintenance: {target:'maintenance-form',roles:['maintenance'],path:'/api/factory/maintenance',title:'Lập / Đóng phiếu bảo trì trạm',fields:[['job_id','Mã phiếu bảo trì'],['station','Trạm thiết bị',['INFEED','FILLING','CAPPING','QC','PACKING']],['action','Thao tác',['OPEN','CLOSE']],['reason','Mô tả hư hỏng / kết quả xử lý']]},
  station: {target:'station-form',roles:['operator'],path:'/api/control',title:'Mô phỏng sự cố / khôi phục từng trạm',fields:[['station','Chọn trạm',['INFEED','FILLING','CAPPING','QC','PACKING']],['command','Thao tác',['INJECT_STATION_FAULT','CLEAR_STATION_FAULT']]]},
  shipment: {target:'shipment-form',roles:['warehouse'],path:'/api/factory/shipments',title:'Lập phiếu xuất giao hàng',fields:[['shipment_id','Mã phiếu giao'],['sales_id','Đơn đặt hàng khách','sales'],['lot_id','Lô thành phẩm xuất','finished'],['quantity','Số lượng chai giao','number']]},
};

for (const [key,cfg] of Object.entries(config)) {
  const form=document.createElement('form'); form.className='factory-form'; form.dataset.roles=cfg.roles.join(',');
  const heading=document.createElement('h4'); heading.textContent=cfg.title; form.append(heading);
  for (const [name,label,type='text'] of cfg.fields) {
    const wrapper=document.createElement('label'); wrapper.textContent=label;
    const select=Array.isArray(type)||['products','items','lots','sales','finished'].includes(type);
    const input=document.createElement(select?'select':'input'); input.name=name; input.required=type!=='checkbox';
    if (select) {
      if(Array.isArray(type)) {
        for(const value of type) {
          const optionLabel = (key==='shift'||key==='maintenance') && value==='OPEN' ? 'Mở mới'
            : (key==='shift'||key==='maintenance') && value==='CLOSE' ? 'Đóng lại'
            : window.viLabel(value);
          input.add(new Option(optionLabel, value));
        }
      } else input.dataset.source=type;
    } else {
      input.type=type;
      if(type==='number') {input.min=['sample_size','defects'].includes(name)?'0':'0.000001';input.max='10000000';input.step=name==='quantity'&&key==='receipt'?'any':'1';}
      if(type==='text') input.maxLength=['reason','customer','supplier'].includes(name)?500:60;
      if(type==='datetime-local') {const date=new Date(Date.now()+86400000);date.setMinutes(date.getMinutes()-date.getTimezoneOffset());input.value=date.toISOString().slice(0,16);}
    }
    wrapper.append(input); form.append(wrapper);
  }
  const submit=document.createElement('button');submit.type='submit';submit.className='btn btn-primary';submit.textContent=cfg.title;form.append(submit);
  form.onsubmit=async event=>{
    event.preventDefault();const p={};
    for(const [name,,type] of cfg.fields) {const input=form.elements.namedItem(name);p[name]=type==='number'?Number(input.value):type==='checkbox'?input.checked:type==='datetime-local'?new Date(input.value).toISOString():input.value.trim();}
    submit.disabled=true;
    try {
      const result=await checkedFetch(cfg.path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});
      message(`${cfg.title}: ${window.viLabel(result.status||'Đã ghi nhận')}${result.command_id?' · đang chờ thiết bị xác nhận':''}`);
      if(key==='station')document.getElementById('command-feedback').textContent=`${cfg.title}: ${window.viLabel(result.status)} · Mã ${result.command_id.slice(0,8)}`;
      await fetchFactory();
    }
    catch(error){const msg=window.viText?window.viText(error.message):error.message;message(msg);if(key==='station')document.getElementById('command-feedback').textContent=msg;}
    finally{factoryPermissions();}
  };
  document.getElementById(cfg.target).append(form);
}

const traceForm=document.createElement('form');traceForm.className='factory-form';
traceForm.innerHTML='<label>Chọn lô nguyên vật liệu hoặc thành phẩm cần tra cứu<select name="lot_id" data-source="lots" required></select></label><button class="btn btn-primary">Truy xuất phả hệ lô</button>';
traceForm.onsubmit=async event=>{event.preventDefault();await showTrace(traceForm.elements.lot_id.value.trim());};
document.getElementById('trace-form').append(traceForm);

function factoryPermissions(){
  document.querySelectorAll('.factory-form[data-roles]').forEach(form=>{const allowed=identity.role==='admin'||form.dataset.roles.split(',').includes(identity.role);form.querySelectorAll('button,input,select').forEach(e=>e.disabled=!allowed);});
  factoryRoot.querySelectorAll('[data-plan]').forEach(b=>b.disabled=!['admin','planner'].includes(identity.role));
}

const TRANSLATED_COLS = new Set(['status','origin','station','action','decision','kind','item_code','product_code','lot_id','reference','actor']);
const TEXT_COLS = new Set(['reason','resolution']);
const DATE_COLS = new Set(['created_at','started_at','ended_at','closed_at']);

function table(id,columns,rows,actions){
  const root=typeof id==='string'?document.getElementById(id):id;root.replaceChildren();
  if(!rows.length){root.textContent='Chưa có dữ liệu.';return;}
  const wrap=document.createElement('div');wrap.className='factory-table-wrap';const t=document.createElement('table');
  const head=t.createTHead().insertRow();for(const [,label] of columns){const th=document.createElement('th');th.textContent=label;head.append(th);}if(actions)head.append(document.createElement('th'));
  const body=t.createTBody();
  for(const row of rows){
    const tr=body.insertRow();
    for(const [key] of columns){
      const raw = row[key];
      const cell = tr.insertCell();
      if (typeof raw === 'number') {
        cell.textContent = Number(raw.toFixed(3)).toLocaleString('vi-VN');
      } else if (raw == null || raw === '') {
        cell.textContent = '—';
      } else if (key === 'detail') {
        cell.textContent = window.viDetail(raw);
      } else if (DATE_COLS.has(key)) {
        const dt = new Date(raw);
        cell.textContent = Number.isNaN(dt.getTime()) ? raw : dt.toLocaleString('vi-VN');
      } else if (TRANSLATED_COLS.has(key)) {
        const translated = window.viCode(raw);
        cell.textContent = translated;
        if (translated !== String(raw)) cell.title = String(raw);
      } else if (TEXT_COLS.has(key)) {
        cell.textContent = window.viText(raw);
      } else {
        cell.textContent = raw;
      }
    }
    if(actions)actions(tr.insertCell(),row);
  }
  wrap.append(t);root.append(wrap);
}

function action(cell,label,fn,plan=false){const b=document.createElement('button');b.className='btn btn-sm btn-secondary';b.textContent=label;if(plan)b.dataset.plan='true';b.onclick=()=>fn().catch(e=>message(e.message));cell.append(b);}

function fillChoices(){
  factoryRoot.querySelectorAll('select[data-source]').forEach(select=>{
    const source=select.dataset.source;let values=[];
    if(source==='products')values=factoryData.products.filter(p=>p.product_code!=='PROD_ENERGY_330').map(p=>[p.product_code,p.product_name]);
    if(source==='items')values=factoryData.items.filter(i=>i.item_type!=='FINISHED_GOOD').map(i=>[i.item_code,`${i.item_name} (${window.viLabel(i.unit)})`]);
    if(source==='lots'||source==='finished')values=factoryData.lots.filter(l=>source!=='finished'||l.origin==='PRODUCTION').map(l=>[l.lot_id,`${window.viCode(l.lot_id)} · ${window.viLabel(l.status)} · Tồn: ${Number(l.quantity).toLocaleString('vi-VN')}`]);
    if(source==='sales')values=factoryData.sales.map(s=>[s.sales_id,`${s.sales_id} · ${s.customer}`]);
    const serialized=JSON.stringify(values);if(select.dataset.options===serialized)return;
    const prior=select.value;select.replaceChildren();for(const [value,label] of values)select.add(new Option(label,value));if(values.some(v=>v[0]===prior))select.value=prior;select.dataset.options=serialized;
  });
}

async function showMrp(id){
  const result=await checkedFetch(`/api/factory/sales/${encodeURIComponent(id)}/mrp`);
  table('mrp-table',[['item_code','Vật tư cần dùng'],['required','Nhu cầu (gồm dự phòng 10%)'],['available_released','Khả dụng đã duyệt'],['shortage','Còn thiếu']],result.materials);
  message(`${id}: ${result.ready?'Đủ vật tư đã duyệt chất lượng':'Còn thiếu vật tư hoặc lô chưa duyệt Đạt'}`);
}

async function showTrace(id){
  try {
    const data=await checkedFetch('/api/factory/trace/'+encodeURIComponent(id));const root=document.getElementById('trace-result');root.replaceChildren();
    const title=document.createElement('p');title.textContent=`${window.viCode(data.lot.lot_id)} · Vật tư: ${window.viLabel(data.lot.item_code)} · Trạng thái: ${window.viLabel(data.lot.status)} · Nguồn gốc: ${window.viLabel(data.lot.origin)}`;root.append(title);
    if(!data.executions.length){root.append(document.createTextNode('Chưa có lần chạy sản xuất nào tiêu thụ lô này.'));return;}
    for(const entry of data.executions){
      const heading=document.createElement('h4');heading.textContent=`Lệnh sản xuất ${entry.execution.order_id} → ${window.viCode(entry.execution.execution_id)}`;root.append(heading);
      for(const [cols,rows] of [
        [[['lot_id','Lô nguyên liệu đầu vào'],['item_code','Vật tư'],['consumed','Đã tiêu hao'],['status','Trạng thái CL']],entry.materials],
        [[['lot_id','Lô thành phẩm tạo ra'],['quantity','Tồn còn lại'],['status','Trạng thái CL']],entry.finished_lots],
        [[['shipment_id','Phiếu giao bị ảnh hưởng'],['sales_id','Mã đơn khách'],['customer','Khách hàng'],['quantity','Số lượng đã giao']],entry.shipments]
      ]){const box=document.createElement('div');root.append(box);table(box,cols,rows);}
    }
  }catch(error){message(window.viText(error.message));}
}

async function fetchFactory(){
  try {
    factoryData=await checkedFetch('/api/factory/overview');fillChoices();
    if(document.getElementById('factory-feedback').textContent.startsWith('Không tải được nghiệp vụ:'))message('Đã kết nối lại. Dữ liệu nghiệp vụ đã cập nhật.');
    table('sales-table',[['sales_id','Mã đơn khách'],['customer','Khách hàng'],['product_code','Mặt hàng'],['quantity','Số đặt'],['shipped_quantity','Đã giao'],['order_id','Mã lệnh SX'],['status','Trạng thái']],factoryData.sales,(cell,row)=>{
      action(cell,'Tính vật tư',()=>showMrp(row.sales_id));
      if(!row.order_id)action(cell,'Lập lệnh SX',async()=>{const r=await checkedFetch(`/api/factory/sales/${encodeURIComponent(row.sales_id)}/plan`,{method:'POST'});message(`Đã lập lệnh ${r.order_id}. Xuống bảng Danh sách lệnh sản xuất để nạp vào chuyền khi sẵn sàng.`);await fetchFactory();await fetchOrdersAndInventory();},true);
    });
    table('lots-table',[['lot_id','Lô hàng'],['item_code','Vật tư / Thành phẩm'],['quantity','Tồn thực tế'],['reserved_quantity','Đang giữ chỗ'],['available_quantity','Khả dụng'],['status','Chất lượng'],['origin','Nguồn gốc']],factoryData.lots);
    table('shipments-table',[['shipment_id','Mã phiếu giao'],['sales_id','Mã đơn khách'],['lot_id','Lô thành phẩm'],['quantity','Đã giao'],['actor','Người xuất'],['created_at','Thời điểm']],factoryData.shipments);
    const op=document.getElementById('operations-table');op.replaceChildren();
    for(const [title,cols,rows] of [
      ['Lịch sử ca sản xuất',[['shift_id','Mã ca'],['name','Tên ca'],['started_at','Giờ mở'],['ended_at','Giờ đóng']],factoryData.shifts],
      ['Xác nhận đổi mặt hàng & vệ sinh chuyền',[['product_code','Mặt hàng'],['reason','Biên bản'],['actor','Người xác nhận'],['created_at','Thời điểm']],factoryData.changeovers],
      ['Phiếu bảo trì thiết bị',[['job_id','Mã phiếu'],['station','Trạm'],['status','Trạng thái'],['reason','Nội dung lỗi'],['resolution','Kết quả khắc phục']],factoryData.maintenance]
    ]){const h=document.createElement('h4');h.textContent=title;const div=document.createElement('div');op.append(h,div);table(div,cols,rows);}
    table('factory-audit',[['created_at','Thời điểm'],['actor','Người thao tác'],['action','Nghiệp vụ'],['reference','Chứng từ'],['detail','Chi tiết']],factoryData.audit);
    factoryPermissions();
  }catch(error){message('Không tải được nghiệp vụ: '+error.message);}
}

function renderStations(){
  const root=document.getElementById('factory-stations');root.replaceChildren();
  if(liveData.routing_version!=='PET-5ST-V1'){const empty=document.createElement('p');empty.className='station-summary';empty.textContent='Chưa có lần chạy đang hoạt động trên quy trình 5 trạm: Cấp phôi → Chiết rót → Đóng nắp → Kiểm tra chất lượng → Đóng thùng.';root.append(empty);return;}
  const summary=document.createElement('p');summary.className='station-summary';summary.textContent=`Cân bằng dòng chảy: Đã cấp vào ${liveData.started_units} = Đạt ${liveData.good_count} + Phế phẩm ${liveData.scrap_count} + Đang trên chuyền ${liveData.wip_count} · Chất lượng dữ liệu: ${window.viLabel(liveData.data_quality)}`;root.append(summary);
  for(const [index,s] of (liveData.stations||[]).entries()){
    const card=document.createElement('article');card.className='station-card';card.dataset.state=s.status;
    const h=document.createElement('h4');h.textContent=window.viLabel(s.station);
    const p=document.createElement('p');p.textContent=liveData.data_quality==='GOOD'?window.viLabel(s.status):'Dữ liệu cũ';
    const detail=document.createElement('small');detail.textContent=`Qua trạm: ${s.completed} · Lỗi: ${Math.round(s.fault_sec)}s · Bị chặn: ${Math.round(s.blocked_sec)}s${index<4?' · Đệm '+liveData.buffers[index]+'/'+liveData.buffer_capacity:''}`;
    card.append(h,p,detail);root.append(card);
  }
}

fetchFactory();factoryPermissions();setInterval(fetchFactory,5000);setInterval(()=>{factoryPermissions();renderStations();},1000);
