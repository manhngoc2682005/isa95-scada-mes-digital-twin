"""Isolated HTTP + real MQTT smoke; unique topics/client IDs, temporary DB/checkpoint.

Run inside the mes_erp image with project root mounted at /workspace.
No production topics, orders, stock or historian are touched.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
import urllib.request
import urllib.error
import http.cookiejar
import signal
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = 'http://127.0.0.1:18051'
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
csrf = ''


def request(path, data=None, expected=200):
    req = urllib.request.Request(BASE+path, data=json.dumps(data).encode() if data is not None else None,
                                headers={'Content-Type':'application/json','X-CSRF-Token':csrf})
    try:
        response = opener.open(req,timeout=3)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        result = json.load(response)
        assert response.status == expected,(path,response.status,result)
        return result


def wait_for(fn, timeout=20):
    deadline = time.monotonic()+timeout
    last = None
    while time.monotonic()<deadline:
        try:
            last = fn()
            if last:
                return last
        except (OSError,AssertionError) as exc:
            last = str(exc)
        time.sleep(.2)
    raise AssertionError(('Timed out',last))


def run():
    global csrf
    children = []
    with tempfile.TemporaryDirectory(prefix='g1-integration-') as folder:
        prefix = 'audit/g1/'+uuid.uuid4().hex
        env = {**os.environ,'UNS_TOPIC':prefix,'MES_DB_PATH':folder+'/mes.db',
               'MES_BOOTSTRAP_FILE':folder+'/bootstrap.txt','MQTT_SIGNING_KEY_FILE':folder+'/key',
               'SIM_CHECKPOINT':folder+'/checkpoint.json','DISABLE_OPCUA':'1','DISABLE_HISTORIAN':'1'}
        Path(folder+'/key').write_text(uuid.uuid4().hex+uuid.uuid4().hex)
        logs = open(folder+'/logs.txt','w+')
        def launch(kind):
            local = {**env,'MQTT_CLIENT_ID':prefix.replace('/','-')+'-'+kind}
            if kind == 'mes':
                args = [sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','18051']
                cwd = ROOT/'mes_erp'
            else:
                args = [sys.executable,'plc_simulator.py']
                cwd = ROOT/'simulator'
            child = subprocess.Popen(args,cwd=cwd,env=local,stdout=logs,stderr=logs)
            children.append(child)
            return child
        try:
            backend,sim = launch('mes'),launch('sim')
            wait_for(lambda:request('/api/health')['data_quality']=='GOOD')
            request('/api/control',{'command':'START'},401)
            password = Path(folder+'/bootstrap.txt').read_text().split('Password: ')[1].splitlines()[0]
            csrf = request('/api/auth/login',{'username':'admin','password':password})['csrf']
            saved_csrf = csrf
            csrf = 'invalid'
            request('/api/control',{'command':'START'},403)
            csrf = saved_csrf
            request('/api/admin/users',{'username':'observer','password':'observer-pass-123','role':'viewer'},201)
            csrf = request('/api/auth/login',{'username':'observer','password':'observer-pass-123'})['csrf']
            request('/api/control',{'command':'START'},403)
            request('/api/admin/users',expected=403)
            request('/api/ops/alarms/1/ack',{'note':'Not permitted'},403)
            csrf = request('/api/auth/login',{'username':'admin','password':password})['csrf']
            request('/api/control',{'command':'INVALID'},422)
            for role in ('planner','operator'):
                request('/api/admin/users',{'username':role,'password':'test-password-123','role':role},201)
            csrf = request('/api/auth/login',{'username':'planner','password':'test-password-123'})['csrf']
            request('/api/control',{'command':'START'},403)
            request('/api/orders',{},422)
            csrf = request('/api/auth/login',{'username':'operator','password':'test-password-123'})['csrf']
            request('/api/orders',{},403)
            request('/api/control',{'command':'INVALID'},422)
            csrf = request('/api/auth/login',{'username':'admin','password':password})['csrf']
            stamp = datetime.now(timezone.utc)
            order = {'order_id':'WO-SO-G3','product_code':'PROD_WATER_500','target_quantity':12,
                     'created_at':stamp.isoformat(),'due_date':(stamp+timedelta(days=1)).isoformat()}
            request('/api/orders',{**order,'target_quantity':-1},422)
            request('/api/factory/sales',{'sales_id':'SO-G3','customer':'Isolated G3 customer','product_code':'PROD_WATER_500','quantity':12,'due_date':order['due_date']},201)
            plan = request('/api/factory/sales/SO-G3/plan',{})
            assert plan['order_id']==order['order_id']
            for role in ('warehouse','quality','maintenance'):
                request('/api/admin/users',{'username':role,'password':'test-password-123','role':role},201)
                csrf = request('/api/auth/login',{'username':role,'password':'test-password-123'})['csrf']
                allowed = {'warehouse':'receipts','quality':'quality','maintenance':'maintenance'}[role]
                request('/api/factory/'+allowed,{},422)
                request('/api/factory/sales',{},403)
                request('/api/control',{'command':'START'},403)
                csrf = request('/api/auth/login',{'username':'admin','password':password})['csrf']
            requirements = request('/api/factory/sales/SO-G3/mrp')
            assert requirements['ready'] is False
            scenario=request('/api/ops/scenario',{'sales_id':'SO-G3'})
            assert not scenario['feasible'] and scenario['materials']
            request('/api/orders/WO-SO-G3/dispatch',{},409)
            request('/api/factory/shifts',{'shift_id':'SHIFT-G3','name':'Isolated shift','action':'OPEN'})
            request('/api/factory/setup',{'product_code':'PROD_WATER_500','reason':'Verified cleaning and line clearance','clean_verified':True,'line_clearance':True})
            for index,material in enumerate(requirements['materials']):
                lot='TEST-LOT-'+str(index)
                receipt={'receipt_id':'TEST-RCPT-'+str(index),'lot_id':lot,'supplier':'Isolated supplier','item_code':material['item_code'],'quantity':material['required']}
                request('/api/factory/receipts',receipt,201)
                request('/api/factory/receipts',receipt,201) # Idempotent document retry.
                request('/api/factory/quality',{'lot_id':lot,'decision':'RELEASED','reason':'Test inspection accepted','sample_size':1,'defects':0})
            assert request('/api/factory/sales/SO-G3/mrp')['ready'] is True
            assert request('/api/ops/scenario',{'sales_id':'SO-G3'})['feasible']
            before = {i['item_code']:i['quantity'] for i in request('/api/inventory')}
            # Pause only the isolated simulator: commands are retried while no ACK arrives.
            sim.send_signal(signal.SIGSTOP)
            result = request('/api/orders/WO-SO-G3/dispatch',{},202)
            assert result['status']=='PENDING'
            wait_for(lambda:any(c['command_id']==result['command_id'] and c['attempts']>=2 for c in request('/api/commands')))
            backend.terminate(); backend.wait(timeout=10)
            backend = launch('mes')
            wait_for(lambda:request('/api/health')['mqtt_connected'])
            assert any(c['command_id']==result['command_id'] and c['status']=='PENDING' for c in request('/api/commands'))
            sim.send_signal(signal.SIGCONT)
            wait_for(lambda:any(c['command_id']==result['command_id'] and c['status']=='ACKNOWLEDGED' for c in request('/api/commands')))
            request('/api/orders/WO-SO-G3/dispatch',{},409)
            wait_for(lambda:request('/api/status')['good_count']>=2)
            # Backend restart retains transaction data and consumes retained simulator state.
            backend.terminate(); backend.wait(timeout=10)
            backend = launch('mes')
            wait_for(lambda:request('/api/health')['data_quality']=='GOOD')
            assert request('/api/executions')[0]['execution_id']==result['execution_id']
            # Simulator restart persists counters and suspends instead of automatically running.
            old = request('/api/status')['good_count']
            sim.terminate(); sim.wait(timeout=10)
            sim = launch('sim')
            wait_for(lambda:request('/api/status')['state']=='SUSPENDED')
            assert request('/api/status')['good_count']>=old
            request('/api/control',{'command':'RESUME'},202)
            wait_for(lambda:request('/api/orders')[0]['status']=='COMPLETED',30)
            lots = request('/api/genealogy')
            assert len(lots)==1 and lots[0]['good_quantity']==12
            actual = request('/api/executions')[0]
            after = {i['item_code']:i['quantity'] for i in request('/api/inventory')}
            assert after['FG_WATER_500']-before['FG_WATER_500']==12
            assert before['RM_LABEL_WATER']-after['RM_LABEL_WATER']==actual['good']+actual['scrap']
            assert len([m for m in request('/api/stock-movements') if m['reference']==result['execution_id']])==5
            backend.terminate(); backend.wait(timeout=10)
            backend = launch('mes')
            wait_for(lambda:request('/api/health')['data_quality']=='GOOD')
            assert len(request('/api/genealogy'))==1
            assert len([m for m in request('/api/stock-movements') if m['reference']==result['execution_id']])==5
            fg='FG-'+result['execution_id']
            shipment={'shipment_id':'SHIP-G3','sales_id':'SO-G3','lot_id':fg,'quantity':6}
            request('/api/factory/shipments',shipment,409) # FG must pass QC first.
            request('/api/factory/quality',{'lot_id':fg,'decision':'RELEASED','reason':'Finished lot inspection accepted','sample_size':3,'defects':0})
            request('/api/factory/shipments',shipment,201)
            request('/api/factory/shipments',shipment,201)
            request('/api/factory/quality',{'lot_id':'TEST-LOT-0','decision':'HOLD','reason':'Supplier recall investigation','sample_size':0,'defects':0})
            request('/api/factory/shipments',{**shipment,'shipment_id':'SHIP-G3-2'},409)
            trace=request('/api/factory/trace/TEST-LOT-0')
            assert trace['executions'][0]['shipments'][0]['shipment_id']=='SHIP-G3'
            request('/api/factory/quality',{'lot_id':'TEST-LOT-0','decision':'RELEASED','reason':'Recall investigation cleared','sample_size':1,'defects':0})
            request('/api/factory/shipments',{**shipment,'shipment_id':'SHIP-G3-2'},201)
            overview=request('/api/factory/overview')
            assert overview['sales'][0]['status']=='SHIPPED' and overview['sales'][0]['shipped_quantity']==12
            assert len(overview['receipts'])==4 and len(overview['shipments'])==2
            whatif = request('/api/digitaltwin/whatif',{'target_quantity':500,'planned_speed_bpm':60,'simulated_downtime_minutes':15})
            assert whatif['feasible'] is False and whatif['required_speed_to_recover_bpm'] is None
            # Stale source must prevent commands, rather than claiming success.
            sim.terminate(); sim.wait(timeout=10)
            wait_for(lambda:request('/api/health')['data_quality']=='STALE',10)
            request('/api/control',{'command':'START'},503)
            alarm=wait_for(lambda:next((a for a in request('/api/ops/alarms?active=true') if a['condition']=='SOURCE_STALE'),None))
            request('/api/ops/alarms/'+str(alarm['id'])+'/ack',{'note':'Operator investigated disconnected simulator'})
            assert any(a['id']==alarm['id'] and a['ack_by']=='admin' for a in request('/api/ops/alarms?active=true'))
            evidence=request('/api/ops/executions/'+result['execution_id'])
            assert len(evidence['materials'])==4 and len(evidence['movements'])==5
            assert request('/api/ops/analytics')['good']==12
            assert request('/api/ops/trends')['points']
            request('/api/ops/scenario',{'sales_id':'SO-G3'},409)
            print('PASS: G4 scenario gates, alarm RBAC/ACK, persistent trends, weighted analytics and execution evidence')
            assert any(a['result']==403 for a in request('/api/admin/audit'))
            request('/api/auth/logout',{},200)
            request('/api/control',{'command':'START'},401)
            print('PASS: G3 sales/MRP/receipt/QC/5-station production/shipment/recall trace; G2 login/CSRF/RBAC/logout/audit, delayed ACK retries across backend restart, simulator restart/resume, stock dedup, stale control rejection')
        except Exception:
            logs.flush(); logs.seek(0)
            print(logs.read()[-10000:])
            raise
        finally:
            for child in children:
                if child.poll() is None:
                    child.send_signal(signal.SIGCONT)
                    child.terminate()
                    child.wait(timeout=10)
            logs.close()
            # Remove only retained snapshots from this randomly generated test namespace.
            import paho.mqtt.client as mqtt
            cleanup = mqtt.Client(client_id='cleanup-'+uuid.uuid4().hex)
            cleanup.connect(env.get('MQTT_BROKER','localhost'),int(env.get('MQTT_PORT','1883')))
            cleanup.loop_start()
            for suffix in ('status','production/count','availability'):
                cleanup.publish(prefix+'/'+suffix,b'',qos=1,retain=True).wait_for_publish(timeout=3)
            cleanup.disconnect(); cleanup.loop_stop()


if __name__ == '__main__':
    run()
