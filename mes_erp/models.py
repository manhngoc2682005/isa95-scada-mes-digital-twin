"""
Data Models for SCADA, MES, ERP and Digital Twin integration.
Simulation data contracts; not a certification of ISA-95 compliance.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Literal
from datetime import datetime

class ProductBOM(BaseModel):
    product_code: str
    product_name: str
    bottle_type: str
    target_volume_ml: float
    ideal_speed_bpm: float  # bottles per minute
    raw_liquid_ml_per_unit: float
    cap_units_per_unit: int = 1
    label_units_per_unit: int = 1

class InventoryItem(BaseModel):
    item_code: str
    item_name: str
    item_type: str  # RAW_MATERIAL, PACKAGING, FINISHED_GOOD
    quantity: float
    unit: str

class ProductionOrder(BaseModel):
    order_id: str = Field(min_length=1, max_length=64, pattern=r'^[A-Za-z0-9_-]+$')
    product_code: str = Field(min_length=1, max_length=64, pattern=r'^[A-Za-z0-9_-]+$')
    target_quantity: int = Field(gt=0, le=1000000)
    produced_quantity: int = 0
    scrap_quantity: int = 0
    status: Literal['PLANNED'] = "PLANNED"
    created_at: datetime
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    due_date: datetime

class ControlCommand(BaseModel):
    command: Literal['START','STOP','PAUSE','RESUME','RESET','E_STOP','INJECT_FAULT','CLEAR_FAULT','INJECT_STATION_FAULT','CLEAR_STATION_FAULT']
    type: Optional[Literal['BOTTLE_JAM','OVERHEAT','SENSOR_ERROR']] = None
    station: Optional[Literal['INFEED','FILLING','CAPPING','QC','PACKING']] = None

class OEEMetrics(BaseModel):
    timestamp: str
    availability: float  # 0.0 - 1.0 (or percentage 0-100)
    performance: float   # 0.0 - 1.0
    quality: float       # 0.0 - 1.0
    oee: float           # 0.0 - 1.0
    planned_time_sec: float
    operating_time_sec: float
    downtime_sec: float
    total_count: int
    good_count: int
    scrap_count: int

class DowntimeLog(BaseModel):
    id: Optional[int] = None
    order_id: str
    fault_code: int
    fault_reason: str
    start_time: str
    end_time: Optional[str] = None
    duration_sec: float = 0.0

class LotGenealogy(BaseModel):
    lot_id: str
    order_id: str
    product_code: str
    good_quantity: int
    scrap_quantity: int
    raw_material_used: Dict[str, float]
    start_time: str
    end_time: str
    avg_oee: float

class WhatIfRequest(BaseModel):
    target_quantity: int = Field(gt=0, le=1000000)
    planned_speed_bpm: float = Field(gt=0, le=120, allow_inf_nan=False)
    simulated_downtime_minutes: float = Field(ge=0, le=1440, allow_inf_nan=False)
    current_produced: int = Field(default=0, ge=0)
    max_speed_bpm: float = Field(default=60, gt=0, le=120, allow_inf_nan=False)

class WhatIfResponse(BaseModel):
    standard_duration_minutes: float
    delayed_duration_minutes: float
    estimated_delay_minutes: float
    required_speed_to_recover_bpm: Optional[float]
    feasible: bool = False
    recommendation: str
