"""G4 alarm lifecycle, historian gaps, evidence and scenario boundaries."""
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import database
import production as db
import observability as obs
import observability_api as api
import factory
from fastapi import HTTPException
from pydantic import ValidationError


class OpsTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        database.DB_PATH=str(Path(self.folder.name)/'g4.db')
        database.init_database()

    def tearDown(self): self.folder.cleanup()

    def snapshot(self,offset=0,fault=True):
        return {'timestamp':datetime.fromtimestamp(time.time()+offset,timezone.utc).isoformat(),
                'state':'RUNNING','motor_speed':60,'stations':[{'station':'CAPPING','fault':fault}],
                'execution_id':None,'wip_count':3}

    def test_ack_does_not_clear_and_recurrence_has_new_id(self):
        obs.observe(self.snapshot())
        obs.acknowledge(1,'operator','Investigation started')
        obs.acknowledge(1,'other','Cannot overwrite original acknowledgement')
        row=db.rows('SELECT * FROM operator_alarms')[0]
        self.assertIsNone(row['cleared_at']);self.assertEqual(row['ack_by'],'operator')
        obs.observe(self.snapshot(fault=False))
        self.assertIsNotNone(db.rows('SELECT * FROM operator_alarms')[0]['cleared_at'])
        obs.observe(self.snapshot())
        self.assertEqual(len(db.rows('SELECT * FROM operator_alarms')),2)
        self.assertEqual(len(db.rows("SELECT * FROM factory_audit WHERE action='ALARM_ACK'")),1)

    def test_stale_snapshot_does_not_clear_fault(self):
        obs.observe(self.snapshot())
        obs.observe(self.snapshot(-10,False))
        obs.source_health(False);obs.source_health(False)
        self.assertEqual(len(api.alarms(True)),2)
        obs.source_health(True)
        self.assertEqual(len(api.alarms(True)),1)

    def test_duplicate_out_of_order_and_bucket_latest(self):
        p=self.snapshot(-2);obs.observe(p);obs.observe(p)
        obs.observe(self.snapshot(-3,False))
        new=self.snapshot(-1);new['motor_speed']=42;obs.observe(new)
        self.assertEqual(len(db.rows('SELECT * FROM trend_samples')),2)
        points=obs.trends(24)['points']
        self.assertEqual(points[-1]['motor_speed'],42)
        self.assertEqual(obs.trends(1,'unknown')['points'],[])

    def test_historian_gap_is_explicit(self):
        stamp=time.time()
        with db.transaction() as c:
            for t in (stamp-30,stamp-2):
                c.execute('INSERT INTO trend_samples VALUES(?,NULL,?)',(t,'{"motor_speed":60}'))
        self.assertTrue(obs.trends(1)['points'][-1]['gap_before'])

    def test_empty_analytics_is_not_zero_oee(self):
        a=obs.analytics(24)
        self.assertIsNone(a['oee']);self.assertIsNone(a['quality'])
        with self.assertRaises(db.Conflict):obs.detail('missing')

    def test_weighted_oee_not_mean_of_percentages(self):
        with db.transaction() as c:
            for eid,good,scrap,run,planned in [('A',9,1,20,40),('B',80,20,200,200)]:
                c.execute("INSERT INTO executions(execution_id,order_id,machine_id,status,attempt_budget,ideal_cycle,created_at,good,scrap,run_sec,planned_sec) VALUES(?,'WO-2026-001','line1','COMPLETED',200,1,?,?,?,?,?)",(eid,db.now(),good,scrap,run,planned))
        a=obs.analytics(24)
        self.assertAlmostEqual(a['availability'],220/240)
        self.assertAlmostEqual(a['performance'],110/220)
        self.assertAlmostEqual(a['quality'],89/110)
        self.assertAlmostEqual(a['oee'],89/240)
        evidence=obs.detail('A')
        self.assertEqual(evidence['shipments'],[])
        self.assertEqual(evidence['quality_decisions'],[])
        self.assertEqual(evidence['execution']['good'],9)

    def test_scenario_checks_material_shift_yield_without_mutation(self):
        factory.sales(dict(sales_id='SO',customer='Customer',product_code='PROD_WATER_500',quantity=100,due_date='2027-01-01T00:00:00Z'),'planner')
        before=db.rows('SELECT * FROM production_orders')
        d=api.scenario(api.Scenario(sales_id='SO',yield_percent=80,shift_minutes=1))
        self.assertFalse(d['feasible']);self.assertEqual(len(d['constraints']),3)
        self.assertEqual(before,db.rows('SELECT * FROM production_orders'))
        self.assertEqual(db.rows('SELECT * FROM stock_movements WHERE kind!=?',('OPENING_UNVERIFIED',)),[])

    def test_invalid_scenario_inputs(self):
        for value in (float('nan'),float('inf'),121,0):
            with self.assertRaises(ValidationError):api.Scenario(sales_id='SO',scenario_speed=value)
        with self.assertRaises(ValidationError):api.Ack(note='   ')
        with self.assertRaises(HTTPException):api.scenario(api.Scenario(sales_id='unknown'))

    def test_csv_neutralizes_formula_cells(self):
        with db.transaction() as c:
            c.execute("INSERT INTO executions(execution_id,order_id,machine_id,status,attempt_budget,ideal_cycle,created_at) VALUES('=cmd','WO-2026-001','line1','COMPLETED',1,1,?)",(db.now(),))
        self.assertIn("'=cmd",api.export(24).body.decode())

    def test_audit_hash_chain_detects_tampering(self):
        factory.sales(dict(sales_id='SO-CHAIN',customer='Audit Corp',product_code='PROD_WATER_500',quantity=50,due_date='2027-01-01T00:00:00Z'),'planner')
        factory.plan('SO-CHAIN','planner')
        v1=api.audit_verify()
        self.assertTrue(v1['intact'])
        self.assertGreaterEqual(v1['total_records'],2)
        with db.transaction() as c:
            c.execute("UPDATE factory_audit SET actor='hacker' WHERE id=1")
        v2=api.audit_verify()
        self.assertFalse(v2['intact'])
        self.assertTrue(len(v2['broken_entries'])>=1)

    def test_aps_schedule_and_b2mml_export(self):
        s=api.schedule()
        self.assertEqual(s['work_center'],'PET_BOTTLING_LINE_01')
        self.assertEqual(len(s['schedule']),3)
        self.assertTrue(any(b['status']=='BLOCKED_INCOMPATIBLE_LINE' for b in s['schedule']))
        with db.transaction() as c:
            c.execute("INSERT INTO executions(execution_id,order_id,machine_id,status,attempt_budget,ideal_cycle,created_at,good,scrap,run_sec,planned_sec) VALUES('EX-B2MML','WO-2026-001','line1','COMPLETED',550,1.0,?,500,4,510,530)",(db.now(),))
        doc=api.b2mml('EX-B2MML')
        self.assertEqual(doc['B2MML_Version'],'ISA-95.00.02 / B2MML-V7.0')
        self.assertEqual(doc['ProductionPerformance_Upstream']['MaterialActual']['ProducedGood']['Quantity'],500)


if __name__=='__main__': unittest.main()
