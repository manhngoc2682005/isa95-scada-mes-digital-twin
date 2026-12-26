"""Five serial stations with finite buffers, deterministic cycle integration and WIP."""
import math
from datetime import datetime, timezone
NAMES = ('INFEED','FILLING','CAPPING','QC','PACKING')

def initialize(p):
    p.started_units = 0
    p.buffers = [0,0,0,0]
    p.spc_samples = []
    p.stations = [{'station':name,'busy':False,'progress':0.0,'fault':False,'status':'IDLE',
                   'completed':0,'fault_sec':0.0,'blocked_sec':0.0,'starved_sec':0.0} for name in NAMES]

def wip(p):
    return sum(p.buffers)+sum(int(s['busy']) for s in p.stations)

def step(p,dt):
    for i in range(4,-1,-1):
        s = p.stations[i]
        if s['fault']:
            s['status'] = 'FAULT'
            s['fault_sec'] += dt
            continue
        if not s['busy']:
            if i==0:
                load = p.good_count+wip(p)<p.target_quantity and p.started_units<p.attempt_budget
                if load:
                    p.started_units += 1
            else:
                load = p.buffers[i-1]>0
                if load:
                    p.buffers[i-1] -= 1
            if load:
                s['busy'],s['progress'] = True,0.0
            else:
                s['status'] = 'IDLE' if i==0 else 'STARVED'
                if i>0:
                    s['starved_sec'] += dt
                continue
        s['progress'] = min(1.0,s['progress']+p.recipe_speed_rpm/60*dt)
        s['status'] = 'PROCESSING'
        if s['progress']<1-1e-9:
            continue
        if i<4 and p.buffers[i]>=p.buffer_capacity:
            s['status'] = 'BLOCKED'
            s['blocked_sec'] += dt
            continue
        s['busy'],s['progress'] = False,0.0
        s['completed'] += 1
        if i==1:
            p.tank_level = max(0,p.tank_level-p.recipe_target_volume/1000000*100)
            phase = math.sin(s['completed']*0.63)*1.15 + math.cos(s['completed']*0.27)*0.45 + (p.motor_speed-60)*0.015
            p.last_fill_ml = round(p.recipe_target_volume + phase, 2)
        if i==2:
            p.last_torque_nm = round(1.80 + math.sin(s['completed']*0.51)*0.08 + math.cos(s['completed']*0.19)*0.03, 3)
        if i==3:
            rejected = p.rng.random()<p.defect_probability
            samples = getattr(p,'spc_samples',None)
            if isinstance(samples,list):
                fill_val = getattr(p,'last_fill_ml',p.recipe_target_volume)
                if rejected:
                    fill_val = round(p.recipe_target_volume - 6.2, 2)
                samples.append({'unit_seq':s['completed'],'fill_ml':fill_val,
                                'torque_nm':getattr(p,'last_torque_nm',1.80),'rejected':rejected})
                if len(samples)>30:
                    del samples[:-30]
            if rejected:
                p.scrap_count += 1
            else:
                p.buffers[i] += 1
        elif i==4:
            p.good_count += 1
        else:
            p.buffers[i] += 1
    if p.good_count==p.target_quantity and wip(p)==0:
        p.state = 'COMPLETED'
        p.completed_at = datetime.now(timezone.utc).isoformat()
        p.motor_speed = 0
    elif (p.started_units>=p.attempt_budget and wip(p)==0) or p.tank_level<=5:
        p.state,p.fault_code,p.fault_reason = 'FAULT',103,'MATERIAL_LIMIT'
        p.motor_speed = 0
