"""API boundary regression tests using fake transports and a temporary database."""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
import database
from models import ControlCommand,ProductionOrder,WhatIfRequest
from fastapi import HTTPException
from pydantic import ValidationError


class ApiGuardTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        database.DB_PATH = str(Path(self.folder.name)/'api.db')
        database.init_database()
        app.integration.migrate()
        app.current_state['journal_epoch'] = 'test-epoch'
        self.original = app.mqtt_client
        app.mqtt_client = SimpleNamespace(is_connected=lambda:True,publish=lambda *a,**k:SimpleNamespace(rc=4))
        app.health['last_status'] = time.time()

    def tearDown(self):
        app.mqtt_client = self.original
        self.folder.cleanup()

    def test_disconnected_publish_never_claims_success(self):
        result = app.send_control_command(ControlCommand(command='START'))
        self.assertEqual(result['status'],'PENDING')
        self.assertEqual(app.commands()[0]['delivery_state'],'QUEUED')
        self.assertEqual(app.commands()[0]['status'],'PENDING')

    def test_stale_source_no_command_enqueued(self):
        app.health['last_status'] = time.time()-6
        with self.assertRaises(HTTPException):
            app.send_control_command(ControlCommand(command='START'))
        self.assertEqual(app.commands(),[])

    def test_input_validation(self):
        with self.assertRaises(ValidationError):
            ControlCommand(command='ARBITRARY')
        with self.assertRaises(ValidationError):
            ProductionOrder(order_id='<script>',product_code='PROD_WATER_500',target_quantity=-1,
                            created_at='2026-10-14T00:00:00Z',due_date='2026-10-15T00:00:00Z')

    def test_unknown_sku_rejected(self):
        with self.assertRaises(HTTPException):
            app.create_order(ProductionOrder(order_id='BAD',product_code='UNKNOWN',target_quantity=1,
                created_at='2026-10-14T00:00:00Z',due_date='2026-10-15T00:00:00Z'))

    def test_whatif_infeasible_not_fake_speed(self):
        result = app.whatif(WhatIfRequest(target_quantity=500,planned_speed_bpm=60,simulated_downtime_minutes=15))
        self.assertFalse(result.feasible)
        self.assertIsNone(result.required_speed_to_recover_bpm)

    def test_inventory_availability_excludes_quality_hold(self):
        row = next(i for i in app.inventory() if i['item_code']=='RM_CAP_28MM')
        self.assertGreater(row['quantity'],0)
        self.assertEqual(row['held_quantity'],row['quantity'])
        self.assertEqual(row['available_quantity'],0)
        import factory
        factory.quality(dict(lot_id='OPENING-RM_CAP_28MM',decision='RELEASED',reason='Verified opening stock',sample_size=1,defects=0),'quality')
        row = next(i for i in app.inventory() if i['item_code']=='RM_CAP_28MM')
        self.assertEqual(row['available_quantity'],row['quantity'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
