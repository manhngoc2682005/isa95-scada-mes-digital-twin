import csv
import io
import math
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, ConfigDict
import production as db
import observability as obs
import factory
import security

router=APIRouter(prefix='/api/ops')


class Ack(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    note: str=Field(min_length=3,max_length=500)


@router.get('/alarms')
def alarms(active: bool=False):
    return db.rows('SELECT * FROM operator_alarms '+('WHERE cleared_at IS NULL ' if active else '')+'ORDER BY id DESC LIMIT 200')


@router.post('/alarms/{alarm_id}/ack')
def ack(alarm_id:int, body:Ack):
    try:
        return obs.acknowledge(alarm_id,security.actor.get(),body.note)
    except db.Conflict as e:
        raise HTTPException(404,str(e)) from e


@router.get('/trends')
def trends(hours:float=Query(1,gt=0,le=168),execution_id:str|None=None):
    return obs.trends(hours,execution_id)


@router.get('/analytics')
def analytics(hours:float=Query(24,gt=0,le=8760)):
    return obs.analytics(hours)


@router.get('/executions/{eid}')
def detail(eid:str):
    try:
        return obs.detail(eid)
    except db.Conflict as e:
        raise HTTPException(404,str(e)) from e


@router.get('/executions/{eid}/b2mml')
def b2mml(eid:str):
    try:
        return obs.b2mml_export(eid)
    except db.Conflict as e:
        raise HTTPException(404,str(e)) from e


@router.get('/audit-verify')
def audit_verify():
    return factory.verify_audit_chain()


@router.get('/schedule')
def schedule():
    orders = db.rows("SELECT o.*, p.product_name, p.ideal_speed_bpm FROM production_orders o LEFT JOIN products p USING(product_code) WHERE o.status IN ('PLANNED','DISPATCHING','IN_PROGRESS') ORDER BY o.due_date, o.created_at")
    last_setup = db.rows('SELECT product_code FROM changeovers ORDER BY id DESC LIMIT 1')
    prev_sku = last_setup[0]['product_code'] if last_setup else 'PROD_WATER_500'
    cursor = datetime.now(timezone.utc)
    blocks = []
    total_cip_min = 0
    for idx, o in enumerate(orders):
        sku = o['product_code']
        if sku == 'PROD_ENERGY_330':
            blocks.append({'sequence':idx+1,'order_id':o['order_id'],'product_code':sku,'target_quantity':o['target_quantity'],
                           'status':'BLOCKED_INCOMPATIBLE_LINE','cip_minutes':0,'cip_type':'NONE','run_minutes':0,
                           'planned_start':None,'planned_end':None,'due_date':o['due_date'],'on_time':False,
                           'note':'Lon 330ml cần chuyền ghép mí riêng (Canning Line 02).'})
            continue
        cip_min, cip_type, cip_desc = (0, 'READY', 'Đã khớp SKU hiện tại') if idx == 0 and sku == prev_sku else factory.CIP_MATRIX.get((prev_sku, sku), (15, 'STANDARD_CIP', 'Vệ sinh chuyển đổi SKU'))
        speed = float(o['ideal_speed_bpm'] or 60.0)
        remaining = max(0, int(o['target_quantity']) - int(o['produced_quantity'] or 0))
        run_min = round(math.ceil(remaining * 1.02) / speed, 2)
        cip_start = cursor
        run_start = cip_start + timedelta(minutes=cip_min)
        run_end = run_start + timedelta(minutes=run_min)
        due = datetime.fromisoformat(o['due_date'].replace(' ','T'))
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        on_time = run_end <= due
        blocks.append({
            'sequence': idx+1,
            'order_id': o['order_id'],
            'product_code': sku,
            'product_name': o['product_name'],
            'target_quantity': o['target_quantity'],
            'remaining_quantity': remaining,
            'status': o['status'],
            'from_sku': prev_sku,
            'cip_minutes': cip_min,
            'cip_type': cip_type,
            'cip_description': cip_desc,
            'run_minutes': run_min,
            'planned_start': run_start.isoformat(),
            'planned_end': run_end.isoformat(),
            'due_date': due.isoformat(),
            'on_time': on_time
        })
        total_cip_min += cip_min
        prev_sku = sku
        cursor = run_end
    return {
        'work_center': 'PET_BOTTLING_LINE_01',
        'generated_at': db.now(),
        'total_orders': len(blocks),
        'total_cip_changeover_minutes': total_cip_min,
        'cip_matrix': [{'from':k[0],'to':k[1],'minutes':v[0],'code':v[1],'description':v[2]} for k,v in factory.CIP_MATRIX.items()],
        'schedule': blocks
    }


@router.get('/export.csv')
def export(hours:float=Query(24,gt=0,le=8760)):
    output=io.StringIO()
    writer=csv.writer(output)
    fields=['execution_id','order_id','status','good','scrap','run_sec','planned_sec','created_at']
    writer.writerow(fields)
    for row in obs.analytics(hours)['executions']:
        values=[row[k] for k in fields]
        writer.writerow(["'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r','\n')) else v for v in values])
    return Response('\ufeff'+output.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="execution-analytics.csv"'})


class Scenario(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    sales_id:str=Field(min_length=1,max_length=100)
    baseline_speed:float=Field(default=60,gt=0,le=120)
    scenario_speed:float=Field(default=60,gt=0,le=120)
    yield_percent:float=Field(default=98,ge=1,le=100)
    downtime_minutes:float=Field(default=15,ge=0,le=1440)
    setup_minutes:float=Field(default=10,ge=0,le=1440)
    shift_minutes:float=Field(default=480,gt=0,le=1440)


@router.post('/scenario')
def scenario(body:Scenario):
    sales=db.rows('SELECT * FROM customer_orders WHERE sales_id=?',(body.sales_id,))
    if not sales:
        raise HTTPException(404,'Không tìm thấy đơn khách hàng.')
    sale=sales[0]
    if sale['order_id'] and db.rows('SELECT 1 FROM executions WHERE order_id=? AND status!=?',(sale['order_id'],'REJECTED')):
        raise HTTPException(409,'Mô phỏng trước sản xuất chỉ áp dụng cho đơn chưa chạy; không tính đè lên lệnh đang thực hiện.')
    mrp=factory.mrp(body.sales_id)
    attempts=math.ceil(sale['quantity']/(body.yield_percent/100))
    baseline=attempts/body.baseline_speed+body.setup_minutes
    duration=attempts/body.scenario_speed+body.setup_minutes+body.downtime_minutes
    reasons=[]
    if not mrp['ready']: reasons.append('Thiếu vật tư đã duyệt Đạt chất lượng')
    if attempts>mrp['attempt_budget']: reasons.append('Tỷ lệ hao hụt giả định vượt mức dự phòng phế phẩm 10%')
    if duration>body.shift_minutes: reasons.append('Vượt thời lượng ca còn lại đã khai báo')
    if sale['product_code']=='PROD_ENERGY_330': reasons.append('Mặt hàng đóng lon không tương thích với dây chuyền chiết chai PET')
    if db.rows("SELECT 1 FROM maintenance_jobs WHERE status='OPEN'"): reasons.append('Đang có phiếu bảo trì mở')
    if db.rows("SELECT 1 FROM executions WHERE status NOT IN ('COMPLETED','REJECTED')"): reasons.append('Dây chuyền đang có lần chạy khác')
    eta=datetime.now(timezone.utc)+timedelta(minutes=duration)
    due=datetime.fromisoformat(sale['due_date'])
    late=(eta-due).total_seconds()/60 if due.tzinfo else None
    return {'baseline_minutes':round(baseline,2),'scenario_minutes':round(duration,2),'delta_minutes':round(duration-baseline,2),
            'estimated_finish_if_started_now':eta.isoformat(),'late_minutes':max(0,late) if late is not None else None,
            'feasible':not reasons,'constraints':reasons,'materials':mrp['materials'],'attempts':attempts,
            'assumptions':['Ước tính trước sản xuất nếu bắt đầu ngay; không làm thay đổi lịch hay số liệu thực tế.',
                'Tốc độ vận hành khai báo tối đa 120 chai/phút; chưa tính độ trễ bộ đệm trung gian.',
                'Hai phương án dùng chung tỷ lệ đạt và thời gian đổi mặt hàng; cần mở ca và xác nhận vệ sinh trước khi nạp chuyền.']}
