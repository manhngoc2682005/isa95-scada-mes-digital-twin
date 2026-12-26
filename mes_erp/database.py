"""
Database persistence layer for MES and ERP systems.
Uses SQLite for zero-configuration, robust storage.
"""

import sqlite3
import os
import json
from datetime import datetime, timezone

DB_PATH = os.getenv("MES_DB_PATH", os.path.join(os.path.dirname(__file__), "industrial_mes_erp.db"))

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=15000")
    return conn

def init_database():
    conn = get_db()
    cur = conn.cursor()

    # 1. Product Master & BOM
    cur.execute("""
    CREATE TABLE IF NOT EXISTS products (
        product_code TEXT PRIMARY KEY,
        product_name TEXT NOT NULL,
        bottle_type TEXT NOT NULL,
        target_volume_ml REAL NOT NULL,
        ideal_speed_bpm REAL NOT NULL,
        raw_liquid_ml_per_unit REAL NOT NULL,
        cap_units_per_unit INTEGER DEFAULT 1,
        label_units_per_unit INTEGER DEFAULT 1
    );
    """)

    # 2. Inventory (Raw Materials & Finished Goods)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS inventory (
        item_code TEXT PRIMARY KEY,
        item_name TEXT NOT NULL,
        item_type TEXT NOT NULL,
        quantity REAL NOT NULL,
        unit TEXT NOT NULL
    );
    """)

    # 3. Production Orders (ERP Level 4)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS production_orders (
        order_id TEXT PRIMARY KEY,
        product_code TEXT NOT NULL,
        target_quantity INTEGER NOT NULL,
        produced_quantity INTEGER DEFAULT 0,
        scrap_quantity INTEGER DEFAULT 0,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        started_at TEXT,
        completed_at TEXT,
        due_date TEXT NOT NULL,
        FOREIGN KEY (product_code) REFERENCES products(product_code)
    );
    """)

    # 4. Downtime Logs (MES Level 3)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS downtime_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id TEXT,
        fault_code INTEGER NOT NULL,
        fault_reason TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT,
        duration_sec REAL DEFAULT 0.0
    );
    """)

    # 5. Lot Genealogy & Traceability (MES Level 3)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS lot_genealogy (
        lot_id TEXT PRIMARY KEY,
        order_id TEXT NOT NULL,
        product_code TEXT NOT NULL,
        good_quantity INTEGER NOT NULL,
        scrap_quantity INTEGER NOT NULL,
        raw_material_used TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        avg_oee REAL NOT NULL
    );
    """)

    # Seed initial data if table empty
    cur.execute("SELECT COUNT(*) FROM products")
    if cur.fetchone()[0] == 0:
        cur.executemany("""
        INSERT INTO products (product_code, product_name, bottle_type, target_volume_ml, ideal_speed_bpm, raw_liquid_ml_per_unit)
        VALUES (?, ?, ?, ?, ?, ?)
        """, [
            ("PROD_WATER_500", "Nước khoáng thiên nhiên 500ml", "PET 500ml", 500.0, 60.0, 505.0),
            ("PROD_ENERGY_330", "Nước tăng lực lon 330ml", "Can 330ml", 330.0, 80.0, 332.0),
            ("PROD_TEA_450", "Trà xanh đóng chai 450ml", "PET 450ml", 450.0, 55.0, 453.0)
        ])

    cur.execute("SELECT COUNT(*) FROM inventory")
    if cur.fetchone()[0] == 0:
        cur.executemany("""
        INSERT INTO inventory (item_code, item_name, item_type, quantity, unit)
        VALUES (?, ?, ?, ?, ?)
        """, [
            ("RM_WATER_BULK", "Nước tinh khiết bồn trung gian", "RAW_MATERIAL", 50000.0, "liters"),
            ("RM_PET_BOTTLE_500", "Vỏ chai PET 500ml", "PACKAGING", 10000.0, "pieces"),
            ("RM_CAP_28MM", "Nắp chai tiêu chuẩn 28mm", "PACKAGING", 12000.0, "pieces"),
            ("RM_LABEL_WATER", "Cuộn nhãn Nước khoáng 500ml", "PACKAGING", 8500.0, "labels"),
            ("FG_WATER_500", "Thành phẩm Nước khoáng 500ml", "FINISHED_GOOD", 1200.0, "bottles"),
            ("FG_ENERGY_330", "Thành phẩm Nước tăng lực 330ml", "FINISHED_GOOD", 850.0, "cans")
        ])

    cur.execute("SELECT COUNT(*) FROM production_orders")
    if cur.fetchone()[0] == 0:
        now_str = datetime.now(timezone.utc).isoformat()
        cur.executemany("""
        INSERT INTO production_orders (order_id, product_code, target_quantity, produced_quantity, scrap_quantity, status, created_at, due_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            ("WO-2026-001", "PROD_WATER_500", 500, 0, 0, "PLANNED", now_str, "2026-09-30 18:00:00"),
            ("WO-2026-002", "PROD_ENERGY_330", 800, 0, 0, "PLANNED", now_str, "2026-10-01 12:00:00"),
            ("WO-2026-003", "PROD_TEA_450", 400, 0, 0, "PLANNED", now_str, "2026-10-02 17:00:00")
        ])

    conn.commit()
    conn.close()
    from production import migrate
    migrate()
    from integration import migrate as migrate_integration
    migrate_integration()
    from factory import migrate as migrate_factory
    migrate_factory()
    from observability import migrate as migrate_observability
    migrate_observability()
    print("[DATABASE] SQLite database initialized successfully.")

if __name__ == "__main__":
    init_database()
