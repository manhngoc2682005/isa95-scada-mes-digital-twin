"""G3/G6 factory workflow: lot-controlled stock, orders, QC, shipping, line readiness & tamper-evident audit chain."""
import hashlib
import json
import math
from datetime import datetime
import production as db

STATIONS = ('INFEED','FILLING','CAPPING','QC','PACKING')
CIP_MATRIX = {
    ('PROD_WATER_500','PROD_WATER_500'): (5, 'HOT_WATER_RINSE', 'Tráng nước tinh khiết cùng SKU'),
    ('PROD_WATER_500','PROD_TEA_450'): (15, 'SANITIZE_AND_PURGE', 'Khử trùng đường ống và xả đầu chiết sang Trà'),
    ('PROD_TEA_450','PROD_TEA_450'): (10, 'WARM_RINSE', 'Tráng ấm chống kết tủa dịch trà giữa hai mẻ'),
    ('PROD_TEA_450','PROD_WATER_500'): (45, 'FULL_CAUSTIC_CIP', 'CIP 3 bước (Kiềm NaOH → Axit → Nước RO) khử mùi và màu trà'),
}

def migrate():
    with db.transaction() as c:
        for sql in [
            'CREATE TABLE IF NOT EXISTS material_lots(lot_id TEXT PRIMARY KEY,item_code TEXT NOT NULL REFERENCES inventory(item_code),quantity REAL NOT NULL CHECK(quantity>=0),status TEXT NOT NULL,origin TEXT NOT NULL,reference TEXT NOT NULL,created_at TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS material_allocations(execution_id TEXT NOT NULL REFERENCES executions(execution_id),lot_id TEXT NOT NULL REFERENCES material_lots(lot_id),reserved REAL NOT NULL,consumed REAL NOT NULL DEFAULT 0,PRIMARY KEY(execution_id,lot_id))',
            'CREATE TABLE IF NOT EXISTS receipts(receipt_id TEXT PRIMARY KEY,lot_id TEXT NOT NULL UNIQUE REFERENCES material_lots(lot_id),supplier TEXT NOT NULL,quantity REAL NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS customer_orders(sales_id TEXT PRIMARY KEY,customer TEXT NOT NULL,product_code TEXT NOT NULL REFERENCES products(product_code),quantity INTEGER NOT NULL,due_date TEXT NOT NULL,order_id TEXT UNIQUE REFERENCES production_orders(order_id),status TEXT NOT NULL,created_at TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS shipments(shipment_id TEXT PRIMARY KEY,sales_id TEXT NOT NULL REFERENCES customer_orders(sales_id),lot_id TEXT NOT NULL REFERENCES material_lots(lot_id),quantity INTEGER NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS quality_decisions(id INTEGER PRIMARY KEY,lot_id TEXT NOT NULL REFERENCES material_lots(lot_id),decision TEXT NOT NULL,reason TEXT NOT NULL,sample_size INTEGER NOT NULL,defects INTEGER NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS maintenance_jobs(job_id TEXT PRIMARY KEY,station TEXT NOT NULL,reason TEXT NOT NULL,status TEXT NOT NULL,resolution TEXT,actor TEXT NOT NULL,created_at TEXT NOT NULL,closed_at TEXT)',
            'CREATE TABLE IF NOT EXISTS shift_sessions(shift_id TEXT PRIMARY KEY,name TEXT NOT NULL,started_at TEXT NOT NULL,ended_at TEXT,actor TEXT NOT NULL)',
            'CREATE UNIQUE INDEX IF NOT EXISTS one_active_shift ON shift_sessions((1)) WHERE ended_at IS NULL',
            'CREATE TABLE IF NOT EXISTS changeovers(id INTEGER PRIMARY KEY,product_code TEXT NOT NULL REFERENCES products(product_code),reason TEXT NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS factory_executions(execution_id TEXT PRIMARY KEY REFERENCES executions(execution_id),shift_id TEXT NOT NULL REFERENCES shift_sessions(shift_id),changeover_id INTEGER NOT NULL REFERENCES changeovers(id),routing_version TEXT NOT NULL,latest_snapshot TEXT)',
            'CREATE TABLE IF NOT EXISTS factory_audit(id INTEGER PRIMARY KEY,action TEXT NOT NULL,reference TEXT NOT NULL,detail TEXT NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL)',
        ]:
            c.execute(sql)
        if not c.execute('SELECT 1 FROM schema_versions WHERE version=4').fetchone():
            for r in c.execute('SELECT * FROM inventory WHERE quantity>0').fetchall():
                c.execute('INSERT INTO material_lots VALUES(?,?,?,\'HOLD\',\'OPENING_UNVERIFIED\',\'MIGRATION_G3\',?)',('OPENING-'+r['item_code'],r['item_code'],r['quantity'],db.now()))
            c.execute('INSERT INTO schema_versions VALUES(4,?)',(db.now(),))
        cols = [r[1] for r in c.execute('PRAGMA table_info(factory_audit)').fetchall()]
        if 'prev_hash' not in cols:
            c.execute("ALTER TABLE factory_audit ADD COLUMN prev_hash TEXT DEFAULT 'GENESIS'")
            c.execute("ALTER TABLE factory_audit ADD COLUMN entry_hash TEXT DEFAULT ''")
            prev = 'GENESIS'
            for r in c.execute('SELECT id,action,reference,detail,actor,created_at FROM factory_audit ORDER BY id').fetchall():
                raw = f"{prev}|{r['action']}|{r['reference']}|{r['detail']}|{r['actor']}|{r['created_at']}"
                eh = hashlib.sha256(raw.encode('utf-8')).hexdigest()
                c.execute('UPDATE factory_audit SET prev_hash=?,entry_hash=? WHERE id=?',(prev,eh,r['id']))
                prev = eh

def audit(c,action,ref,detail,actor):
    stamp = db.now()
    detail_str = json.dumps(detail,ensure_ascii=False,sort_keys=True)
    last = c.execute("SELECT entry_hash FROM factory_audit WHERE entry_hash!='' ORDER BY id DESC LIMIT 1").fetchone()
    prev = last[0] if last and last[0] else 'GENESIS'
    raw = f"{prev}|{action}|{ref}|{detail_str}|{actor}|{stamp}"
    eh = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    c.execute('INSERT INTO factory_audit(action,reference,detail,actor,created_at,prev_hash,entry_hash) VALUES(?,?,?,?,?,?,?)',(action,ref,detail_str,actor,stamp,prev,eh))

def verify_audit_chain():
    entries = db.rows('SELECT id,action,reference,detail,actor,created_at,prev_hash,entry_hash FROM factory_audit ORDER BY id')
    prev = 'GENESIS'
    broken = []
    for e in entries:
        raw = f"{prev}|{e['action']}|{e['reference']}|{e['detail']}|{e['actor']}|{e['created_at']}"
        expected = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        if e.get('prev_hash') != prev or e.get('entry_hash') != expected:
            broken.append({'id':e['id'],'reference':e['reference'],'expected_hash':expected,'actual_hash':e.get('entry_hash')})
        prev = e.get('entry_hash') or expected
    return {
        'standard': 'FDA 21 CFR Part 11 / EU Annex 11 Tamper-Evident Hash Chain',
        'algorithm': 'SHA-256 Chained Ledger',
        'total_records': len(entries),
        'intact': len(broken) == 0,
        'head_hash': prev,
        'broken_entries': broken,
        'verified_at': db.now()
    }

def required(c,table,key,value):
    row = c.execute(f'SELECT * FROM {table} WHERE {key}=?',(value,)).fetchone()
    if not row:
        raise db.Conflict('Không tìm thấy '+str(value))
    return row

def idle(c):
    if c.execute("SELECT 1 FROM executions WHERE status NOT IN ('COMPLETED','REJECTED')").fetchone():
        raise db.Conflict('Đang có lệnh sản xuất chưa kết thúc; chưa thể đổi ca hoặc đổi mặt hàng.')

def lots():
    return db.rows('SELECT l.*,COALESCE(SUM(a.reserved),0) AS reserved_quantity,l.quantity-COALESCE(SUM(a.reserved),0) AS available_quantity FROM material_lots l LEFT JOIN material_allocations a USING(lot_id) GROUP BY l.lot_id ORDER BY l.created_at DESC,l.lot_id')

def receive(p,actor):
    with db.transaction() as c:
        old = c.execute('SELECT r.*,l.item_code FROM receipts r JOIN material_lots l USING(lot_id) WHERE receipt_id=?',(p['receipt_id'],)).fetchone()
        if old:
            if any(old[k]!=p[k] for k in ('lot_id','item_code','supplier','quantity')):
                raise db.Conflict('Mã phiếu nhập đã tồn tại với nội dung khác.')
            return dict(old)
        item = required(c,'inventory','item_code',p['item_code'])
        if item['item_type']=='FINISHED_GOOD':
            raise db.Conflict('Phiếu này chỉ dùng nhập nguyên vật liệu hoặc bao bì; thành phẩm được sinh tự động từ lệnh sản xuất.')
        if item['unit']!='liters' and p['quantity'] != int(p['quantity']):
            raise db.Conflict('Số lượng bao bì phải là số nguyên.')
        c.execute('INSERT INTO material_lots VALUES(?,?,?,\'HOLD\',\'RECEIPT\',?,?)',(p['lot_id'],p['item_code'],p['quantity'],p['receipt_id'],db.now()))
        c.execute('INSERT INTO receipts VALUES(?,?,?,?,?,?)',(p['receipt_id'],p['lot_id'],p['supplier'],p['quantity'],actor,db.now()))
        c.execute('UPDATE inventory SET quantity=quantity+? WHERE item_code=?',(p['quantity'],p['item_code']))
        c.execute("INSERT INTO stock_movements(reference,item_code,kind,quantity,created_at) VALUES(?,?,'PURCHASE_RECEIPT',?,?)",('RCPT-'+p['receipt_id'],p['item_code'],p['quantity'],db.now()))
        audit(c,'RECEIPT',p['receipt_id'],p,actor)
    return {'status':'HOLD','lot_id':p['lot_id']}

def quality(p,actor):
    with db.transaction() as c:
        lot = required(c,'material_lots','lot_id',p['lot_id'])
        if p['defects']>p['sample_size']:
            raise db.Conflict('Số mẫu lỗi không thể lớn hơn cỡ mẫu kiểm tra.')
        if p['decision']=='RELEASED':
            if p['sample_size']<1 or p['defects']>0:
                raise db.Conflict('Quy tắc kiểm định chất lượng: cỡ mẫu phải lớn hơn 0 và số mẫu lỗi bằng 0 mới được duyệt Đạt.')
            if lot['origin']=='PRODUCTION' and c.execute("SELECT 1 FROM material_allocations a JOIN material_lots l USING(lot_id) WHERE a.execution_id=? AND a.consumed>0 AND l.status!='RELEASED'",(lot['reference'],)).fetchone():
                raise db.Conflict('Lô nguyên liệu đầu vào liên quan đang Tạm giữ hoặc Bị loại bỏ; chưa thể duyệt Đạt thành phẩm.')
        c.execute('UPDATE material_lots SET status=? WHERE lot_id=?',(p['decision'],p['lot_id']))
        c.execute('INSERT INTO quality_decisions(lot_id,decision,reason,sample_size,defects,actor,created_at) VALUES(?,?,?,?,?,?,?)',(p['lot_id'],p['decision'],p['reason'],p['sample_size'],p['defects'],actor,db.now()))
        audit(c,'QC_'+p['decision'],p['lot_id'],p,actor)
    return {'status':p['decision']}

def sales(p,actor):
    with db.transaction() as c:
        required(c,'products','product_code',p['product_code'])
        c.execute("INSERT INTO customer_orders VALUES(?,?,?,?,?,NULL,'OPEN',?)",(p['sales_id'],p['customer'],p['product_code'],p['quantity'],p['due_date'],db.now()))
        audit(c,'SALES_ORDER',p['sales_id'],p,actor)
    return {'sales_id':p['sales_id'],'status':'OPEN'}

def mrp(sales_id):
    with db.transaction() as c:
        sale = required(c,'customer_orders','sales_id',sales_id)
        budget = math.ceil(sale['quantity']*1.1)
        materials = []
        for b in c.execute('SELECT * FROM bom_items WHERE product_code=?',(sale['product_code'],)).fetchall():
            available = c.execute("SELECT COALESCE(SUM(l.quantity-COALESCE((SELECT SUM(a.reserved) FROM material_allocations a WHERE a.lot_id=l.lot_id),0)),0) FROM material_lots l WHERE item_code=? AND status='RELEASED'",(b['item_code'],)).fetchone()[0]
            need = budget*b['per_unit']
            materials.append({'item_code':b['item_code'],'required':need,'available_released':available,'shortage':max(0,need-available)})
        return {'sales_id':sales_id,'attempt_budget':budget,'materials':materials,'ready':bool(materials) and all(m['shortage']<1e-8 for m in materials),'note':'Tính nhu cầu vật tư cho toàn bộ đơn hàng (đã cộng dự phòng hao hụt 10%).'}

def plan(sales_id,actor):
    with db.transaction() as c:
        sale = required(c,'customer_orders','sales_id',sales_id)
        if sale['order_id']:
            return {'order_id':sale['order_id']}
        oid = 'WO-'+sales_id
        c.execute("INSERT INTO production_orders(order_id,product_code,target_quantity,status,created_at,due_date) VALUES(?,?,?,'PLANNED',?,?)",(oid,sale['product_code'],sale['quantity'],db.now(),sale['due_date']))
        c.execute("UPDATE customer_orders SET order_id=?,status='PLANNED' WHERE sales_id=?",(oid,sales_id))
        audit(c,'PLAN',sales_id,{'order_id':oid},actor)
        return {'order_id':oid}

def shift(p,actor):
    with db.transaction() as c:
        idle(c)
        if p['action']=='OPEN':
            c.execute('INSERT INTO shift_sessions VALUES(?,?,?,NULL,?)',(p['shift_id'],p['name'],db.now(),actor))
        else:
            row = required(c,'shift_sessions','shift_id',p['shift_id'])
            if row['ended_at']:
                raise db.Conflict('Ca đã đóng.')
            c.execute('UPDATE shift_sessions SET ended_at=? WHERE shift_id=?',(db.now(),p['shift_id']))
        audit(c,'SHIFT_'+p['action'],p['shift_id'],p,actor)
    return {'status':p['action']}

def setup(p,actor):
    with db.transaction() as c:
        idle(c)
        required(c,'products','product_code',p['product_code'])
        if not p['clean_verified'] or not p['line_clearance']:
            raise db.Conflict('Phải xác nhận vệ sinh đường ống và dọn sạch vật tư mặt hàng trước.')
        c.execute('INSERT INTO changeovers(product_code,reason,actor,created_at) VALUES(?,?,?,?)',(p['product_code'],p['reason'],actor,db.now()))
        audit(c,'CHANGEOVER',p['product_code'],p,actor)
    return {'status':'READY'}

def maintenance(p,actor):
    with db.transaction() as c:
        if p['action']=='OPEN':
            c.execute("INSERT INTO maintenance_jobs VALUES(?,?,?,'OPEN',NULL,?,?,NULL)",(p['job_id'],p['station'],p['reason'],actor,db.now()))
        else:
            job = required(c,'maintenance_jobs','job_id',p['job_id'])
            if job['status']!='OPEN':
                raise db.Conflict('Phiếu bảo trì đã đóng.')
            c.execute("UPDATE maintenance_jobs SET status='CLOSED',resolution=?,closed_at=? WHERE job_id=?",(p['reason'],db.now(),p['job_id']))
        audit(c,'MAINTENANCE_'+p['action'],p['job_id'],p,actor)
    return {'status':p['action']}

def reserve(c,execution,order,budget,actor):
    shift = c.execute('SELECT * FROM shift_sessions WHERE ended_at IS NULL').fetchone()
    setup = c.execute('SELECT * FROM changeovers ORDER BY id DESC LIMIT 1').fetchone()
    if not shift or not setup or setup['product_code']!=order['product_code']:
        raise db.Conflict('Cần mở ca sản xuất và xác nhận đổi mặt hàng đúng loại sản phẩm trước khi nạp chuyền.')
    if c.execute("SELECT 1 FROM maintenance_jobs WHERE status='OPEN'").fetchone():
        raise db.Conflict('Đang có phiếu bảo trì mở; hệ thống khóa nạp lệnh sản xuất mới.')
    for b in c.execute('SELECT * FROM bom_items WHERE product_code=?',(order['product_code'],)).fetchall():
        need = budget*b['per_unit']
        available = c.execute("SELECT l.*,l.quantity-COALESCE((SELECT SUM(a.reserved) FROM material_allocations a WHERE a.lot_id=l.lot_id),0) AS free FROM material_lots l WHERE item_code=? AND status='RELEASED' ORDER BY created_at,lot_id",(b['item_code'],)).fetchall()
        for lot in available:
            take = min(need,max(0,lot['free']))
            if take>1e-8:
                c.execute('INSERT INTO material_allocations VALUES(?,?,?,0)',(execution,lot['lot_id'],take))
                need -= take
        if need>1e-8:
            item_row = c.execute('SELECT item_name FROM inventory WHERE item_code=?',(b['item_code'],)).fetchone()
            item_label = item_row['item_name'] if item_row else b['item_code']
            raise db.Conflict('Thiếu lô vật tư đã duyệt Đạt cho '+item_label+'; vui lòng nhập kho hoặc duyệt chất lượng lô tồn.')
    c.execute('INSERT INTO factory_executions VALUES(?,?,?,?,NULL)',(execution,shift['shift_id'],setup['id'],'PET-5ST-V1'))
    audit(c,'LOT_RESERVATION',execution,{'routing':'PET-5ST-V1','shift_id':shift['shift_id']},actor)

def complete(c,execution,fg,good,used):
    if not c.execute('SELECT 1 FROM factory_executions WHERE execution_id=?',(execution,)).fetchone():
        return
    for item,quantity in used.items():
        remaining = quantity
        for a in c.execute('SELECT a.*,l.quantity FROM material_allocations a JOIN material_lots l USING(lot_id) WHERE execution_id=? AND item_code=? ORDER BY l.created_at,l.lot_id',(execution,item)).fetchall():
            amount = min(remaining,a['reserved'])
            if a['quantity']+1e-8<amount:
                raise db.Conflict('Lô thiếu tồn thực tế; chưa thể chốt sổ.')
            c.execute('UPDATE material_lots SET quantity=MAX(0,quantity-?) WHERE lot_id=?',(amount,a['lot_id']))
            c.execute('UPDATE material_allocations SET consumed=?,reserved=0 WHERE execution_id=? AND lot_id=?',(amount,execution,a['lot_id']))
            remaining -= amount
        if remaining>1e-8:
            raise db.Conflict('Thiếu phân bổ lô; không được chốt completion.')
    c.execute("INSERT INTO material_lots VALUES(?,?,?,'HOLD','PRODUCTION',?,?)",('FG-'+execution,fg,good,execution,db.now()))

def snapshot(c,p):
    if not c.execute('SELECT 1 FROM factory_executions WHERE execution_id=?',(p['execution_id'],)).fetchone():
        return
    if p.get('routing_version')!='PET-5ST-V1' or not isinstance(p.get('stations'),list):
        raise db.Conflict('Thiếu trạng thái routing G3.')
    started,wip = p.get('started_units'),p.get('wip_count')
    if type(started) is not int or type(wip) is not int or wip<0 or started != p['good_count']+p['scrap_count']+wip:
        raise db.Conflict('Mất cân bằng started = good + scrap + WIP.')
    buffers,stations = p.get('buffers'),p['stations']
    budget = c.execute('SELECT attempt_budget FROM executions WHERE execution_id=?',(p['execution_id'],)).fetchone()[0]
    if started>budget or not isinstance(buffers,list) or len(buffers)!=4 or any(type(v) is not int or not 0<=v<=8 for v in buffers):
        raise db.Conflict('WIP vượt capacity/ngân sách vật tư.')
    if len(stations)!=5 or [s.get('station') for s in stations]!=list(STATIONS) or any(type(s.get('busy')) is not bool for s in stations):
        raise db.Conflict('Trạng thái trạm không đúng routing.')
    if wip!=sum(buffers)+sum(int(s['busy']) for s in stations):
        raise db.Conflict('WIP tổng không khớp buffer và trạm.')
    if p['state']=='COMPLETED' and wip!=0:
        raise db.Conflict('Completion khi vẫn còn WIP.')
    c.execute('UPDATE factory_executions SET latest_snapshot=? WHERE execution_id=?',(json.dumps(p),p['execution_id']))

def ship(p,actor):
    with db.transaction() as c:
        old = c.execute('SELECT * FROM shipments WHERE shipment_id=?',(p['shipment_id'],)).fetchone()
        if old:
            if any(old[k]!=p[k] for k in ('sales_id','lot_id','quantity')):
                raise db.Conflict('Mã phiếu giao hàng đã được dùng với nội dung khác.')
            return dict(old)
        sale = required(c,'customer_orders','sales_id',p['sales_id'])
        lot = required(c,'material_lots','lot_id',p['lot_id'])
        output = required(c,'product_outputs','product_code',sale['product_code'])
        if lot['status']!='RELEASED' or lot['item_code']!=output['item_code'] or lot['origin']!='PRODUCTION':
            raise db.Conflict('Chỉ được xuất lô thành phẩm sản xuất tại xưởng, đúng mặt hàng và đã duyệt Đạt chất lượng.')
        if c.execute("SELECT 1 FROM material_allocations a JOIN material_lots l USING(lot_id) WHERE execution_id=? AND consumed>0 AND l.status!='RELEASED'",(lot['reference'],)).fetchone():
            raise db.Conflict('Lô nguyên liệu đầu vào đang bị tạm giữ hoặc thu hồi; hệ thống khóa giao hàng.')
        sent = c.execute('SELECT COALESCE(SUM(quantity),0) FROM shipments WHERE sales_id=?',(p['sales_id'],)).fetchone()[0]
        if sent+p['quantity']>sale['quantity'] or p['quantity']>lot['quantity']:
            raise db.Conflict('Vượt số lượng đơn hoặc tồn khả dụng của lô.')
        c.execute('INSERT INTO shipments VALUES(?,?,?,?,?,?)',(p['shipment_id'],p['sales_id'],p['lot_id'],p['quantity'],actor,db.now()))
        c.execute('UPDATE material_lots SET quantity=quantity-? WHERE lot_id=?',(p['quantity'],p['lot_id']))
        c.execute('UPDATE inventory SET quantity=quantity-? WHERE item_code=?',(p['quantity'],lot['item_code']))
        c.execute("INSERT INTO stock_movements(reference,item_code,kind,quantity,created_at) VALUES(?,?,'SHIPMENT',?,?)",('SHIP-'+p['shipment_id'],lot['item_code'],-p['quantity'],db.now()))
        status = 'SHIPPED' if sent+p['quantity']==sale['quantity'] else 'PART_SHIPPED'
        c.execute('UPDATE customer_orders SET status=? WHERE sales_id=?',(status,p['sales_id']))
        audit(c,'SHIPMENT',p['shipment_id'],p,actor)
    return {'status':status}

def trace(lot_id):
    with db.transaction() as c:
        lot = dict(required(c,'material_lots','lot_id',lot_id))
        executions = [r[0] for r in c.execute('SELECT execution_id FROM material_allocations WHERE lot_id=? AND consumed>0',(lot_id,))]
        if lot['origin']=='PRODUCTION':
            executions.append(lot['reference'])
        result = []
        for eid in sorted(set(executions)):
            result.append({'execution':dict(required(c,'executions','execution_id',eid)),
                'materials':[dict(r) for r in c.execute('SELECT a.*,l.item_code,l.status FROM material_allocations a JOIN material_lots l USING(lot_id) WHERE execution_id=? AND consumed>0',(eid,))],
                'finished_lots':[dict(r) for r in c.execute("SELECT * FROM material_lots WHERE origin='PRODUCTION' AND reference=?",(eid,))],
                'shipments':[dict(r) for r in c.execute('SELECT s.*,o.customer FROM shipments s JOIN customer_orders o USING(sales_id) JOIN material_lots l USING(lot_id) WHERE l.reference=?',(eid,))]})
        return {'lot':lot,'executions':result}
