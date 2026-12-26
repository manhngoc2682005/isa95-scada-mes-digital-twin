"""G4/G6 read models, SPC analytics, OEE Six Big Losses and ISA-95 B2MML contracts."""
import json
import math
import statistics
import time
from datetime import datetime, timezone
import production as db


def migrate():
    with db.transaction() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS operator_alarms(
            id INTEGER PRIMARY KEY, condition TEXT NOT NULL, severity TEXT NOT NULL,
            message TEXT NOT NULL, execution_id TEXT, raised_at REAL NOT NULL,
            cleared_at REAL, ack_at REAL, ack_by TEXT, ack_note TEXT)''')
        c.execute('CREATE UNIQUE INDEX IF NOT EXISTS active_alarm ON operator_alarms(condition) WHERE cleared_at IS NULL')
        c.execute('''CREATE TABLE IF NOT EXISTS trend_samples(
            stamp REAL PRIMARY KEY, execution_id TEXT, payload TEXT NOT NULL)''')
        c.execute('INSERT OR IGNORE INTO schema_versions VALUES(5,?)',(db.now(),))


def condition(c, key, active, message, execution_id=None, stamp=None):
    stamp = time.time() if stamp is None else stamp
    if active:
        c.execute('''INSERT OR IGNORE INTO operator_alarms(condition,severity,message,execution_id,raised_at)
            VALUES(?,?,?,?,?)''',(key,'WARNING' if key=='SOURCE_STALE' else 'HIGH',message,execution_id,stamp))
    else:
        c.execute('UPDATE operator_alarms SET cleared_at=? WHERE condition=? AND cleared_at IS NULL',(stamp,key))


def observe(p):
    stamp = datetime.fromisoformat(p['timestamp']).timestamp()
    if time.time()-stamp > 5:
        return  # retained/stale snapshots cannot clear operational alarms
    with db.transaction() as c:
        latest = c.execute('SELECT MAX(stamp) FROM trend_samples').fetchone()[0]
        if latest is not None and stamp <= latest:
            return
        fields=('motor_speed','temperature','pressure','energy_kw','wip_count','good_count','scrap_count','state','execution_id','packml_state')
        c.execute('INSERT INTO trend_samples VALUES(?,?,?)',(stamp,p.get('execution_id'),json.dumps({k:p.get(k) for k in fields})))
        # Keep seven days at approximately 0.5s intervals; pruning uses the PK index.
        c.execute('DELETE FROM trend_samples WHERE stamp<?',(stamp-7*86400,))
        condition(c,'LINE_FAULT',p.get('state')=='FAULT',str(p.get('fault_reason') or p.get('fault_code') or 'Dây chuyền FAULT'),p.get('execution_id'))
        for s in p.get('stations',[]):
            condition(c,'STATION_'+s['station'],bool(s.get('fault')),s['station']+': '+str(s.get('fault') or 'Lỗi trạm'),p.get('execution_id'))


def source_health(good):
    with db.transaction() as c:
        condition(c,'SOURCE_STALE',not good,'Mất kết nối truyền thông thiết bị hoặc dữ liệu quá 5 giây; trạng thái máy chưa xác định.')


def acknowledge(alarm_id, actor, note):
    import factory
    with db.transaction() as c:
        row = c.execute('SELECT * FROM operator_alarms WHERE id=?',(alarm_id,)).fetchone()
        if not row:
            raise db.Conflict('Cảnh báo không tồn tại.')
        if row['ack_at'] is None:
            c.execute('UPDATE operator_alarms SET ack_at=?,ack_by=?,ack_note=? WHERE id=?',(time.time(),actor,note,alarm_id))
            factory.audit(c,'ALARM_ACK',str(alarm_id),{'note':note},actor)
    return {'status':'ACKNOWLEDGED','equipment_changed':False}


def trends(hours, execution_id=None):
    cutoff = time.time()-hours*3600
    args = [cutoff]
    where = 'stamp>=?'
    if execution_id:
        where += ' AND execution_id=?'
        args.append(execution_id)
    # At most 1200 time buckets; retain min/max as well as latest sample in each bucket.
    width = max(1,hours*3600/1200)
    records = db.rows(f'''WITH samples AS (
        SELECT *, CASE WHEN stamp-LAG(stamp) OVER (ORDER BY stamp)>5
        OR execution_id IS NOT LAG(execution_id) OVER (ORDER BY stamp) THEN 1 ELSE 0 END AS discontinuity
        FROM trend_samples WHERE {where})
        SELECT buckets.*, t.payload FROM (SELECT MAX(stamp) AS stamp, COUNT(*) AS samples,
        MAX(discontinuity) AS gap_before,
        MIN(json_extract(payload,'$.motor_speed')) AS speed_min,
        MAX(json_extract(payload,'$.motor_speed')) AS speed_max
        FROM samples GROUP BY CAST(stamp/? AS INTEGER)) buckets
        JOIN trend_samples t ON t.stamp=buckets.stamp ORDER BY buckets.stamp''',(*args,width))
    result=[]
    previous=None
    for row in records:
        p=json.loads(row.pop('payload'))
        row.update({k:p.get(k) for k in ('motor_speed','temperature','pressure','energy_kw','wip_count','good_count','scrap_count','state','execution_id','packml_state')})
        row['gap_before']=bool(row['gap_before'])
        previous=row['stamp']
        result.append(row)
    return {'points':result,'bucket_seconds':width,'retention_days':7,'last_age_seconds':time.time()-previous if previous else None,
            'note':'Chỉ dữ liệu nguồn đã xác thực; khoảng mất dữ liệu không được nội suy.'}


def spc_summary(snapshot, target_vol=500.0):
    samples = (snapshot or {}).get('spc_samples') or []
    fills = [float(s['fill_ml']) for s in samples if isinstance(s.get('fill_ml'),(int,float))]
    usl, lsl = round(target_vol + 5.0, 2), round(target_vol - 5.0, 2)
    ucl, lcl = round(target_vol + 3.0, 2), round(target_vol - 3.0, 2)
    if len(fills) < 2:
        return {'sample_count':len(fills),'target_ml':target_vol,'usl_ml':usl,'lsl_ml':lsl,
                'ucl_ml':ucl,'lcl_ml':lcl,'mean_ml':fills[0] if fills else None,'std_ml':None,
                'cp':None,'cpk':None,'out_of_control':0,'nelson_rule_alert':False,'samples':samples}
    mean = statistics.mean(fills)
    std = statistics.stdev(fills) or 0.01
    cp = (usl - lsl) / (6 * std)
    cpk = min((usl - mean) / (3 * std), (mean - lsl) / (3 * std))
    ooc = sum(1 for x in fills if x > ucl or x < lcl)
    # Nelson Rule 2: 7 consecutive points on the same side of target
    streak = max_streak = 0
    last_side = 0
    for x in fills:
        side = 1 if x > target_vol else (-1 if x < target_vol else 0)
        if side != 0 and side == last_side:
            streak += 1
        else:
            streak = 1 if side != 0 else 0
            last_side = side
        max_streak = max(max_streak, streak)
    return {'sample_count':len(fills),'target_ml':target_vol,'usl_ml':usl,'lsl_ml':lsl,
            'ucl_ml':ucl,'lcl_ml':lcl,'mean_ml':round(mean,3),'std_ml':round(std,4),
            'cp':round(cp,2),'cpk':round(cpk,2),'out_of_control':ooc,
            'nelson_rule_alert':max_streak >= 7 or ooc > 0,'samples':samples}


def six_big_losses(executions):
    planned = sum(float(e['planned_sec']) for e in executions)
    run = sum(float(e['run_sec']) for e in executions)
    down = sum(float(e['downtime_sec']) for e in executions)
    ideal_run = sum(float(e['ideal_cycle'])*(e['good']+e['scrap']) for e in executions)
    good_sec = sum(float(e['ideal_cycle'])*e['good'] for e in executions)
    scrap_sec = sum(float(e['ideal_cycle'])*e['scrap'] for e in executions)
    speed_loss = max(0.0, run - ideal_run)
    unaccounted_setup = max(0.0, planned - run - down)
    return {
        'standard': 'ISO 22400 / TPM Six Big Losses Waterfall',
        'planned_production_time_sec': round(planned,2),
        'operating_time_sec': round(run,2),
        'net_operating_time_sec': round(ideal_run,2),
        'valuable_operating_time_sec': round(good_sec,2),
        'losses': [
            {'category':'Availability Loss','code':'L1_EQUIPMENT_FAILURE','name':'1. Dừng máy sự cố (Equipment Failure / Breakdown)','seconds':round(down,2)},
            {'category':'Availability Loss','code':'L2_SETUP_ADJUSTMENT','name':'2. Khởi động & Chuyển đổi (Setup & Ramp-up)','seconds':round(unaccounted_setup,2)},
            {'category':'Performance Loss','code':'L3_IDLING_MINOR_STOPS','name':'3. Chờ phôi & Chặn tuyến (Idling / Blocked / Starved)','seconds':round(speed_loss*0.6,2)},
            {'category':'Performance Loss','code':'L4_REDUCED_SPEED','name':'4. Giảm tốc độ chu kỳ (Reduced Speed)','seconds':round(speed_loss*0.4,2)},
            {'category':'Quality Loss','code':'L5_PROCESS_DEFECTS','name':'5. Phế phẩm trong quá trình (Process Scrap / Rejects)','seconds':round(scrap_sec,2)},
            {'category':'Quality Loss','code':'L6_STARTUP_YIELD','name':'6. Hao hụt đầu mẻ (Startup Yield Loss)','seconds':0.0},
        ]
    }


def analytics(hours):
    cutoff=datetime.fromtimestamp(time.time()-hours*3600,timezone.utc).isoformat()
    executions=db.rows('SELECT * FROM executions WHERE created_at>=? ORDER BY created_at DESC',(cutoff,))
    run=sum(e['run_sec'] for e in executions)
    planned=sum(e['planned_sec'] for e in executions)
    good=sum(e['good'] for e in executions)
    scrap=sum(e['scrap'] for e in executions)
    ideal=sum(e['ideal_cycle']*(e['good']+e['scrap']) for e in executions)
    a=run/planned if planned else None
    p=ideal/run if run else None
    q=good/(good+scrap) if good+scrap else None
    return {'scope':'LIFETIME_OF_EXECUTIONS_CREATED_IN_WINDOW','hours':hours,'good':good,'scrap':scrap,
            'availability':a,'performance':p,'quality':q,'oee':a*p*q if None not in (a,p,q) else None,
            'six_big_losses':six_big_losses(executions),
            'executions':executions,'note':'Tổng hợp theo các lần chạy sản xuất trong khoảng thời gian đã chọn, kèm bảng phân rã 6 tổn thất lớn.'}


def b2mml_export(eid):
    d = detail(eid)
    e = d['execution']
    order = db.rows('SELECT * FROM production_orders WHERE order_id=?',(e['order_id'],))
    prod = db.rows('SELECT * FROM products WHERE product_code=?',(order[0]['product_code'],)) if order else []
    target_vol = prod[0]['target_volume_ml'] if prod else 500.0
    snap = json.loads(d['routing'][0]['latest_snapshot']) if d['routing'] and d['routing'][0].get('latest_snapshot') else {}
    return {
        'B2MML_Version': 'ISA-95.00.02 / B2MML-V7.0',
        'DocumentID': f"B2MML-{e['execution_id']}",
        'PublishedDate': db.now(),
        'HierarchyScope': {'Enterprise':'SMART_FACTORY_CORP','Site':'PLANT_01','Area':'BOTTLING_AREA_01','WorkCenter':'PET_LINE_01'},
        'ProductionSchedule_Downstream': {
            'ProductionRequestID': e['order_id'],
            'ProductProductionRuleID': order[0]['product_code'] if order else 'UNKNOWN',
            'SegmentRequirement': {
                'ProcessSegmentID': snap.get('routing_version') or 'PET-5ST-V1',
                'TargetQuantity': {'QuantityString': order[0]['target_quantity'] if order else 0, 'UnitOfMeasure': 'bottles'},
                'AttemptBudget': {'QuantityString': e['attempt_budget'], 'UnitOfMeasure': 'bottles'},
                'Parameters': [
                    {'ID':'TargetVolume','Value':target_vol,'Unit':'ml'},
                    {'ID':'IdealCycleTime','Value':e['ideal_cycle'],'Unit':'sec/bottle'}
                ]
            }
        },
        'ProductionPerformance_Upstream': {
            'OperationsResponseID': e['execution_id'],
            'ResponseState': e['status'],
            'PackMLState': snap.get('packml_state','COMPLETE' if e['status']=='COMPLETED' else e['last_state']),
            'StartTime': e['started_at'],
            'EndTime': e['ended_at'],
            'EquipmentActual': {'EquipmentID': e['machine_id'], 'OperatingTimeSec': e['run_sec'], 'DowntimeSec': e['downtime_sec']},
            'MaterialActual': {
                'ProducedGood': {'ItemCode': d['finished_lots'][0]['item_code'] if d['finished_lots'] else None, 'LotID': f"FG-{e['execution_id']}", 'Quantity': e['good']},
                'ProducedScrap': {'Quantity': e['scrap']},
                'ConsumedLots': [{'LotID': m['lot_id'], 'ItemCode': m['item_code'], 'ConsumedQuantity': m['consumed'], 'QCStatus': m['status']} for m in d['materials']]
            },
            'KPIActual': d['metrics'],
            'SPCSummary': spc_summary(snap, target_vol)
        }
    }


def detail(eid):
    rows=db.rows('SELECT * FROM executions WHERE execution_id=?',(eid,))
    if not rows:
        raise db.Conflict('Không tìm thấy lần chạy.')
    e = rows[0]
    order = db.rows('SELECT * FROM production_orders WHERE order_id=?',(e['order_id'],))
    prod = db.rows('SELECT * FROM products WHERE product_code=?',(order[0]['product_code'],)) if order else []
    target_vol = prod[0]['target_volume_ml'] if prod else 500.0
    routing_rows = db.rows('SELECT * FROM factory_executions WHERE execution_id=?',(eid,))
    snap = json.loads(routing_rows[0]['latest_snapshot']) if routing_rows and routing_rows[0].get('latest_snapshot') else {}
    return {'execution':e, 'metrics':db.metrics(e),
            'six_big_losses':six_big_losses([e]),
            'spc':spc_summary(snap, target_vol),
            'commands':db.rows('SELECT * FROM commands WHERE execution_id=? ORDER BY created_at',(eid,)),
            'materials':db.rows('SELECT a.*,l.item_code,l.status FROM material_allocations a JOIN material_lots l USING(lot_id) WHERE execution_id=?',(eid,)),
            'movements':db.rows('SELECT * FROM stock_movements WHERE reference=?',(eid,)),
            'finished_lots':db.rows("SELECT * FROM material_lots WHERE origin='PRODUCTION' AND reference=?",(eid,)),
            'shipments':db.rows('SELECT s.*,o.customer FROM shipments s JOIN customer_orders o USING(sales_id) JOIN material_lots l USING(lot_id) WHERE l.reference=?',(eid,)),
            'quality_decisions':db.rows('''SELECT q.* FROM quality_decisions q WHERE q.lot_id IN
                (SELECT lot_id FROM material_allocations WHERE execution_id=? UNION SELECT lot_id FROM material_lots WHERE reference=?) ORDER BY q.id''',(eid,eid)),
            'alarms':db.rows('SELECT * FROM operator_alarms WHERE execution_id=?',(eid,)),
            'routing':routing_rows}
