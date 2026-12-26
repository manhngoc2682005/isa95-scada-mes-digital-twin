"""Read-only concurrent HTTP load probe; durations are measured wall time, never virtual time."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import threading
import time
import urllib.request
from urllib.parse import urlsplit

PATHS=('/api/status','/api/oee','/api/orders','/api/ops/alarms','/api/ops/trends?hours=1','/api/ops/analytics')


def run(base,duration,clients,interval,output):
    if urlsplit(base).hostname not in ('localhost','127.0.0.1','::1'):raise ValueError('Probe is restricted to local demo endpoints')
    if duration<=0 or not 1<=clients<=32 or interval<0.1:raise ValueError('Invalid load parameters')
    started=time.monotonic();deadline=started+duration
    lock=threading.Lock();latencies={p:[] for p in PATHS};errors=[];stale=0;requests=0
    def client(index):
        nonlocal requests,stale
        step=index
        while time.monotonic()<deadline:
            path=PATHS[step%len(PATHS)];step+=1;t=time.monotonic()
            try:
                with urllib.request.urlopen(base.rstrip('/')+path,timeout=10) as response:
                    payload=json.load(response)
                    if response.status!=200:raise ValueError('HTTP '+str(response.status))
                elapsed=(time.monotonic()-t)*1000
                with lock:
                    latencies[path].append(elapsed);requests+=1
                    if path=='/api/status' and payload.get('data_quality')!='GOOD':stale+=1
            except Exception as exc:
                with lock:errors.append({'endpoint':path,'type':type(exc).__name__});requests+=1
            remaining=min(interval,max(0,deadline-time.monotonic()))
            if remaining:time.sleep(remaining)
    with ThreadPoolExecutor(max_workers=clients) as pool:list(pool.map(client,range(clients)))
    metrics={}
    for path,values in latencies.items():
        values.sort();metrics[path]={'count':len(values),'p95_ms':round(values[max(0,math.ceil(len(values)*.95)-1)],2) if values else None,'max_ms':round(max(values),2) if values else None}
    passed=not errors and stale==0 and all(m['p95_ms'] is not None and m['p95_ms']<=2000 for m in metrics.values())
    report={'scope':'READ_ONLY_HTTP_DEMO','requested_seconds':duration,'elapsed_seconds':round(time.monotonic()-started,2),'clients':clients,
            'interval_seconds_per_client':interval,'requests':requests,'error_count':len(errors),'error_examples':errors[:10],
            'stale_status_samples':stale,'endpoints':metrics,'passed':passed,
            'two_hour_duration_met':duration>=7200,'full_AT17':False,
            'limitations':['Does not prove production throughput, broker recovery, CPU/RAM stability or browser rendering latency.']}
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base',default='http://localhost:8050');p.add_argument('--seconds',type=float,default=7200)
    p.add_argument('--clients',type=int,default=6);p.add_argument('--interval',type=float,default=.5);p.add_argument('--output',required=True)
    a=p.parse_args();result=run(a.base,a.seconds,a.clients,a.interval,a.output);print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
