"""Validated G3 API. Role/CSRF enforcement is installed by security middleware."""
import sqlite3
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict
import factory
import production as db
import security

router = APIRouter(prefix='/api/factory')
ID = dict(min_length=1,max_length=60,pattern=r'^[A-Za-z0-9_-]+$')
class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')
class Receipt(Strict):
    receipt_id: str = Field(**ID)
    lot_id: str = Field(**ID)
    item_code: str = Field(**ID)
    supplier: str = Field(min_length=2,max_length=120)
    quantity: float = Field(gt=0,le=10000000,allow_inf_nan=False)
class Quality(Strict):
    lot_id: str = Field(**ID)
    decision: Literal['HOLD','RELEASED','REJECTED']
    reason: str = Field(min_length=5,max_length=500)
    sample_size: int = Field(ge=0,le=1000000,strict=True)
    defects: int = Field(ge=0,le=1000000,strict=True)
class Sales(Strict):
    sales_id: str = Field(**ID)
    customer: str = Field(min_length=2,max_length=120)
    product_code: str = Field(**ID)
    quantity: int = Field(gt=0,le=1000000,strict=True)
    due_date: datetime
class Shift(Strict):
    shift_id: str = Field(**ID)
    name: str = Field(min_length=2,max_length=120)
    action: Literal['OPEN','CLOSE']
class Setup(Strict):
    product_code: str = Field(**ID)
    reason: str = Field(min_length=5,max_length=500)
    clean_verified: bool
    line_clearance: bool
class Maintenance(Strict):
    job_id: str = Field(**ID)
    station: Literal['INFEED','FILLING','CAPPING','QC','PACKING']
    action: Literal['OPEN','CLOSE']
    reason: str = Field(min_length=5,max_length=500)
class Shipment(Strict):
    shipment_id: str = Field(**ID)
    sales_id: str = Field(**ID)
    lot_id: str = Field(**ID)
    quantity: int = Field(gt=0,le=1000000,strict=True)

def invoke(fn,*args):
    try:
        return fn(*args)
    except (db.Conflict,sqlite3.IntegrityError) as exc:
        raise HTTPException(409,str(exc)) from exc

@router.get('/overview')
def overview():
    return {'lots':factory.lots(),'sales':db.rows('SELECT o.*,COALESCE((SELECT SUM(s.quantity) FROM shipments s WHERE s.sales_id=o.sales_id),0) AS shipped_quantity FROM customer_orders o ORDER BY created_at DESC'),
        'receipts':db.rows('SELECT * FROM receipts ORDER BY created_at DESC LIMIT 100'),
        'shipments':db.rows('SELECT * FROM shipments ORDER BY created_at DESC LIMIT 100'),
        'maintenance':db.rows('SELECT * FROM maintenance_jobs ORDER BY created_at DESC LIMIT 100'),
        'shifts':db.rows('SELECT * FROM shift_sessions ORDER BY started_at DESC LIMIT 30'),
        'changeovers':db.rows('SELECT * FROM changeovers ORDER BY id DESC LIMIT 30'),
        'quality':db.rows('SELECT * FROM quality_decisions ORDER BY id DESC LIMIT 100'),
        'audit':db.rows('SELECT * FROM factory_audit ORDER BY id DESC LIMIT 50'),
        'items':db.rows('SELECT item_code,item_name,item_type,unit FROM inventory'),
        'products':db.rows('SELECT product_code,product_name FROM products')}

@router.post('/receipts',status_code=201)
def receive(p: Receipt): return invoke(factory.receive,p.model_dump(),security.actor.get())
@router.post('/quality')
def quality(p: Quality): return invoke(factory.quality,p.model_dump(),security.actor.get())
@router.post('/sales',status_code=201)
def sales(p: Sales):
    if p.due_date.tzinfo is None:
        raise HTTPException(422,'Ngày giao phải có múi giờ.')
    return invoke(factory.sales,p.model_dump(mode='json'),security.actor.get())
@router.get('/sales/{sales_id}/mrp')
def mrp(sales_id: str): return invoke(factory.mrp,sales_id)
@router.post('/sales/{sales_id}/plan')
def plan(sales_id: str): return invoke(factory.plan,sales_id,security.actor.get())
@router.post('/shifts')
def shift(p: Shift): return invoke(factory.shift,p.model_dump(),security.actor.get())
@router.post('/setup')
def setup(p: Setup): return invoke(factory.setup,p.model_dump(),security.actor.get())
@router.post('/maintenance')
def maintenance(p: Maintenance): return invoke(factory.maintenance,p.model_dump(),security.actor.get())
@router.post('/shipments',status_code=201)
def ship(p: Shipment): return invoke(factory.ship,p.model_dump(),security.actor.get())
@router.get('/trace/{lot_id}')
def trace(lot_id: str): return invoke(factory.trace,lot_id)
