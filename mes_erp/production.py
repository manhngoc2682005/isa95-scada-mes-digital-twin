"""Transactional production foundation. One simulated line; execution-scoped OEE.

G1 accounting policy: all BOM components are consumed per attempted unit,
including rejects. Scrap allowance reserves a finite attempt budget. This is
backflush accounting, not per-station WIP accounting (planned for G3).
"""
import json
import hashlib
import math
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from database import get_db


def now():
    return datetime.now(timezone.utc).isoformat()


class Conflict(ValueError):
    pass


@contextmanager
def transaction():
    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(sql, args=()):
    conn = get_db()
    try:
        return [dict(r) for r in conn.execute(sql, args)]
    finally:
        conn.close()


def migrate():
    with transaction() as c:
        c.execute("CREATE TABLE IF NOT EXISTS schema_versions(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
        if c.execute("SELECT 1 FROM schema_versions WHERE version=2").fetchone():
            return
        for sql in [
            "ALTER TABLE downtime_logs ADD COLUMN execution_id TEXT",
            "ALTER TABLE downtime_logs ADD COLUMN counter_start REAL DEFAULT 0",
            "CREATE TABLE bom_items(product_code TEXT REFERENCES products(product_code), item_code TEXT REFERENCES inventory(item_code), per_unit REAL CHECK(per_unit>0), PRIMARY KEY(product_code,item_code))",
            "CREATE TABLE product_outputs(product_code TEXT PRIMARY KEY REFERENCES products(product_code), item_code TEXT NOT NULL REFERENCES inventory(item_code))",
            """CREATE TABLE executions(execution_id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES production_orders(order_id),
                machine_id TEXT NOT NULL, status TEXT NOT NULL, attempt_budget INTEGER NOT NULL CHECK(attempt_budget>0),
                ideal_cycle REAL NOT NULL, created_at TEXT NOT NULL, started_at TEXT, ended_at TEXT,
                good INTEGER NOT NULL DEFAULT 0, scrap INTEGER NOT NULL DEFAULT 0,
                run_sec REAL NOT NULL DEFAULT 0, planned_sec REAL NOT NULL DEFAULT 0, downtime_sec REAL NOT NULL DEFAULT 0,
                last_sequence INTEGER NOT NULL DEFAULT -1, last_state TEXT NOT NULL DEFAULT 'IDLE', error TEXT)""",
            "CREATE UNIQUE INDEX execution_machine_lock ON executions(machine_id) WHERE status NOT IN ('COMPLETED','REJECTED')",
            "CREATE TABLE reservations(execution_id TEXT REFERENCES executions(execution_id), item_code TEXT REFERENCES inventory(item_code), quantity REAL NOT NULL CHECK(quantity>=0), per_unit REAL NOT NULL, PRIMARY KEY(execution_id,item_code))",
            """CREATE TABLE stock_movements(id INTEGER PRIMARY KEY, reference TEXT NOT NULL, item_code TEXT NOT NULL REFERENCES inventory(item_code),
                kind TEXT NOT NULL, quantity REAL NOT NULL, created_at TEXT NOT NULL, UNIQUE(reference,item_code,kind))""",
            "CREATE TABLE commands(command_id TEXT PRIMARY KEY, execution_id TEXT, command TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, reason TEXT)",
            "CREATE TABLE audit_log(id INTEGER PRIMARY KEY, action TEXT NOT NULL, reference TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL)",
        ]:
            c.execute(sql)
        additions = [
            ('RM_TEA_BULK', 'Dịch trà đã pha', 'RAW_MATERIAL', 'liters'),
            ('RM_ENERGY_BULK', 'Dịch nước tăng lực', 'RAW_MATERIAL', 'liters'),
            ('RM_PET_BOTTLE_450', 'Vỏ chai PET 450ml', 'PACKAGING', 'pieces'),
            ('RM_CAN_330', 'Lon 330ml', 'PACKAGING', 'pieces'),
            ('RM_CAN_LID', 'Nắp lon', 'PACKAGING', 'pieces'),
            ('RM_LABEL_TEA', 'Nhãn trà', 'PACKAGING', 'labels'),
            ('RM_LABEL_ENERGY', 'Nhãn nước tăng lực', 'PACKAGING', 'labels'),
            ('FG_TEA_450', 'Trà xanh 450ml', 'FINISHED_GOOD', 'bottles'),
        ]
        for code, name, kind, unit in additions:
            c.execute("INSERT OR IGNORE INTO inventory VALUES(?,?,?,0,?)", (code, name, kind, unit))
        mappings = [
            ('PROD_WATER_500','RM_WATER_BULK','RM_PET_BOTTLE_500','RM_CAP_28MM','RM_LABEL_WATER','FG_WATER_500'),
            ('PROD_TEA_450','RM_TEA_BULK','RM_PET_BOTTLE_450','RM_CAP_28MM','RM_LABEL_TEA','FG_TEA_450'),
            ('PROD_ENERGY_330','RM_ENERGY_BULK','RM_CAN_330','RM_CAN_LID','RM_LABEL_ENERGY','FG_ENERGY_330'),
        ]
        for sku, liquid, bottle, cap, label, fg in mappings:
            p = c.execute("SELECT * FROM products WHERE product_code=?", (sku,)).fetchone()
            if p is None:
                continue
            c.execute("INSERT INTO product_outputs VALUES(?,?)", (sku,fg))
            for item, amount in [(liquid,p['raw_liquid_ml_per_unit']/1000), (bottle,1), (cap,p['cap_units_per_unit']), (label,p['label_units_per_unit'])]:
                c.execute("INSERT INTO bom_items VALUES(?,?,?)", (sku,item,amount))
        # Preserve legacy balances as an explicitly unverified baseline, never invent a correction.
        c.execute("INSERT INTO stock_movements(reference,item_code,kind,quantity,created_at) SELECT 'MIGRATION_V2',item_code,'OPENING_UNVERIFIED',quantity,? FROM inventory", (now(),))
        c.execute("INSERT INTO audit_log(action,reference,detail,created_at) SELECT 'LEGACY_RECONCILIATION',order_id,status,? FROM production_orders WHERE status IN ('IN_PROGRESS','PAUSED')", (now(),))
        c.execute("UPDATE production_orders SET status='RECONCILIATION_REQUIRED' WHERE status IN ('IN_PROGRESS','PAUSED')")
        c.execute("INSERT INTO schema_versions VALUES(2,?)", (now(),))


def metrics(e):
    run, planned, total = e['run_sec'], e['planned_sec'], e['good']+e['scrap']
    a = run/planned if planned > 0 else None
    p = e['ideal_cycle']*total/run if run > 0 else None
    q = e['good']/total if total else None
    return {'availability': a, 'performance': p, 'quality': q,
            'oee': a*p*q if all(v is not None for v in (a,p,q)) else None,
            'scope': 'EXECUTION', 'execution_id': e['execution_id'],
            'planned_time_sec': planned, 'operating_time_sec': run,
            'downtime_sec': e['downtime_sec'], 'timestamp': now(),
            'warning': 'PERFORMANCE_ABOVE_DESIGN' if p is not None and p > 1.01 else None}


def reserve_dispatch(order_id, expected_epoch=None, actor='system', factory_workflow=False):
    with transaction() as c:
        order = c.execute("SELECT * FROM production_orders WHERE order_id=?", (order_id,)).fetchone()
        if not order or order['status'] != 'PLANNED':
            raise Conflict('Lệnh không tồn tại hoặc không ở trạng thái PLANNED.')
        if c.execute("SELECT 1 FROM executions WHERE status NOT IN ('COMPLETED','REJECTED')").fetchone():
            raise Conflict('Dây chuyền đang có lệnh thực thi/chờ xác nhận. Không thể nạp chồng lệnh.')
        if order['product_code'] == 'PROD_ENERGY_330':
            raise Conflict('Chuyền PET chưa hỗ trợ công đoạn ghép mí lon. Hãy chọn nước hoặc trà PET.')
        product = c.execute("SELECT * FROM products WHERE product_code=?", (order['product_code'],)).fetchone()
        bom = c.execute("SELECT b.*,i.quantity FROM bom_items b JOIN inventory i USING(item_code) WHERE product_code=?", (order['product_code'],)).fetchall()
        if not product or not bom:
            raise Conflict('Thiếu sản phẩm hoặc BOM.')
        budget = math.ceil(order['target_quantity']*1.10)
        for b in bom:
            reserved = c.execute("SELECT COALESCE(SUM(quantity),0) FROM reservations WHERE item_code=?", (b['item_code'],)).fetchone()[0]
            if b['quantity']-reserved+1e-8 < budget*b['per_unit']:
                raise Conflict(f"Thiếu {b['item_code']}: khả dụng {b['quantity']-reserved:g}, cần {budget*b['per_unit']:g} (gồm dự phòng phế phẩm 10%).")
        execution, command = str(uuid.uuid4()), str(uuid.uuid4())
        stamp = now()
        c.execute("INSERT INTO executions(execution_id,order_id,machine_id,status,attempt_budget,ideal_cycle,created_at) VALUES(?,?,'line1','DISPATCHING',?,?,?)", (execution,order_id,budget,60/product['ideal_speed_bpm'],stamp))
        for b in bom:
            c.execute("INSERT INTO reservations VALUES(?,?,?,?)", (execution,b['item_code'],budget*b['per_unit'],b['per_unit']))
        c.execute("UPDATE production_orders SET status='DISPATCHING' WHERE order_id=?", (order_id,))
        c.execute("INSERT INTO commands VALUES(?,?,'DISPATCH','PENDING',?,NULL)", (command,execution,stamp))
        if factory_workflow:
            import factory
            factory.reserve(c,execution,order,budget,actor)
        c.execute("INSERT INTO audit_log(action,reference,detail,created_at) VALUES('DISPATCH_RESERVED',?,?,?)", (order_id,execution,stamp))
        payload = {'command':'DISPATCH','command_id':command,'execution_id':execution,'order_id':order_id,
                'product_code':order['product_code'],'target_quantity':order['target_quantity'],
                'attempt_budget':budget,'speed_rpm':product['ideal_speed_bpm'],'target_volume':product['target_volume_ml']}
        if factory_workflow:
            payload['routing_version'] = 'PET-5ST-V1'
        if expected_epoch is not None:
            import integration
            payload['expected_epoch'] = expected_epoch
            payload = integration.enqueue(c,payload,actor)
        return payload


def acknowledge(payload):
    with transaction() as c:
        cmd = c.execute("SELECT * FROM commands WHERE command_id=?", (payload.get('command_id'),)).fetchone()
        if not cmd or cmd['status'] != 'PENDING' or payload.get('execution_id') != cmd['execution_id']:
            return
        status = payload.get('status')
        if status not in ('ACKNOWLEDGED','REJECTED'):
            return
        c.execute("UPDATE commands SET status=?,reason=? WHERE command_id=?", (status,str(payload.get('reason',''))[:500],cmd['command_id']))
        if cmd['command'] == 'DISPATCH':
            e = c.execute("SELECT * FROM executions WHERE execution_id=?", (cmd['execution_id'],)).fetchone()
            if e['status'] != 'DISPATCHING':
                return
            if status == 'REJECTED':
                c.execute('DELETE FROM material_allocations WHERE execution_id=?',(e['execution_id'],))
                c.execute("DELETE FROM reservations WHERE execution_id=?", (e['execution_id'],))
                c.execute("UPDATE executions SET status='REJECTED',error=? WHERE execution_id=?", (payload.get('reason',''),e['execution_id']))
                c.execute("UPDATE production_orders SET status='PLANNED' WHERE order_id=?", (e['order_id'],))
            else:
                c.execute("UPDATE executions SET status='IN_PROGRESS',started_at=? WHERE execution_id=?", (now(),e['execution_id']))
                c.execute("UPDATE production_orders SET status='IN_PROGRESS',started_at=? WHERE order_id=?", (now(),e['order_id']))


def ingest(payload):
    """Monotonic cumulative snapshots, scoped by execution; duplicates are no-ops."""
    with transaction() as c:
        e = c.execute("SELECT * FROM executions WHERE execution_id=?", (payload.get('execution_id'),)).fetchone()
        if not e or e['status'] in ('COMPLETED','REJECTED') or payload.get('order_id') != e['order_id']:
            return
        sequence = payload.get('sequence')
        if type(sequence) is not int or sequence <= e['last_sequence']:
            return
        good, scrap = payload.get('good_count'), payload.get('scrap_count')
        if type(good) is not int or type(scrap) is not int or good < e['good'] or scrap < e['scrap'] or good+scrap > e['attempt_budget']:
            raise Conflict('Counter không hợp lệ; yêu cầu đối soát execution.')
        run, planned, down = (float(payload[k]) for k in ('run_sec','planned_sec','downtime_sec'))
        if not all(math.isfinite(v) for v in (run,planned,down)) or run < e['run_sec'] or planned < e['planned_sec'] or down < e['downtime_sec'] or run+down > planned+0.01:
            raise Conflict('Khoảng thời gian execution không hợp lệ.')
        stamp, state = now(), payload.get('state','UNKNOWN')
        started = payload.get('started_at') or e['started_at'] or stamp
        ended = payload.get('completed_at') or stamp
        for value in (started,ended):
            if datetime.fromisoformat(value).tzinfo is None:
                raise Conflict('Execution timestamps require a timezone.')
        if datetime.fromisoformat(ended) < datetime.fromisoformat(started):
            raise Conflict('Completion predates execution start.')
        # The accepted inbox entry commits together with counters and stock movements.
        digest = hashlib.sha256(json.dumps(payload,sort_keys=True,allow_nan=False).encode()).hexdigest()
        inserted = c.execute('INSERT OR IGNORE INTO inbox_snapshots VALUES(?,?,?,?,?)',
            (payload.get('journal_epoch','LEGACY'),e['execution_id'],sequence,digest,stamp))
        if inserted.rowcount == 0:
            return
        # A valid reported execution also reconciles a lost DISPATCH ACK.
        import factory
        factory.snapshot(c,payload)
        c.execute("UPDATE commands SET status='ACKNOWLEDGED',reason='Confirmed by execution snapshot' WHERE execution_id=? AND command='DISPATCH' AND status='PENDING'", (e['execution_id'],))
        c.execute("UPDATE executions SET status='IN_PROGRESS',started_at=?,good=?,scrap=?,run_sec=?,planned_sec=?,downtime_sec=?,last_sequence=?,last_state=? WHERE execution_id=?", (started,good,scrap,run,planned,down,sequence,state,e['execution_id']))
        c.execute("UPDATE production_orders SET status='IN_PROGRESS',started_at=?,produced_quantity=?,scrap_quantity=? WHERE order_id=?", (started,good,scrap,e['order_id']))
        if state in ('FAULT','SUSPENDED','STOPPED') and e['last_state'] not in ('FAULT','SUSPENDED','STOPPED'):
            c.execute("INSERT INTO downtime_logs(order_id,fault_code,fault_reason,start_time,execution_id,counter_start) VALUES(?,?,?,?,?,?)", (e['order_id'],payload.get('fault_code',0),payload.get('fault_reason') or state,stamp,e['execution_id'],e['downtime_sec']))
        c.execute("UPDATE downtime_logs SET duration_sec=MAX(0,?-counter_start) WHERE execution_id=? AND end_time IS NULL", (down,e['execution_id']))
        if state not in ('FAULT','SUSPENDED','STOPPED'):
            c.execute("UPDATE downtime_logs SET end_time=? WHERE execution_id=? AND end_time IS NULL", (stamp,e['execution_id']))
        if state != 'COMPLETED':
            return
        order = c.execute("SELECT * FROM production_orders WHERE order_id=?", (e['order_id'],)).fetchone()
        if good != order['target_quantity']:
            raise Conflict('COMPLETED phải khớp mục tiêu sản lượng tốt.')
        materials = c.execute("SELECT r.*,i.quantity AS on_hand FROM reservations r JOIN inventory i USING(item_code) WHERE execution_id=?", (e['execution_id'],)).fetchall()
        if not materials:
            raise Conflict('Thiếu dự trữ vật tư execution.')
        used = {}
        for m in materials:
            amount = (good+scrap)*m['per_unit']
            if m['on_hand']+1e-8 < amount:
                raise Conflict('Tồn kho không đủ để ghi nhận completion; cần đối soát.')
            used[m['item_code']] = amount
            c.execute("UPDATE inventory SET quantity=quantity-? WHERE item_code=?", (amount,m['item_code']))
            c.execute("INSERT INTO stock_movements(reference,item_code,kind,quantity,created_at) VALUES(?,?,'CONSUMPTION',?,?)", (e['execution_id'],m['item_code'],-amount,stamp))
        fg = c.execute("SELECT item_code FROM product_outputs WHERE product_code=?", (order['product_code'],)).fetchone()[0]
        c.execute("UPDATE inventory SET quantity=quantity+? WHERE item_code=?", (good,fg))
        factory.complete(c,e['execution_id'],fg,good,used)
        c.execute("INSERT INTO stock_movements(reference,item_code,kind,quantity,created_at) VALUES(?,?,'PRODUCTION_RECEIPT',?,?)", (e['execution_id'],fg,good,stamp))
        updated = dict(c.execute("SELECT * FROM executions WHERE execution_id=?", (e['execution_id'],)).fetchone())
        c.execute("INSERT INTO lot_genealogy VALUES(?,?,?,?,?,?,?,?,?)", ('LOT-'+e['execution_id'],e['order_id'],order['product_code'],good,scrap,json.dumps(used),updated['started_at'],ended,metrics(updated)['oee'] or 0))
        c.execute("DELETE FROM reservations WHERE execution_id=?", (e['execution_id'],))
        c.execute("UPDATE executions SET status='COMPLETED',ended_at=? WHERE execution_id=?", (ended,e['execution_id']))
        c.execute("UPDATE production_orders SET status='COMPLETED',completed_at=? WHERE order_id=?", (ended,e['order_id']))
        c.execute("INSERT INTO audit_log(action,reference,detail,created_at) VALUES('COMPLETED',?,?,?)", (e['order_id'],e['execution_id'],stamp))
