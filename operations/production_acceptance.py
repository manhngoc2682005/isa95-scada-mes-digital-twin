"""Wall-clock production soak on the explicitly marked g5acc stack only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime,timezone,timedelta
import http.cookiejar
import json
import math
from pathlib import Path
import sqlite3
import statistics
import subprocess
import threading
import time
import traceback
import urllib.error
import urllib.request

BASE='http://127.0.0.1:18050'
ENDPOINTS=('/api/status','/api/oee','/api/orders','/api/ops/alarms','/api/ops/trends?hours=1','/api/ops/analytics')


def atomic_json(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)


class Acceptance:
    def __init__(self,root,output,seconds):
        self.root=Path(root).resolve();self.output=Path(output).resolve();self.output.mkdir(parents=True,exist_ok=True)
        if (self.root/'ACCEPTANCE_ONLY').read_text().strip()!='g5acc':raise ValueError('Not an acceptance-only workspace')
        self.compose=['docker','compose','-p','g5acc','-f',str(self.root/'acceptance.compose.json')]
        self.seconds=seconds;self.stop=threading.Event();self.outage=threading.Event();self.lock=threading.Lock()
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.csrf='';self.started=time.monotonic();self.started_utc=datetime.now(timezone.utc).isoformat()
        self.latencies={p:[] for p in ENDPOINTS};self.http_errors=[];self.unexpected_stale=0;self.expected_stale=0
        self.resources=[];self.resource_errors=[];self.batches=[];self.events=[];self.max_backlog=0;self.failure=None

    def request(self,path,data=None,expected=200):
        req=urllib.request.Request(BASE+path,data=json.dumps(data).encode() if data is not None else None,
            headers={'Content-Type':'application/json','X-CSRF-Token':self.csrf})
        try:r=self.client.open(req,timeout=15)
        except urllib.error.HTTPError as e:r=e
        with r:
            payload=json.load(r)
            if r.status!=expected:raise AssertionError((path,r.status,payload))
            return payload

    def wait(self,fn,timeout=60):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            value=fn()
            if value:return value
            self.stop.wait(.5)
        raise TimeoutError('Acceptance condition timed out')

    def event(self,name,**data):
        self.events.append({'event':name,'elapsed_seconds':round(time.monotonic()-self.started,2),**data})
        self.progress()

    def progress(self):
        atomic_json(self.output/'progress.json',{'state':'FAILED' if self.failure else 'RUNNING',
            'started_at':self.started_utc,'elapsed_seconds':round(time.monotonic()-self.started,2),'required_seconds':self.seconds,
            'completed_batches':len(self.batches),'good_shipped':sum(b['good'] for b in self.batches),
            'http_requests':sum(len(v) for v in self.latencies.values()),'http_errors':len(self.http_errors),
            'unexpected_stale':self.unexpected_stale,'resource_samples':len(self.resources),
            'last_event':self.events[-1] if self.events else None,'failure':self.failure})

    def load(self,index):
        step=index
        while not self.stop.is_set():
            path=ENDPOINTS[step%len(ENDPOINTS)];step+=1;start=time.monotonic()
            try:
                with urllib.request.urlopen(BASE+path,timeout=10) as r:data=json.load(r)
                with self.lock:
                    self.latencies[path].append((time.monotonic()-start)*1000)
                    if path=='/api/status' and data.get('data_quality')!='GOOD':
                        if self.outage.is_set():self.expected_stale+=1
                        else:self.unexpected_stale+=1
            except Exception as e:
                with self.lock:self.http_errors.append({'elapsed':time.monotonic()-self.started,'type':type(e).__name__})
            self.stop.wait(.5)

    def monitor(self):
        names=['g5acc_'+s for s in ('mes_erp','simulator','mosquitto','influxdb','grafana','fuxa','nodered')]
        while not self.stop.is_set():
            try:
                p=subprocess.run(['docker','stats','--no-stream','--format','{{json .}}',*names],capture_output=True,text=True,timeout=25,check=True)
                rows=[json.loads(line) for line in p.stdout.splitlines() if line.strip()]
                sample={'elapsed_seconds':round(time.monotonic()-self.started,2),'containers':rows}
                with closing(sqlite3.connect((self.root/'mes_erp/industrial_mes_erp.db').as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
                    sample['outbox_pending']=c.execute("SELECT COUNT(*) FROM outbox WHERE state IN ('QUEUED','WAITING_ACK','UNKNOWN')").fetchone()[0]
                    sample['unknown']=c.execute("SELECT COUNT(*) FROM outbox WHERE state='UNKNOWN'").fetchone()[0]
                self.max_backlog=max(self.max_backlog,sample['outbox_pending']);self.resources.append(sample)
                with (self.output/'resources.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(sample)+'\n')
                self.progress()
            except Exception as e:self.resource_errors.append(type(e).__name__+': '+str(e)[:160])
            self.stop.wait(30)

    def setup(self):
        self.wait(lambda:self.request('/api/health')['data_quality']=='GOOD')
        password=(self.root/'mes_erp/bootstrap-admin.txt').read_text().split('Password: ')[1].splitlines()[0]
        self.csrf=self.request('/api/auth/login',{'username':'admin','password':password})['csrf']
        self.request('/api/factory/shifts',{'shift_id':'G5-SHIFT','name':'G5 wall-clock acceptance','action':'OPEN'})
        self.event('SHIFT_OPEN')

    def control(self,command,**kwargs):
        result=self.request('/api/control',{'command':command,**kwargs},202)
        cid=result['command_id']
        self.wait(lambda:any(c['command_id']==cid and c['status']=='ACKNOWLEDGED' for c in self.request('/api/commands')),30)
        return result

    def broker_outage(self):
        self.outage.set();start=time.monotonic();self.event('BROKER_OUTAGE_START')
        try:
            subprocess.run([*self.compose,'stop','--timeout','10','mosquitto'],check=True,capture_output=True,timeout=30)
            self.wait(lambda:self.request('/api/health')['data_quality']=='STALE',12)
            self.request('/api/control',{'command':'START'},503)
            self.event('STALE_CONTROL_REJECTED')
            self.stop.wait(max(0,60-(time.monotonic()-start)))
        finally:
            subprocess.run([*self.compose,'start','mosquitto'],check=True,capture_output=True,timeout=30)
        self.wait(lambda:self.request('/api/health')['data_quality']=='GOOD',90)
        self.event('BROKER_RECOVERED',outage_to_recovery_seconds=round(time.monotonic()-start,2))
        self.outage.clear()

    def batch(self,index):
        sku='PROD_WATER_500' if index%2 else 'PROD_TEA_450'
        so=f'G5-SO-{index:03d}';qty=180
        self.request('/api/factory/setup',{'product_code':sku,'reason':'Acceptance cleaning and line clearance','clean_verified':True,'line_clearance':True})
        self.request('/api/factory/sales',{'sales_id':so,'customer':'Isolated acceptance customer','product_code':sku,'quantity':qty,'due_date':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()},201)
        oid=self.request('/api/factory/sales/'+so+'/plan',{})['order_id']
        for i,m in enumerate(self.request('/api/factory/sales/'+so+'/mrp')['materials']):
            lot=so+'-RM-'+str(i)
            self.request('/api/factory/receipts',{'receipt_id':so+'-R-'+str(i),'lot_id':lot,'supplier':'Acceptance supplier','item_code':m['item_code'],'quantity':m['required']},201)
            self.request('/api/factory/quality',{'lot_id':lot,'decision':'RELEASED','reason':'Incoming sample accepted','sample_size':1,'defects':0})
        dispatch=self.request('/api/orders/'+oid+'/dispatch',{},202);eid=dispatch['execution_id'];self.event('BATCH_DISPATCH',order_id=oid)
        start=time.monotonic();fault=False;outage=False;previous_good=0
        while True:
            p=self.request('/api/status')
            if p.get('execution_id')==eid and p.get('data_quality')=='GOOD':
                assert p['good_count']>=previous_good;previous_good=p['good_count']
                assert p['started_units']==p['good_count']+p['scrap_count']+p['wip_count']
                if p['state']=='COMPLETED':break
                if p['state']=='FAULT':raise AssertionError('Unexpected process fault: '+str(p.get('fault_reason')))
                if index==1 and not fault and time.monotonic()-start>35:
                    self.control('INJECT_STATION_FAULT',station='CAPPING');self.stop.wait(25)
                    stalled=self.request('/api/status')
                    assert stalled['buffers'][1]==8 and stalled['stations'][4]['status']=='STARVED'
                    self.control('CLEAR_STATION_FAULT',station='CAPPING');fault=True;self.event('STATION_FAULT_RECOVERED')
                if index==2 and not outage and time.monotonic()-start>35:
                    self.broker_outage();outage=True
            if time.monotonic()-start>600:raise TimeoutError('Batch exceeded ten minutes')
            self.stop.wait(1)
        self.wait(lambda:any(e['execution_id']==eid and e['status']=='COMPLETED' for e in self.request('/api/executions')),15)
        fg='FG-'+eid
        self.request('/api/factory/shipments',{'shipment_id':so+'-SHIP','sales_id':so,'lot_id':fg,'quantity':qty},409)
        self.request('/api/factory/quality',{'lot_id':fg,'decision':'RELEASED','reason':'Finished sample accepted','sample_size':3,'defects':0})
        shipment={'shipment_id':so+'-SHIP','sales_id':so,'lot_id':fg,'quantity':qty}
        self.request('/api/factory/shipments',shipment,201);self.request('/api/factory/shipments',shipment,201)
        detail=self.request('/api/ops/executions/'+eid)
        assert len(detail['movements'])==5 and len(detail['shipments'])==1
        assert detail['execution']['good']==qty and len({m['item_code'] for m in detail['materials']})==4
        self.batches.append({'order_id':oid,'execution_id':eid,'product':sku,'good':qty,'scrap':p['scrap_count'],
                             'run_sec':p['run_sec'],'elapsed_seconds':round(time.monotonic()-start,2)})
        self.event('BATCH_SHIPPED',order_id=oid,good=qty)

    @staticmethod
    def mib(value):
        number,unit=__import__('re').match(r'([\d.]+)\s*(\w+)',value.split('/')[0].strip()).groups()
        return float(number)*{'B':1/1048576,'KiB':1/1024,'MiB':1,'GiB':1024,'kB':1000/1048576,'MB':1000000/1048576,'GB':1000000000/1048576}[unit]

    def report(self):
        metrics={}
        for path,values in self.latencies.items():
            values=sorted(values);metrics[path]={'requests':len(values),'p95_ms':round(values[math.ceil(.95*len(values))-1],2) if values else None,'max_ms':round(max(values),2) if values else None}
        resource_summary={}
        for name in ('g5acc_mes_erp','g5acc_simulator'):
            rows=[r for s in self.resources for r in s['containers'] if r['Name']==name]
            if rows:
                mem=[self.mib(r['MemUsage']) for r in rows];quarter=max(1,len(mem)//4)
                resource_summary[name]={'samples':len(rows),'max_memory_mib':round(max(mem),2),
                    'last_quarter_minus_first_quarter_mib':round(statistics.mean(mem[-quarter:])-statistics.mean(mem[:quarter]),2),
                    'max_cpu_percent':max(float(r['CPUPerc'].rstrip('%')) for r in rows)}
        with closing(sqlite3.connect((self.root/'mes_erp/industrial_mes_erp.db').as_uri()+'?mode=ro',uri=True)) as c:
            integrity=c.execute('PRAGMA integrity_check').fetchone()[0];fk=c.execute('PRAGMA foreign_key_check').fetchall()
            unknown=c.execute("SELECT COUNT(*) FROM outbox WHERE state='UNKNOWN'").fetchone()[0]
            pending=c.execute("SELECT COUNT(*) FROM commands WHERE status='PENDING'").fetchone()[0]
            balances=c.execute('SELECT i.item_code FROM inventory i LEFT JOIN material_lots l USING(item_code) GROUP BY i.item_code HAVING ABS(i.quantity-COALESCE(SUM(l.quantity),0))>0.000001').fetchall()
            shipments=c.execute('SELECT COUNT(*),COALESCE(SUM(quantity),0) FROM shipments').fetchone()
            reservations=c.execute('SELECT COUNT(*) FROM reservations').fetchone()[0]
        elapsed=time.monotonic()-self.started
        checks={'two_hours_wall_clock':elapsed>=7200,'multiple_completed_batches':len(self.batches)>=2,
            'no_http_errors':not self.http_errors,'no_unexpected_stale':self.unexpected_stale==0,
            'p95_under_2s':all(m['p95_ms'] is not None and m['p95_ms']<=2000 for m in metrics.values()),
            'resource_collection':not self.resource_errors and len(resource_summary)==2,
            'memory_under_512mib':len(resource_summary)==2 and all(r['max_memory_mib']<=512 for r in resource_summary.values()),
            'memory_growth_under_128mib':len(resource_summary)==2 and all(r['last_quarter_minus_first_quarter_mib']<=128 for r in resource_summary.values()),
            'integrity_and_balances':integrity=='ok' and not fk and not balances,
            'no_pending_unknown_reservations':pending==unknown==reservations==0,
            'shipments_exactly_once':shipments[0]==len(self.batches) and shipments[1]==sum(b['good'] for b in self.batches),
            'station_fault_test':any(e['event']=='STATION_FAULT_RECOVERED' for e in self.events),
            'broker_recovery_test':any(e['event']=='BROKER_RECOVERED' for e in self.events)}
        report={'started_at':self.started_utc,'finished_at':datetime.now(timezone.utc).isoformat(),'elapsed_seconds':round(elapsed,2),
            'requested_seconds':self.seconds,'checks':checks,'passed':not self.failure and all(checks.values()),'failure':self.failure,
            'http':metrics,'http_errors':self.http_errors[:20],'expected_stale_samples':self.expected_stale,'unexpected_stale_samples':self.unexpected_stale,
            'resources':resource_summary,'resource_errors':self.resource_errors,'max_outbox_backlog':self.max_backlog,
            'batches':self.batches,'events':self.events,'scope':'Real-time isolated production + six HTTP clients; API latency, not browser render latency.'}
        atomic_json(self.output/'production_soak.json',report)
        atomic_json(self.output/'progress.json',{'state':'PASSED' if report['passed'] else 'FAILED',**report})
        return report

    def run(self):
        workers=[]
        try:
            self.setup();self.started=time.monotonic();self.started_utc=datetime.now(timezone.utc).isoformat()
            for fn,args in [(self.monitor,())]+[(self.load,(i,)) for i in range(6)]:
                t=threading.Thread(target=fn,args=args,daemon=True);t.start();workers.append(t)
            index=1
            while time.monotonic()-self.started<self.seconds:
                self.batch(index);index+=1
            self.request('/api/factory/shifts',{'shift_id':'G5-SHIFT','name':'G5 wall-clock acceptance','action':'CLOSE'})
        except Exception as e:
            self.failure=type(e).__name__+': '+str(e);traceback.print_exc()
        finally:
            self.stop.set()
            for t in workers:t.join(timeout=30)
            result=self.report();print(json.dumps({'passed':result['passed'],'checks':result['checks'],'elapsed_seconds':result['elapsed_seconds']},indent=2),flush=True)
        return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--output',required=True);p.add_argument('--seconds',type=float,default=7200)
    a=p.parse_args()
    if a.seconds<=0:p.error('--seconds must be positive')
    result=Acceptance(a.root,a.output,a.seconds).run();raise SystemExit(0 if result['passed'] else 1)
