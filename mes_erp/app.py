"""G1 MES/ERP: transactional execution, source health and machine acknowledgements."""
import json
import logging
import os
import threading
import time
import uuid
import sys
sys.path.insert(0,os.path.dirname(os.path.dirname(__file__)))
from common import wire
import integration
import security
from factory_api import router as factory_router
from observability_api import router as ops_router
import observability
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import paho.mqtt.client as mqtt
from models import ProductionOrder, ControlCommand, WhatIfRequest, WhatIfResponse
from database import init_database
import production as domain

log = logging.getLogger('mes')
app = FastAPI(title='Smart Factory MES/ERP', version='1.4.0')
security.install(app)
app.include_router(factory_router)
app.include_router(ops_router)
static_dir = os.path.join(os.path.dirname(__file__), 'static')
app.mount('/static', StaticFiles(directory=static_dir), name='static')
TOPIC = os.getenv('UNS_TOPIC','enterprise/plant1/area1/line1/machine1')
lock = threading.RLock()
stop = threading.Event()
current_state = {'state':'UNKNOWN','order_id':None,'product_code':None,'execution_id':None,
                 'good_count':0,'scrap_count':0,'target_quantity':0,'motor_speed':0}
health = {'mqtt_connected':False,'last_status':None,'historian':'UNKNOWN','last_error':None}
mqtt_client = mqtt.Client(client_id=os.getenv('MQTT_CLIENT_ID','MES_ERP_Core_Engine'))


def data_age():
    stamp = health['last_status']
    return max(0,time.time()-stamp) if stamp else None


def on_connect(client, userdata, flags, rc):
    health['mqtt_connected'] = rc == 0
    if rc == 0:
        client.subscribe(TOPIC+'/#', qos=1)


def on_disconnect(client, userdata, rc):
    health['mqtt_connected'] = False


def on_message(client, userdata, msg):
    try:
        p = json.loads(msg.payload.decode('utf-8'))
        if msg.topic not in (TOPIC+'/ack',TOPIC+'/status',TOPIC+'/reconciliation'):
            return
        if not wire.verify(p,msg.topic):
            raise ValueError('Invalid MQTT signature')
        if msg.topic.endswith('/ack'):
            integration.accept_ack(p)
        elif msg.topic.endswith('/reconciliation'):
            integration.reconcile(p)
        elif msg.topic.endswith('/status'):
            stamp = datetime.fromisoformat(p['timestamp']).timestamp()
            if stamp > time.time()+5:
                raise ValueError('Source clock is in the future')
            if p.get('execution_id'):
                envelopes = domain.rows("SELECT o.payload FROM outbox o JOIN commands c USING(command_id) WHERE c.execution_id=? AND c.command='DISPATCH'",(p['execution_id'],))
                if envelopes and json.loads(envelopes[0]['payload'])['expected_epoch'] != p.get('journal_epoch'):
                    raise ValueError('Execution journal changed; reconciliation required')
                domain.ingest(p)
            with lock:
                if health['last_status'] is None or stamp >= health['last_status']:
                    current_state.update(p)
                    health['last_status'] = stamp
                    observability.observe(p)
        elif msg.topic.endswith('/telemetry'):
            with lock:
                for key in ('temperature','pressure','tank_level','motor_speed','vibration','energy_kw'):
                    if key in p:
                        current_state[key] = p[key]
    except Exception as exc:
        health['last_error'] = str(exc)
        log.exception('Rejected incoming message on %s', msg.topic)


mqtt_client.on_connect = on_connect
mqtt_client.on_disconnect = on_disconnect
mqtt_client.on_message = on_message


def require_connection():
    age = data_age()
    if not mqtt_client.is_connected() or age is None or age > 5:
        raise HTTPException(503,'Thiết bị chưa kết nối hoặc dữ liệu quá 5 giây. Không gửi lệnh.')


def publish_command(payload):
    return mqtt_client.publish(TOPIC+'/control',json.dumps(wire.sign(payload,TOPIC+'/control')),qos=1,retain=False).rc


def outbox_worker():
    last_health_check = 0
    while not stop.is_set():
        try:
            integration.recover_reconciliation()
            integration.tick(publish_command,mqtt_client.is_connected())
            if time.monotonic()-last_health_check >= 1:
                observability.source_health(get_health()['data_quality']=='GOOD')
                last_health_check = time.monotonic()
        except Exception as exc:
            health['last_error'] = 'Outbox: '+str(exc)
            log.exception('Outbox worker failed')
        stop.wait(0.25)


def background_worker():
    client = None
    try:
        from influxdb_client import InfluxDBClient, Point
        from influxdb_client.client.write_api import SYNCHRONOUS
        client = InfluxDBClient(url=os.getenv('INFLUX_URL','http://localhost:8086'),
            token=os.getenv('INFLUX_TOKEN','my-super-secret-admin-token-1234567890'),
            org=os.getenv('INFLUX_ORG','industrial_org'), timeout=2000)
        writer = client.write_api(write_options=SYNCHRONOUS)
        while not stop.is_set():
            try:
                oee = get_live_oee()
                mqtt_client.publish(TOPIC+'/oee',json.dumps(oee),qos=0)
                if oee['oee'] is not None and oee['data_quality'] == 'GOOD':
                    point = Point('oee').tag('line','line1').tag('machine','machine1').tag('execution_id',oee['execution_id'])
                    for field in ('availability','performance','quality','oee'):
                        point = point.field(field,float(oee[field]))
                    writer.write(bucket=os.getenv('INFLUX_BUCKET','industrial_iot'),org=os.getenv('INFLUX_ORG','industrial_org'),record=point)
                    health['historian'] = 'OK'
                else:
                    health['historian'] = 'REACHABLE' if client.ping() else 'UNAVAILABLE'
            except Exception as exc:
                health['historian'] = 'UNAVAILABLE'
                log.warning('Historian/OEE worker: %s',exc)
            stop.wait(2)
    except ImportError:
        health['historian'] = 'NOT_INSTALLED'
    finally:
        if client:
            client.close()


@app.on_event('startup')
def startup():
    init_database()
    integration.migrate()
    security.migrate()
    if os.getenv('MES_OFFLINE_TEST') == '1':
        return
    stop.clear()
    wire.secret()  # Fail closed if signing material is missing.
    mqtt_client.connect_async(os.getenv('MQTT_BROKER','localhost'),int(os.getenv('MQTT_PORT','1883')),60)
    mqtt_client.loop_start()
    threading.Thread(target=outbox_worker,daemon=True).start()
    if os.getenv('DISABLE_HISTORIAN') != '1':
        threading.Thread(target=background_worker,daemon=True).start()


@app.on_event('shutdown')
def shutdown():
    stop.set()
    mqtt_client.disconnect()
    mqtt_client.loop_stop()


@app.get('/')
def dashboard():
    return FileResponse(os.path.join(static_dir,'index.html'))


@app.get('/api/health')
def get_health():
    age = data_age()
    return {**health,'data_age_seconds':age,'data_quality':'GOOD' if health['mqtt_connected'] and age is not None and age <=5 else 'STALE',
            'version':'1.4.0','accounting_policy':'LOT_BACKFLUSH_PER_ATTEMPT','oee_scope':'EXECUTION'}


@app.get('/api/status')
def get_live_status():
    with lock:
        return {**current_state,**get_health()}


@app.get('/api/oee')
def get_live_oee():
    result = domain.rows('SELECT * FROM executions ORDER BY created_at DESC LIMIT 1')
    if not result:
        return {'availability':None,'performance':None,'quality':None,'oee':None,'scope':'EXECUTION',
                'operating_time_sec':0,'downtime_sec':0,'data_quality':'NO_EXECUTION'}
    e = result[0]
    return {**domain.metrics(e),'data_quality': 'FINAL' if e['status']=='COMPLETED' else get_health()['data_quality']}


@app.get('/api/orders')
def orders():
    return domain.rows('SELECT * FROM production_orders ORDER BY created_at DESC')


@app.post('/api/orders',status_code=201)
def create_order(order: ProductionOrder):
    if order.due_date.tzinfo is None or order.created_at.tzinfo is None:
        raise HTTPException(422,'Ngày giờ phải có múi giờ; trình duyệt gửi ISO 8601 UTC.')
    try:
        with domain.transaction() as c:
            if not c.execute('SELECT 1 FROM products WHERE product_code=?',(order.product_code,)).fetchone():
                raise domain.Conflict('Mã sản phẩm không tồn tại.')
            c.execute("INSERT INTO production_orders(order_id,product_code,target_quantity,status,created_at,due_date) VALUES(?,?,?,'PLANNED',?,?)",
                (order.order_id,order.product_code,order.target_quantity,domain.now(),order.due_date.astimezone(timezone.utc).isoformat()))
    except Exception as exc:
        raise HTTPException(409,str(exc)) from exc
    return {'status':'CREATED','order_id':order.order_id}


@app.post('/api/orders/{order_id}/dispatch',status_code=202)
def dispatch_order(order_id: str):
    require_connection()
    if current_state.get('state') not in ('IDLE','STOPPED','COMPLETED') or current_state.get('emergency_stop'):
        raise HTTPException(409,'Máy chưa sẵn sàng hoặc đang khóa dừng khẩn cấp.')
    if any(s.get('fault') for s in current_state.get('stations',[])):
        raise HTTPException(409,'Còn lỗi trạm chưa xử lý; không nạp execution mới.')
    try:
        if not current_state.get('journal_epoch'):
            raise domain.Conflict('Chưa có nhật ký thiết bị G2 hợp lệ.')
        payload = domain.reserve_dispatch(order_id,current_state['journal_epoch'],security.actor.get(),factory_workflow=True)
    except domain.Conflict as exc:
        raise HTTPException(409,str(exc)) from exc
    return integration.pending_response(payload)


@app.post('/api/control',status_code=202)
def send_control_command(cmd: ControlCommand):
    require_connection()
    if cmd.command in ('START','RESUME','CLEAR_STATION_FAULT'):
        jobs = domain.rows("SELECT station FROM maintenance_jobs WHERE status='OPEN'")
        if jobs and (cmd.command!='CLEAR_STATION_FAULT' or any(j['station']==cmd.station for j in jobs)):
            raise HTTPException(409,'Cần đóng phiếu bảo trì liên quan trước khởi động/phục hồi trạm.')
    payload = cmd.model_dump(exclude_none=True)
    payload.update(command_id=str(uuid.uuid4()),execution_id=current_state.get('execution_id'))
    if not current_state.get('journal_epoch'):
        raise HTTPException(409,'Chưa có nhật ký thiết bị G2 hợp lệ.')
    payload['expected_epoch'] = current_state['journal_epoch']
    with domain.transaction() as c:
        c.execute('INSERT INTO commands VALUES(?,?,?,?,?,NULL)',(payload['command_id'],payload['execution_id'],cmd.command,'PENDING',domain.now()))
        payload = integration.enqueue(c,payload,security.actor.get())
    return integration.pending_response(payload)


@app.get('/api/commands')
def commands():
    result = domain.rows('SELECT c.*,o.state AS delivery_state,o.attempts,o.last_error,o.actor FROM commands c LEFT JOIN outbox o USING(command_id) ORDER BY c.created_at DESC LIMIT 30')
    for r in result:
        r['needs_reconciliation'] = r['status']=='PENDING' and time.time()-datetime.fromisoformat(r['created_at']).timestamp()>15
    return result


@app.post('/api/admin/commands/{command_id}/reconcile',status_code=202)
def reconcile_command(command_id: str):
    require_connection()
    try:
        payload = integration.request_reconciliation(command_id,current_state,security.actor.get())
    except domain.Conflict as exc:
        raise HTTPException(409,str(exc)) from exc
    result = mqtt_client.publish(TOPIC+'/query',json.dumps(wire.sign(payload,TOPIC+'/query')),qos=1,retain=False)
    if result.rc != 0:
        raise HTTPException(503,'Chưa gửi được yêu cầu đối soát; có thể thử lại.')
    return {'status':'RECONCILING','request_id':payload['request_id']}


@app.get('/api/admin/integration-events')
def integration_events():
    return domain.rows('SELECT * FROM integration_events ORDER BY id DESC LIMIT 100')


@app.get('/api/executions')
def executions():
    return domain.rows('SELECT * FROM executions ORDER BY created_at DESC LIMIT 100')


@app.get('/api/inventory')
def inventory():
    return domain.rows("""SELECT i.*,COALESCE((SELECT SUM(r.quantity) FROM reservations r WHERE r.item_code=i.item_code),0) AS reserved_quantity,
        COALESCE((SELECT SUM(l.quantity-COALESCE((SELECT SUM(a.reserved) FROM material_allocations a WHERE a.lot_id=l.lot_id),0)) FROM material_lots l WHERE l.item_code=i.item_code AND l.status='RELEASED'),0) AS available_quantity,
        COALESCE((SELECT SUM(l.quantity) FROM material_lots l WHERE l.item_code=i.item_code AND l.status!='RELEASED'),0) AS held_quantity
        FROM inventory i ORDER BY i.item_code""")


@app.get('/api/stock-movements')
def stock_movements():
    return domain.rows('SELECT * FROM stock_movements ORDER BY id DESC LIMIT 100')


@app.get('/api/downtime')
def downtime():
    return domain.rows('SELECT * FROM downtime_logs ORDER BY id DESC LIMIT 30')


@app.get('/api/genealogy')
def genealogy():
    return domain.rows("SELECT l.*,CASE WHEN e.execution_id IS NOT NULL THEN 'EXECUTION' ELSE 'LEGACY_UNVERIFIED' END AS data_origin FROM lot_genealogy l LEFT JOIN executions e ON l.lot_id='LOT-'||e.execution_id ORDER BY l.end_time DESC")


@app.post('/api/digitaltwin/whatif',response_model=WhatIfResponse)
def whatif(req: WhatIfRequest):
    if req.current_produced > req.target_quantity:
        raise HTTPException(422,'Sản lượng hiện tại vượt mục tiêu.')
    remaining = req.target_quantity-req.current_produced
    baseline = remaining/req.planned_speed_bpm
    available = baseline-req.simulated_downtime_minutes
    speed = remaining/available if available>0 else (0 if remaining==0 else None)
    feasible = speed is not None and speed <= req.max_speed_bpm
    return WhatIfResponse(standard_duration_minutes=round(baseline,2),
        delayed_duration_minutes=round(baseline+req.simulated_downtime_minutes,2),
        estimated_delay_minutes=req.simulated_downtime_minutes,
        required_speed_to_recover_bpm=round(speed,2) if speed is not None else None,feasible=feasible,
        recommendation=('Có thể bù trong giới hạn tốc độ đã khai báo.' if feasible else 'Không thể bù trong giới hạn máy. Cần điều chỉnh kế hoạch.')+' Đây là ước tính theo tốc độ, chưa mô hình hóa lịch ca và buffer.')


if __name__ == '__main__':
    import uvicorn
    uvicorn.run('app:app',host='0.0.0.0',port=8050)
