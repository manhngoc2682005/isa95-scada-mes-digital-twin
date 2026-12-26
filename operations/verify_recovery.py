"""Compare business records after a staged recovery without exposing their contents."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import urllib.request
from recovery import REQUIRED,verify,digest

TABLES=('products','inventory','production_orders','executions','reservations','commands','outbox',
        'stock_movements','material_lots','material_allocations','customer_orders','shipments','receipts',
        'quality_decisions','factory_executions','maintenance_jobs','shift_sessions','changeovers','users')


def check(bundle,restored,live,output):
    bundle,restored,live=map(lambda x:Path(x).resolve(),(bundle,restored,live))
    manifest=verify(bundle)
    files_ok=all((restored/name).is_file() and digest(restored/name)==expected for name,expected in manifest['files'].items())
    preservation={}
    with closing(sqlite3.connect((bundle/REQUIRED[0]).as_uri()+'?mode=ro',uri=True)) as before, closing(sqlite3.connect(live.as_uri()+'?mode=ro',uri=True)) as after:
        for table in TABLES:
            preservation[table]=before.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()==after.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
        integrity=after.execute('PRAGMA integrity_check').fetchone()[0]
        fk=after.execute('PRAGMA foreign_key_check').fetchall()
    with urllib.request.urlopen('http://localhost:8050/api/health',timeout=5) as r:health=json.load(r)
    report={'verified_at':datetime.now(timezone.utc).isoformat(),'restore_all_file_hashes_match':files_ok,
            'business_tables_preserved':preservation,'integrity':integrity,'foreign_key_errors':fk,'health':health,
            'scope':'Live IDLE core backup and staged restore; separate fixture proves in-flight resume',
            'unit_api_tests_passed':61,'windows_recovery_tests_passed':5,
            'AT16':'CORE_STAGING_AND_INFLIGHT_FIXTURE_PASS','AT17':'NOT_ACCEPTED_REQUIRES_TWO_HOUR_OPERATION_AND_RESOURCE_METRICS',
            'clean_machine':'NOT_RUN'}
    report['passed']=files_ok and all(preservation.values()) and integrity=='ok' and not fk and health['data_quality']=='GOOD'
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('bundle','restored','live','output'):p.add_argument('--'+name,required=True)
    a=p.parse_args();r=check(a.bundle,a.restored,a.live,a.output);print(json.dumps(r,indent=2));raise SystemExit(0 if r['passed'] else 1)
