"""Failure injection for durable commands; no live DB or broker required."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'mes_erp'),str(ROOT/'simulator')]
import database
import production as db
import integration as bus
from process import Process
from common import wire

class DurableCommandTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        database.DB_PATH = str(Path(self.folder.name)/'test.db')
        database.init_database()
        bus.migrate()
        self.device = Process(Path(self.folder.name)/'device.json')
        self.p = db.reserve_dispatch('WO-2026-001',self.device.journal_epoch,'planner-test')

    def tearDown(self):
        self.folder.cleanup()

    def row(self):
        return db.rows('SELECT * FROM outbox')[0]

    def test_atomic_reservation_outbox_actor(self):
        self.assertEqual(self.row()['actor'],'planner-test')
        self.assertEqual(json.loads(self.row()['payload']),self.p)
        self.assertEqual(len(db.rows('SELECT * FROM reservations')),4)
        bus.migrate()
        self.assertEqual(len(db.rows('SELECT * FROM outbox')),1)

    def test_enqueue_failure_rolls_back_everything(self):
        # Undo fixture first, then fail at the transactional enqueue boundary.
        bus.accept_ack({**self.p,'status':'REJECTED','journal_epoch':self.device.journal_epoch})
        before = len(db.rows('SELECT * FROM commands'))
        with patch.object(bus,'enqueue',side_effect=RuntimeError('disk error')):
            with self.assertRaises(RuntimeError):
                db.reserve_dispatch('WO-2026-001',self.device.journal_epoch,'planner')
        self.assertEqual(len(db.rows('SELECT * FROM commands')),before)
        self.assertEqual(db.rows('SELECT * FROM reservations'),[])

    def test_retry_same_envelope_duplicate_safe_across_restart(self):
        messages = []
        stamp = time.time()
        bus.tick(lambda p: messages.append(p) or 0,True,stamp)
        first = self.device.command(messages[0],stamp)
        self.device.update(8)
        self.device.snapshot()
        restored = Process(self.device.checkpoint)
        count = restored.good_count
        bus.tick(lambda p: messages.append(p) or 0,True,stamp+2)
        self.assertEqual(messages[0],messages[1])
        self.assertEqual(restored.command(messages[1],stamp+2),first)
        self.assertEqual(restored.good_count,count)
        bus.accept_ack(first)
        bus.tick(lambda p: self.fail('already acknowledged'),True,stamp+3)
        self.assertEqual(self.row()['state'],'ACKNOWLEDGED')

    def test_expired_unsent_releases_and_recovers_crash_gap(self):
        with patch.object(db,'acknowledge',side_effect=RuntimeError('crash')):
            with self.assertRaises(RuntimeError):
                bus.tick(lambda p:0,False,self.p['expires_at']+1)
        self.assertTrue(db.rows('SELECT * FROM reservations'))
        bus.tick(lambda p:0,False,self.p['expires_at']+2)
        self.assertEqual(db.rows('SELECT * FROM reservations'),[])
        self.assertEqual(db.rows('SELECT * FROM commands')[0]['status'],'REJECTED')

    def test_attempted_unknown_retains_reservation(self):
        bus.tick(lambda p:4,True)
        bus.tick(lambda p:0,True,self.p['expires_at']+1)
        self.assertEqual(self.row()['state'],'UNKNOWN')
        self.assertTrue(db.rows('SELECT * FROM reservations'))
        self.assertEqual(db.rows('SELECT * FROM commands')[0]['status'],'PENDING')

    def test_epoch_mismatch_does_not_release(self):
        bus.accept_ack({**self.p,'journal_epoch':'lost-journal','status':'REJECTED'})
        self.assertEqual(self.row()['state'],'UNKNOWN')
        self.assertTrue(db.rows('SELECT * FROM reservations'))
        with self.assertRaises(db.Conflict):
            bus.request_reconciliation(self.p['command_id'],{'journal_epoch':'new'},'admin')

    def test_negative_evidence_requires_expiry_and_matching_request(self):
        request = bus.request_reconciliation(self.p['command_id'],self.device.snapshot(),'admin')
        reply = {**request,'journal_epoch':self.device.journal_epoch,'absent':True}
        bus.reconcile(reply)
        self.assertTrue(db.rows('SELECT * FROM reservations'))
        with patch.object(bus.time,'time',return_value=self.p['expires_at']+3):
            request = bus.request_reconciliation(self.p['command_id'],self.device.snapshot(),'admin')
            bus.reconcile({**request,'request_id':'wrong','journal_epoch':self.device.journal_epoch,'absent':True})
            self.assertTrue(db.rows('SELECT * FROM reservations'))
            bus.reconcile({**request,'journal_epoch':self.device.journal_epoch,'absent':True})
        self.assertEqual(db.rows('SELECT * FROM reservations'),[])
        self.assertEqual(db.rows('SELECT * FROM commands')[0]['reason'],'RECONCILED_NOT_EXECUTED')

    def test_positive_evidence_survives_crash_before_apply(self):
        result = self.device.command(self.p,time.time())
        query = bus.request_reconciliation(self.p['command_id'],self.device.snapshot(),'admin')
        with patch.object(bus,'accept_ack',side_effect=RuntimeError('crash')):
            with self.assertRaises(RuntimeError):
                bus.reconcile({**query,'journal_epoch':self.device.journal_epoch,'result':result})
        bus.recover_reconciliation()
        self.assertEqual(db.rows('SELECT * FROM commands')[0]['status'],'ACKNOWLEDGED')

    def test_delayed_start_cannot_override_later_estop(self):
        self.device.command(self.p,time.time())
        stop = {**self.p,'command_id':'stop','command':'E_STOP','command_sequence':3}
        self.assertEqual(self.device.command(stop,time.time())['status'],'ACKNOWLEDGED')
        late = {**self.p,'command_id':'late','command':'RESET','command_sequence':2}
        result = self.device.command(late,time.time())
        self.assertEqual(result['reason'],'STALE_COMMAND_SEQUENCE')
        self.assertTrue(self.device.emergency_stop)

    def test_signature_tamper_topic_and_missing(self):
        key = Path(self.folder.name)/'key'
        key.write_text('a'*64)
        with patch.dict(os.environ,{'MQTT_SIGNING_KEY_FILE':str(key)}):
            signed = wire.sign(self.p,'line/control')
            self.assertTrue(wire.verify(signed,'line/control'))
            self.assertFalse(wire.verify(signed,'other/control'))
            self.assertFalse(wire.verify({**signed,'command':'RESET'},'line/control'))
            self.assertFalse(wire.verify(self.p,'line/control'))

    def test_inbox_and_stock_commit_once(self):
        self.device.command(self.p,time.time())
        self.device.update(600)
        snapshot = self.device.snapshot()
        self.assertEqual(snapshot['state'],'COMPLETED')
        for _ in range(5):
            db.ingest(snapshot)
        self.assertEqual(len(db.rows('SELECT * FROM inbox_snapshots')),1)
        self.assertEqual(len(db.rows("SELECT * FROM stock_movements WHERE kind!='OPENING_UNVERIFIED'")),5)

    def test_invalid_completion_does_not_commit_inbox(self):
        self.device.command(self.p,time.time())
        snapshot = {**self.device.snapshot(),'state':'COMPLETED'}
        with self.assertRaises(db.Conflict):
            db.ingest(snapshot)
        self.assertEqual(db.rows('SELECT * FROM inbox_snapshots'),[])

if __name__ == '__main__':
    unittest.main(verbosity=2)
