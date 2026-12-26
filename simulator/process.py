"""Deterministic bottle-cycle engine independent of MQTT, OPC UA and wall time."""
import json
import math
import os
import random
import threading
import uuid
import routing
from datetime import datetime, timezone
from pathlib import Path


class Process:
    def __init__(self, checkpoint=None, seed=42):
        self.lock = threading.RLock()
        self.checkpoint = Path(checkpoint) if checkpoint else None
        self.rng = random.Random(seed)
        self.state = 'IDLE'
        self.order_id = None
        self.product_code = None
        self.execution_id = None
        self.started_at = None
        self.completed_at = None
        self.command_results = {}
        self.journal_epoch = str(uuid.uuid4())
        self.command_highwater = 0
        self.routing_version = None
        self.buffer_capacity = 8
        routing.initialize(self)
        self.good_count = self.scrap_count = self.target_quantity = self.attempt_budget = 0
        self.sequence = 0
        self.run_sec = self.planned_sec = self.downtime_sec = self.progress = 0.0
        self.motor_speed = 0.0
        self.recipe_speed_rpm = self.max_speed_bpm = 60.0
        self.recipe_target_volume = 500.0
        self.defect_probability = 0.015
        self.temperature, self.pressure, self.tank_level = 24.0, 2.0, 85.0
        self.vibration, self.energy_kw = 0.1, 0.5
        self.fault_code, self.fault_reason, self.emergency_stop = 0, '', False
        if self.checkpoint and self.checkpoint.exists():
            saved = json.loads(self.checkpoint.read_text(encoding='utf-8'))
            for key, value in saved['state'].items():
                if key not in ('lock','checkpoint','rng') and (hasattr(self,key) or key in ('spc_samples','last_fill_ml','last_torque_nm')):
                    setattr(self,key,value)
            def tuples(value):
                return tuple(tuples(v) for v in value) if isinstance(value,list) else value
            self.rng.setstate(tuples(saved['random_state']))
            if self.state in ('RUNNING','STARTING','STOPPING'):
                self.state = 'SUSPENDED'
                self.fault_reason = 'RESTART_REQUIRES_RESUME'
                self.motor_speed = 0

    def save(self):
        if not self.checkpoint:
            return
        state = {k:v for k,v in vars(self).items() if k not in ('lock','checkpoint','rng') and not k.startswith('_')}
        self.checkpoint.parent.mkdir(parents=True,exist_ok=True)
        tmp = self.checkpoint.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8') as handle:
            json.dump({'state':state,'random_state':self.rng.getstate()},handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp,self.checkpoint)

    def command(self, p, wall_time):
        with self.lock:
            cmd, cid = p.get('command'), p.get('command_id')
            if cid and cid in self.command_results:
                return self.command_results[cid]
            result = {'command_id':cid,'execution_id':p.get('execution_id'),'status':'REJECTED','reason':'','journal_epoch':self.journal_epoch}
            try:
                if not cid or not isinstance(p.get('expires_at'),(float,int)) or p['expires_at'] < wall_time:
                    raise ValueError('Lệnh thiếu ID hoặc hết hạn.')
                if 'expected_epoch' in p and p['expected_epoch'] != self.journal_epoch:
                    raise ValueError('DEVICE_JOURNAL_CHANGED')
                if 'command_sequence' in p:
                    if type(p['command_sequence']) is not int or p['command_sequence'] <= self.command_highwater:
                        raise ValueError('STALE_COMMAND_SEQUENCE')
                    self.command_highwater = p['command_sequence']
                if cmd == 'DISPATCH':
                    if p.get('routing_version') not in (None,'PET-5ST-V1'):
                        raise ValueError('Unsupported routing version')
                    if self.emergency_stop or self.state not in ('IDLE','COMPLETED','STOPPED'):
                        raise ValueError('Máy chưa sẵn sàng.')
                    if any(s['fault'] for s in self.stations):
                        raise ValueError('Còn lỗi trạm chưa được xử lý.')
                    if self.execution_id and self.good_count < self.target_quantity:
                        raise ValueError('Máy còn lần chạy sản xuất chưa hoàn tất.')
                    target, budget = p['target_quantity'], p['attempt_budget']
                    speed, volume = float(p['speed_rpm']),float(p['target_volume'])
                    if type(target) is not int or type(budget) is not int or not 0 < target <= budget <= 1100001:
                        raise ValueError('Mục tiêu hoặc định mức vật tư không hợp lệ.')
                    if not math.isfinite(speed) or not math.isfinite(volume) or not 0 < speed <= self.max_speed_bpm or not 0 < volume <= 2000:
                        raise ValueError('Thông số công thức vượt giới hạn máy.')
                    if not p.get('execution_id') or not p.get('order_id') or p.get('product_code') not in ('PROD_WATER_500','PROD_TEA_450'):
                        raise ValueError('Thiếu định danh hoặc sản phẩm không tương thích chuyền PET.')
                    self.execution_id,self.order_id,self.product_code = p['execution_id'],p['order_id'],p['product_code']
                    self.started_at = datetime.now(timezone.utc).isoformat()
                    self.completed_at = None
                    self.target_quantity,self.attempt_budget = target,budget
                    self.recipe_speed_rpm,self.recipe_target_volume = speed,volume
                    self.good_count = self.scrap_count = self.sequence = 0
                    self.run_sec = self.planned_sec = self.downtime_sec = self.progress = 0.0
                    self.fault_code,self.fault_reason = 0,''
                    self.state = 'STARTING'
                    self.routing_version = p.get('routing_version')
                    routing.initialize(self)
                else:
                    if p.get('execution_id') != self.execution_id:
                        raise ValueError('Lệnh không khớp với lần chạy hiện tại.')
                    if cmd in ('START','RESUME'):
                        if not self.execution_id or self.good_count >= self.target_quantity or self.emergency_stop or self.fault_code:
                            raise ValueError('Chưa có lệnh đang chạy trên máy hoặc khóa liên động chưa mở.')
                        if self.state not in ('IDLE','STOPPED','SUSPENDED'):
                            raise ValueError('Chỉ khởi động khi máy đang Chờ lệnh, Đã dừng hoặc Tạm dừng.')
                        if self.good_count+self.scrap_count >= self.attempt_budget:
                            raise ValueError('Đã hết định mức vật tư cấp cho lần chạy này.')
                        self.state = 'STARTING'
                    elif cmd in ('INJECT_STATION_FAULT','CLEAR_STATION_FAULT'):
                        allowed = ('RUNNING','STARTING','SUSPENDED') if cmd=='INJECT_STATION_FAULT' else ('RUNNING','STARTING','SUSPENDED','COMPLETED','IDLE','STOPPED','FAULT')
                        if self.routing_version!='PET-5ST-V1' or self.state not in allowed:
                            raise ValueError('Cần có lệnh sản xuất 5 trạm đang hoạt động.')
                        if p.get('station') not in routing.NAMES:
                            raise ValueError('Trạm không hợp lệ.')
                        self.stations[routing.NAMES.index(p['station'])]['fault'] = cmd=='INJECT_STATION_FAULT'
                    elif cmd == 'STOP':
                        if self.state not in ('RUNNING','STARTING','SUSPENDED'):
                            raise ValueError('Không thể dừng máy ở trạng thái hiện tại.')
                        self.state = 'STOPPING'
                    elif cmd == 'PAUSE':
                        if self.state not in ('RUNNING','STARTING'):
                            raise ValueError('Máy chưa chạy.')
                        self.state = 'SUSPENDED'
                    elif cmd == 'E_STOP':
                        self.state,self.emergency_stop = 'FAULT',True
                        self.fault_code,self.fault_reason = 999,'EMERGENCY_STOP'
                    elif cmd == 'RESET':
                        if self.state in ('RUNNING','STARTING','STOPPING'):
                            raise ValueError('Phải dừng máy trước khi đặt lại.')
                        self.emergency_stop,self.fault_code,self.fault_reason = False,0,''
                        if self.state != 'COMPLETED':
                            self.state = 'IDLE'
                        # Never erase counters or execution on reset.
                    elif cmd == 'CLEAR_FAULT':
                        if self.emergency_stop:
                            raise ValueError('Nút dừng khẩn cấp đang giữ; cần bấm Đặt lại trước.')
                        if self.state != 'FAULT':
                            raise ValueError('Máy hiện không có sự cố cần xóa.')
                        self.state,self.fault_code,self.fault_reason = 'IDLE',0,''
                    elif cmd == 'INJECT_FAULT':
                        if not self.execution_id or self.state not in ('RUNNING','STARTING'):
                            raise ValueError('Chỉ tạo sự cố khi dây chuyền đang chạy.')
                        self.state,self.fault_code,self.fault_reason = 'FAULT',101,p.get('type','BOTTLE_JAM')
                    else:
                        raise ValueError('Lệnh không hỗ trợ.')
                result['status'] = 'ACKNOWLEDGED'
            except (KeyError,ValueError,TypeError) as exc:
                result['reason'] = str(exc)
            if cid:
                self.command_results[cid] = result
            self.save()
            return result

    def update(self, dt):
        if not math.isfinite(dt) or dt < 0:
            raise ValueError('Invalid simulation dt')
        # Fixed integration step makes counts and RNG independent of renderer speed.
        with self.lock:
            while dt > 1e-9:
                step = min(0.05,dt)
                dt -= step
                if self.execution_id and self.state != 'COMPLETED':
                    self.planned_sec += step
                    if self.state == 'RUNNING':
                        self.run_sec += step
                    elif self.state in ('FAULT','SUSPENDED','STOPPED','IDLE'):
                        self.downtime_sec += step
                if self.state == 'STARTING':
                    self.motor_speed = min(self.recipe_speed_rpm,self.motor_speed+20*step)
                    if self.motor_speed >= self.recipe_speed_rpm:
                        self.state = 'RUNNING'
                    continue
                if self.state == 'STOPPING':
                    self.motor_speed = max(0,self.motor_speed-25*step)
                    if self.motor_speed == 0:
                        self.state = 'STOPPED'
                elif self.state != 'RUNNING':
                    self.motor_speed = 0
                elif self.routing_version=='PET-5ST-V1':
                    routing.step(self,step)
                else:
                    self.progress += self.recipe_speed_rpm/60*step
                    while self.progress >= 1-1e-9 and self.state == 'RUNNING':
                        self.progress = max(0,self.progress-1)
                        if self.rng.random() < self.defect_probability:
                            self.scrap_count += 1
                        else:
                            self.good_count += 1
                        # 1000 L buffer; no unlimited automatic refill.
                        self.tank_level = max(0,self.tank_level-self.recipe_target_volume/1000/1000*100)
                        if self.good_count == self.target_quantity:
                            self.state = 'COMPLETED'
                            self.completed_at = datetime.now(timezone.utc).isoformat()
                            self.motor_speed = 0
                        elif self.good_count+self.scrap_count >= self.attempt_budget or self.tank_level <= 5:
                            self.state,self.fault_code,self.fault_reason = 'FAULT',103,'MATERIAL_LIMIT'
                            self.motor_speed = 0
                ratio = self.motor_speed/60
                self.temperature,self.pressure = 24+3.5*ratio,2+0.2*ratio
                self.vibration,self.energy_kw = 0.1+1.4*ratio,0.5+4.7*ratio

    def snapshot(self):
        with self.lock:
            self.sequence += 1
            self.save()  # Persist before publishing: reported counters never exceed checkpoint.
            names = ('journal_epoch','state','execution_id','order_id','product_code','good_count','scrap_count','target_quantity','started_at','completed_at',
                     'run_sec','planned_sec','downtime_sec','sequence','fault_code','fault_reason','emergency_stop',
                     'temperature','pressure','tank_level','motor_speed','vibration','energy_kw','max_speed_bpm')
            packml_map = {
                'IDLE': ('IDLE', 4, 'WAIT'),
                'STARTING': ('STARTING', 3, 'ACTING'),
                'RUNNING': ('EXECUTE', 6, 'DUAL'),
                'STOPPING': ('STOPPING', 7, 'ACTING'),
                'STOPPED': ('STOPPED', 2, 'WAIT'),
                'SUSPENDED': ('SUSPENDED', 5, 'WAIT'),
                'FAULT': ('ABORTED', 9, 'WAIT') if self.emergency_stop else ('HELD', 11, 'WAIT'),
                'COMPLETED': ('COMPLETE', 17, 'WAIT'),
            }
            pml_state, pml_code, pml_cat = packml_map.get(self.state, ('STOPPED', 2, 'WAIT'))
            pipeline = {'routing_version':self.routing_version,'started_units':self.started_units,'wip_count':routing.wip(self),
                        'buffers':list(self.buffers),'buffer_capacity':self.buffer_capacity,
                        'spc_samples':list(getattr(self,'spc_samples',[])),
                        'packml_state':pml_state,'packml_code':pml_code,'packml_category':pml_cat,'packml_mode':'PRODUCTION',
                        'stations':[{**s,'status':('FAULT' if s['fault'] else s['status'] if self.state=='RUNNING' else self.state)} for s in self.stations]}
            return {**{k:getattr(self,k) for k in names},**pipeline,'timestamp':datetime.now(timezone.utc).isoformat(),
                    'cycle_time':60/self.recipe_speed_rpm,
                    'state_code':{'IDLE':3,'RUNNING':2,'STARTING':1,'STOPPED':0,'SUSPENDED':4,'FAULT':5,'STOPPING':6,'COMPLETED':7}.get(self.state,0)}
