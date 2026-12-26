"""
Pre-configures FUXA SCADA (:1881) with the PET Bottling Line 1 HMI View,
MQTT Unified Namespace tags (with JSON options.subs extraction), OPC UA PLC gateway,
and real-time process trend chart.
Styled in ISA-101 Industrial White / Signal Orange / Matte Black palette.

Supports both:
  1. Offline SQLite seeding (fuxa/data/project.fuxap.db) before container startup.
  2. Live REST API push (POST http://localhost:1881/api/project) when FUXA is running.
Uses 100% Python standard library (zero external pip dependencies).
"""

import argparse
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

FUXA_URL = os.getenv("FUXA_URL", "http://localhost:1881")
UNS_BASE = os.getenv("UNS_TOPIC", "enterprise/plant1/area1/line1/machine1")
DEFAULT_DB = Path(__file__).resolve().parent / "data" / "project.fuxap.db"

DEV_ID = "dev_uns_line1"
DEV_NAME = "UNS_Mosquitto_Broker"
OPC_ID = "dev_opcua_line1"
OPC_NAME = "OPCUA_Line1_PLC"
VIEW_ID = "v_pet_line1_scada"
CHART_ID = "chart_line1_process"


def _mqtt_json_tag(tag_id: str, name: str, subtopic: str, field: str, daq: bool = True) -> dict:
    topic = f"{UNS_BASE}/{subtopic}"
    return {
        "id": tag_id,
        "name": name,
        "type": "json",
        "address": topic,
        "memaddress": field,
        "options": {"subs": [field]},
        "daq": {"enabled": daq, "changed": True, "interval": 5, "restored": False},
        "init": "",
        "sysType": 0,
    }


def _val_item(item_id: str, tag_id: str, tag_name: str, unit: str = "", digits: int | None = None) -> dict:
    ranges = []
    if unit or digits is not None:
        r = {"type": "unit", "min": 0, "max": 1000000, "text": unit}
        if digits is not None:
            r["fractionDigits"] = digits
        ranges.append(r)
    return {
        "id": item_id,
        "type": "svg-ext-value",
        "name": tag_name,
        "label": "Value",
        "property": {
            "events": [],
            "actions": [],
            "variable": tag_name,
            "variableId": tag_id,
            "variableSrc": DEV_NAME,
            "alarmId": "",
            "alarmSrc": "",
            "alarm": "",
            "alarmColor": "",
            "ranges": ranges,
        },
    }


def build_svg() -> str:
    stations = [
        (356, "TRẠM 01 · CẤP PHÔI", "Mâm xoay cấp chai", "Cấp chai &amp; Đệm B1 →"),
        (534, "TRẠM 02 · CHIẾT RÓT", "Cụm chiết định lượng", "Chiết 500ml &amp; Đệm B2 →"),
        (712, "TRẠM 03 · ĐÓNG NẮP", "Tháp siết nắp tự động", "Siết 1.80 N·m &amp; Đệm B3 →"),
        (890, "TRẠM 04 · KIỂM TRA CL", "Đo kiểm &amp; loại phế phẩm", "Thống kê CL &amp; Đệm B4 →"),
        (1068, "TRẠM 05 · ĐÓNG THÙNG", "Tay gắp đóng thùng", "Xếp kiện thành phẩm"),
    ]
    st_svg = []
    for idx, (x, title, sub1, sub2) in enumerate(stations):
        if idx < 4:
            cx = x + 156
            st_svg.append(
                f'<line x1="{cx}" y1="244" x2="{cx+22}" y2="244" stroke="#111111" stroke-width="3"/>'
                f'<polygon points="{cx+17},239 {cx+25},244 {cx+17},249" fill="#ea580c"/>'
            )
        st_svg.append(
            f'<rect x="{x}" y="172" width="156" height="146" rx="2" fill="#ffffff" stroke="#111111" stroke-width="1.5"/>'
            f'<rect x="{x}" y="172" width="156" height="28" fill="#111111"/>'
            f'<text x="{x+78}" y="190" text-anchor="middle" font-family="monospace, sans-serif" font-size="11.5" font-weight="bold" fill="#ffffff">{title}</text>'
            f'<text x="{x+78}" y="230" text-anchor="middle" font-family="sans-serif" font-size="12" font-weight="bold" fill="#111111">{sub1}</text>'
            f'<line x1="{x+16}" y1="250" x2="{x+140}" y2="250" stroke="#d8d8d2" stroke-width="1"/>'
            f'<text x="{x+78}" y="276" text-anchor="middle" font-family="monospace, sans-serif" font-size="10.5" fill="#ea580c">{sub2}</text>'
            f'<rect x="{x+24}" y="294" width="108" height="8" fill="#f3f3f0" stroke="#111111" stroke-width="1"/>'
        )

    svg = f"""<svg width="1280" height="800" viewBox="0 0 1280 800" xmlns="http://www.w3.org/2000/svg" xmlns:svg="http://www.w3.org/2000/svg" xmlns:xhtml="http://www.w3.org/1999/xhtml">
 <g>
  <title>PET Bottling Line 1 SCADA HMI</title>
  <rect x="0" y="0" width="1280" height="800" fill="#f3f3f0"/>

  <!-- TOP HEADER BAR (MATTE BLACK + SIGNAL ORANGE) -->
  <rect x="20" y="16" width="1240" height="76" rx="2" fill="#111111" stroke="#111111" stroke-width="1.5"/>
  <rect x="20" y="16" width="6" height="76" fill="#ea580c"/>
  <text x="42" y="46" font-family="sans-serif" font-size="18" font-weight="bold" fill="#ffffff">BẢNG GIÁM SÁT TRỰC TIẾP — DÂY CHUYỀN CHIẾT RÓT CHAI PET 01</text>
  <text x="42" y="69" font-family="monospace, sans-serif" font-size="11.5" fill="#a3a39e">TẦNG GIÁM SÁT TRẠM · TRỤC TRUYỀN THÔNG SỰ KIỆN (:1883) &amp; MÁY CHỦ THIẾT BỊ (:4841)</text>

  <!-- Header Active Order -->
  <rect x="616" y="25" width="150" height="58" rx="2" fill="#1c1c1c" stroke="#333333" stroke-width="1"/>
  <text x="628" y="42" font-family="monospace, sans-serif" font-size="9.5" font-weight="bold" fill="#a3a39e">MÃ LỆNH SẢN XUẤT</text>
  <g id="VAL_order_id" type="svg-ext-value">
   <text id="VAL_order_id_t" x="628" y="68" font-family="monospace, sans-serif" font-size="15" font-weight="bold" fill="#ea580c">CHƯA NẠP</text>
  </g>

  <!-- Header Product SKU -->
  <rect x="776" y="25" width="174" height="58" rx="2" fill="#1c1c1c" stroke="#333333" stroke-width="1"/>
  <text x="788" y="42" font-family="monospace, sans-serif" font-size="9.5" font-weight="bold" fill="#a3a39e">MÃ MẶT HÀNG</text>
  <g id="VAL_product_code" type="svg-ext-value">
   <text id="VAL_product_code_t" x="788" y="68" font-family="monospace, sans-serif" font-size="14" font-weight="bold" fill="#ffffff">SẴN SÀNG</text>
  </g>

  <!-- Header PLC & PackML State -->
  <rect x="960" y="25" width="164" height="58" rx="2" fill="#1c1c1c" stroke="#333333" stroke-width="1"/>
  <text x="972" y="42" font-family="monospace, sans-serif" font-size="9.5" font-weight="bold" fill="#a3a39e">TRẠNG THÁI MÁY</text>
  <g id="VAL_status" type="svg-ext-value">
   <text id="VAL_status_t" x="972" y="68" font-family="monospace, sans-serif" font-size="14" font-weight="bold" fill="#ffffff">CHỜ LỆNH</text>
  </g>
  <g id="VAL_packml" type="svg-ext-value">
   <text id="VAL_packml_t" x="1112" y="42" text-anchor="end" font-family="monospace, sans-serif" font-size="10.5" font-weight="bold" fill="#ea580c">CHỜ</text>
  </g>

  <!-- Header Andon Semaphores -->
  <rect x="1134" y="25" width="114" height="58" rx="2" fill="#1c1c1c" stroke="#333333" stroke-width="1"/>
  <text x="1153" y="41" text-anchor="middle" font-family="monospace, sans-serif" font-size="9" fill="#a3a39e">CHẠY</text>
  <text x="1191" y="41" text-anchor="middle" font-family="monospace, sans-serif" font-size="9" fill="#a3a39e">CHỜ</text>
  <text x="1229" y="41" text-anchor="middle" font-family="monospace, sans-serif" font-size="9" fill="#a3a39e">LỖI</text>
  <g id="GSE_run" type="svg-ext-gauge_semaphore">
   <ellipse id="GSE_run_c" cx="1153" cy="63" rx="9.5" ry="9.5" fill="#333333" stroke="#666666" stroke-width="1.5"/>
  </g>
  <g id="GSE_wait" type="svg-ext-gauge_semaphore">
   <ellipse id="GSE_wait_c" cx="1191" cy="63" rx="9.5" ry="9.5" fill="#ea580c" stroke="#666666" stroke-width="1.5"/>
  </g>
  <g id="GSE_fault" type="svg-ext-gauge_semaphore">
   <ellipse id="GSE_fault_c" cx="1229" cy="63" rx="9.5" ry="9.5" fill="#333333" stroke="#666666" stroke-width="1.5"/>
  </g>

  <!-- MIDDLE LEFT: DOSING BUFFER TANK TK-101 -->
  <rect x="20" y="108" width="300" height="360" rx="2" fill="#ffffff" stroke="#d8d8d2" stroke-width="1.5"/>
  <rect x="20" y="108" width="300" height="3" fill="#111111"/>
  <rect x="38" y="125" width="8" height="8" fill="#ea580c"/>
  <text x="54" y="134" font-family="sans-serif" font-size="13" font-weight="bold" fill="#111111">BỒN ĐỆM CHIẾT RÓT TK-101 (1000L)</text>
  <text x="38" y="152" font-family="monospace, sans-serif" font-size="10.5" fill="#6e6e68">Inox 316L · Đường ống cấp dịch sang ST-02</text>

  <!-- Process Pipe from TK-101 to Station 2 Filling -->
  <path d="M 100 398 L 100 432 L 612 432 L 612 318" fill="none" stroke="#111111" stroke-width="4" stroke-linejoin="round"/>
  <polygon points="606,326 612,316 618,326" fill="#ea580c"/>

  <!-- Tank Vessel Shell -->
  <rect x="46" y="176" width="108" height="222" rx="6" fill="#f8f8f6" stroke="#111111" stroke-width="2"/>
  <text x="38" y="198" text-anchor="end" font-family="monospace, sans-serif" font-size="10" fill="#52524e">100</text>
  <text x="38" y="288" text-anchor="end" font-family="monospace, sans-serif" font-size="10" fill="#52524e">50</text>
  <text x="38" y="382" text-anchor="end" font-family="monospace, sans-serif" font-size="10" fill="#52524e">0</text>

  <!-- FUXA Tank Level Progress Bar -->
  <g id="GXP_tank_level" type="svg-ext-gauge_progress">
   <rect id="A-GXP_tank_level" x="68" y="194" width="64" height="186" fill="#e5e5e0"/>
   <rect id="B-GXP_tank_level" x="68" y="232" width="64" height="148" fill="#ea580c"/>
   <foreignObject id="H-GXP_tank_level" x="68" y="194" width="64" height="186"/>
  </g>

  <!-- Tank Sensor Readout Boxes -->
  <rect x="168" y="176" width="136" height="66" rx="2" fill="#f8f8f6" stroke="#d8d8d2" stroke-width="1"/>
  <rect x="168" y="176" width="3" height="66" fill="#ea580c"/>
  <text x="180" y="195" font-family="monospace, sans-serif" font-size="10" font-weight="bold" fill="#6e6e68">MỰC BỒN (%)</text>
  <g id="VAL_tank_level" type="svg-ext-value">
   <text id="VAL_tank_level_t" x="180" y="226" font-family="monospace, sans-serif" font-size="20" font-weight="bold" fill="#111111">85.0 %</text>
  </g>

  <rect x="168" y="254" width="136" height="66" rx="2" fill="#f8f8f6" stroke="#d8d8d2" stroke-width="1"/>
  <rect x="168" y="254" width="3" height="66" fill="#111111"/>
  <text x="180" y="273" font-family="monospace, sans-serif" font-size="10" font-weight="bold" fill="#6e6e68">NHIỆT ĐỘ DỊCH</text>
  <g id="VAL_temperature" type="svg-ext-value">
   <text id="VAL_temperature_t" x="180" y="304" font-family="monospace, sans-serif" font-size="20" font-weight="bold" fill="#111111">24.0 °C</text>
  </g>

  <rect x="168" y="332" width="136" height="66" rx="2" fill="#f8f8f6" stroke="#d8d8d2" stroke-width="1"/>
  <rect x="168" y="332" width="3" height="66" fill="#111111"/>
  <text x="180" y="351" font-family="monospace, sans-serif" font-size="10" font-weight="bold" fill="#6e6e68">ÁP SUẤT BƠM</text>
  <g id="VAL_pressure" type="svg-ext-value">
   <text id="VAL_pressure_t" x="180" y="382" font-family="monospace, sans-serif" font-size="20" font-weight="bold" fill="#111111">2.00 bar</text>
  </g>

  <text x="168" y="448" font-family="monospace, sans-serif" font-size="10.5" font-weight="bold" fill="#ea580c">TUYẾN CẤP DỊCH → TRẠM 02</text>

  <!-- MIDDLE RIGHT: 5-STATION PACKAGING LINE -->
  <rect x="336" y="108" width="924" height="360" rx="2" fill="#ffffff" stroke="#d8d8d2" stroke-width="1.5"/>
  <rect x="336" y="108" width="924" height="3" fill="#111111"/>
  <rect x="356" y="125" width="8" height="8" fill="#ea580c"/>
  <text x="372" y="134" font-family="sans-serif" font-size="13" font-weight="bold" fill="#111111">SƠ ĐỒ DÂY CHUYỀN 5 TRẠM NỐI TIẾP</text>
  <text x="356" y="152" font-family="monospace, sans-serif" font-size="10.5" fill="#6e6e68">Bảo toàn dòng chảy: Đã cấp vào = Đạt + Phế phẩm + Đang trên chuyền · 4 bộ đệm trung gian (8 chai/đệm)</text>

  {''.join(st_svg)}

  <!-- Drive & Line Telemetry Strip -->
  <rect x="356" y="348" width="868" height="100" rx="2" fill="#f8f8f6" stroke="#111111" stroke-width="1.2"/>
  <g id="MTR_main_drive" type="svg-ext-motor" fill="#d4d4ce" stroke="#111111">
   <ellipse id="cMTR_main_drive" cx="402" cy="398" rx="23" ry="23" stroke="#111111" stroke-width="2"/>
   <path id="sMTR_main_drive" d="M394,382 L417,398 L394,414 Z" fill="#111111"/>
  </g>
  <text x="442" y="376" font-family="monospace, sans-serif" font-size="10" font-weight="bold" fill="#6e6e68">TỐC ĐỘ BĂNG TẢI CHÍNH</text>
  <g id="VAL_motor_speed" type="svg-ext-value">
   <text id="VAL_motor_speed_t" x="442" y="414" font-family="monospace, sans-serif" font-size="24" font-weight="bold" fill="#ea580c">0 v/p</text>
  </g>

  <line x1="628" y1="364" x2="628" y2="432" stroke="#d8d8d2" stroke-width="1.5"/>
  <text x="648" y="376" font-family="monospace, sans-serif" font-size="10" font-weight="bold" fill="#6e6e68">ĐỘ RUNG Ổ TRỤC</text>
  <g id="VAL_vibration" type="svg-ext-value">
   <text id="VAL_vibration_t" x="648" y="414" font-family="monospace, sans-serif" font-size="22" font-weight="bold" fill="#111111">0.10 mm/s</text>
  </g>

  <line x1="836" y1="364" x2="836" y2="432" stroke="#d8d8d2" stroke-width="1.5"/>
  <text x="856" y="376" font-family="monospace, sans-serif" font-size="10" font-weight="bold" fill="#6e6e68">CÔNG SUẤT TIÊU THỤ</text>
  <g id="VAL_energy_kw" type="svg-ext-value">
   <text id="VAL_energy_kw_t" x="856" y="414" font-family="monospace, sans-serif" font-size="22" font-weight="bold" fill="#111111">0.50 kW</text>
  </g>

  <line x1="1036" y1="364" x2="1036" y2="432" stroke="#d8d8d2" stroke-width="1.5"/>
  <text x="1056" y="376" font-family="monospace, sans-serif" font-size="10" font-weight="bold" fill="#6e6e68">CHAI ĐANG TRÊN CHUYỀN</text>
  <g id="VAL_wip_count" type="svg-ext-value">
   <text id="VAL_wip_count_t" x="1056" y="414" font-family="monospace, sans-serif" font-size="22" font-weight="bold" fill="#ea580c">0 chai</text>
  </g>

  <!-- BOTTOM LEFT: PRODUCTION EXECUTION COUNTERS -->
  <rect x="20" y="484" width="500" height="296" rx="2" fill="#ffffff" stroke="#d8d8d2" stroke-width="1.5"/>
  <rect x="20" y="484" width="500" height="3" fill="#111111"/>
  <rect x="38" y="501" width="8" height="8" fill="#ea580c"/>
  <text x="54" y="510" font-family="sans-serif" font-size="13" font-weight="bold" fill="#111111">BỘ ĐẾM SẢN LƯỢNG &amp; MÃ SỰ CỐ</text>
  <text x="38" y="528" font-family="monospace, sans-serif" font-size="10.5" fill="#6e6e68">Đồng bộ trực tiếp lên hệ thống Điều hành Sản xuất &amp; CSDL Lịch sử</text>

  <rect x="38" y="546" width="222" height="102" rx="2" fill="#111111" stroke="#111111" stroke-width="1.2"/>
  <text x="54" y="570" font-family="monospace, sans-serif" font-size="10.5" font-weight="bold" fill="#a3a39e">SẢN PHẨM ĐẠT</text>
  <g id="VAL_good_count" type="svg-ext-value">
   <text id="VAL_good_count_t" x="54" y="622" font-family="monospace, sans-serif" font-size="30" font-weight="bold" fill="#ffffff">0 chai</text>
  </g>

  <rect x="278" y="546" width="224" height="102" rx="2" fill="#fff7ed" stroke="#ea580c" stroke-width="1.5"/>
  <text x="294" y="570" font-family="monospace, sans-serif" font-size="10.5" font-weight="bold" fill="#9a3412">PHẾ PHẨM LOẠI BỎ</text>
  <g id="VAL_scrap_count" type="svg-ext-value">
   <text id="VAL_scrap_count_t" x="294" y="622" font-family="monospace, sans-serif" font-size="30" font-weight="bold" fill="#ea580c">0 chai</text>
  </g>

  <rect x="38" y="664" width="222" height="98" rx="2" fill="#f8f8f6" stroke="#111111" stroke-width="1.2"/>
  <text x="54" y="688" font-family="monospace, sans-serif" font-size="10.5" font-weight="bold" fill="#6e6e68">MỤC TIÊU KẾ HOẠCH</text>
  <g id="VAL_target_qty" type="svg-ext-value">
   <text id="VAL_target_qty_t" x="54" y="736" font-family="monospace, sans-serif" font-size="28" font-weight="bold" fill="#111111">0 chai</text>
  </g>

  <rect x="278" y="664" width="224" height="98" rx="2" fill="#f8f8f6" stroke="#d8d8d2" stroke-width="1.2"/>
  <text x="294" y="688" font-family="monospace, sans-serif" font-size="10.5" font-weight="bold" fill="#6e6e68">MÃ SỰ CỐ THIẾT BỊ</text>
  <g id="VAL_fault_code" type="svg-ext-value">
   <text id="VAL_fault_code_t" x="294" y="736" font-family="monospace, sans-serif" font-size="28" font-weight="bold" fill="#ea580c">0</text>
  </g>

  <!-- BOTTOM RIGHT: REAL-TIME SCADA PROCESS TREND -->
  <rect x="536" y="484" width="724" height="296" rx="2" fill="#ffffff" stroke="#d8d8d2" stroke-width="1.5"/>
  <rect x="536" y="484" width="724" height="3" fill="#111111"/>
  <rect x="556" y="501" width="8" height="8" fill="#ea580c"/>
  <text x="572" y="510" font-family="sans-serif" font-size="13" font-weight="bold" fill="#111111">ĐỒ THỊ TÍN HIỆU THỜI GIAN THỰC (TỐC ĐỘ · NHIỆT ĐỘ · MỰC BỒN)</text>
  <g id="HXC_line1_trend" type="svg-ext-html_chart" fill="#ffffff" font-size="13" font-family="sans-serif">
   <rect x="554" y="528" width="688" height="234" rx="2" fill="#fafaf8" stroke="#d8d8d2" stroke-width="1"/>
   <foreignObject id="H-HXC_line1_trend" x="558" y="532" width="680" height="226">
    <xhtml:div id="D-HXC_line1_trend" style="width: 100%; height: 100%;"></xhtml:div>
   </foreignObject>
  </g>
 </g>
</svg>"""
    ET.fromstring(svg)
    return svg


def build_project() -> dict:
    tags = {
        "tag_status": _mqtt_json_tag("tag_status", "Status", "status", "state", daq=False),
        "tag_packml": _mqtt_json_tag("tag_packml", "PackMLState", "status", "packml_state", daq=False),
        "tag_state_code": _mqtt_json_tag("tag_state_code", "StateCode", "status", "state_code"),
        "tag_order_id": _mqtt_json_tag("tag_order_id", "OrderID", "status", "order_id", daq=False),
        "tag_product_code": _mqtt_json_tag("tag_product_code", "ProductCode", "status", "product_code", daq=False),
        "tag_wip_count": _mqtt_json_tag("tag_wip_count", "WIPCount", "status", "wip_count"),
        "tag_target_qty": _mqtt_json_tag("tag_target_qty", "TargetQuantity", "status", "target_quantity", daq=False),
        "tag_fault_code": _mqtt_json_tag("tag_fault_code", "FaultCode", "status", "fault_code"),
        "tag_good_count": _mqtt_json_tag("tag_good_count", "GoodCount", "production/count", "good_count"),
        "tag_scrap_count": _mqtt_json_tag("tag_scrap_count", "ScrapCount", "production/count", "scrap_count"),
        "tag_temperature": _mqtt_json_tag("tag_temperature", "Temperature", "telemetry", "temperature"),
        "tag_pressure": _mqtt_json_tag("tag_pressure", "Pressure", "telemetry", "pressure"),
        "tag_motor_speed": _mqtt_json_tag("tag_motor_speed", "MotorSpeed", "telemetry", "motor_speed"),
        "tag_tank_level": _mqtt_json_tag("tag_tank_level", "TankLevel", "telemetry", "tank_level"),
        "tag_vibration": _mqtt_json_tag("tag_vibration", "Vibration", "telemetry", "vibration"),
        "tag_energy_kw": _mqtt_json_tag("tag_energy_kw", "EnergyKW", "telemetry", "energy_kw"),
    }

    opc_tags = {
        f"opc_{name.lower()}": {
            "id": f"opc_{name.lower()}",
            "name": name,
            "type": dtype,
            "address": f"ns=2;i={node_idx}",
            "daq": {"enabled": False, "changed": True, "interval": 10},
        }
        for node_idx, (name, dtype) in enumerate(
            [
                ("Status", "String"),
                ("StatusCode", "Int32"),
                ("GoodCount", "Int32"),
                ("ScrapCount", "Int32"),
                ("Temperature", "Double"),
                ("Pressure", "Double"),
                ("MotorSpeed", "Double"),
                ("TankLevel", "Double"),
            ],
            start=2,
        )
    }

    items = {
        "VAL_order_id": _val_item("VAL_order_id", "tag_order_id", "OrderID"),
        "VAL_product_code": _val_item("VAL_product_code", "tag_product_code", "ProductCode"),
        "VAL_status": _val_item("VAL_status", "tag_status", "Status"),
        "VAL_packml": _val_item("VAL_packml", "tag_packml", "PackMLState"),
        "VAL_tank_level": _val_item("VAL_tank_level", "tag_tank_level", "TankLevel", "%", 1),
        "VAL_temperature": _val_item("VAL_temperature", "tag_temperature", "Temperature", "°C", 1),
        "VAL_pressure": _val_item("VAL_pressure", "tag_pressure", "Pressure", "bar", 2),
        "VAL_motor_speed": _val_item("VAL_motor_speed", "tag_motor_speed", "MotorSpeed", "v/p", 0),
        "VAL_vibration": _val_item("VAL_vibration", "tag_vibration", "Vibration", "mm/s", 2),
        "VAL_energy_kw": _val_item("VAL_energy_kw", "tag_energy_kw", "EnergyKW", "kW", 2),
        "VAL_wip_count": _val_item("VAL_wip_count", "tag_wip_count", "WIPCount", "chai", 0),
        "VAL_good_count": _val_item("VAL_good_count", "tag_good_count", "GoodCount", "chai", 0),
        "VAL_scrap_count": _val_item("VAL_scrap_count", "tag_scrap_count", "ScrapCount", "chai", 0),
        "VAL_target_qty": _val_item("VAL_target_qty", "tag_target_qty", "TargetQuantity", "chai", 0),
        "VAL_fault_code": _val_item("VAL_fault_code", "tag_fault_code", "FaultCode", "", 0),
        "GXP_tank_level": {
            "id": "GXP_tank_level",
            "type": "svg-ext-gauge_progress",
            "name": "TankLevelBar",
            "label": "HtmlProgress",
            "property": {
                "events": [],
                "variable": "TankLevel",
                "variableId": "tag_tank_level",
                "variableSrc": DEV_NAME,
                "alarmId": "",
                "alarmSrc": "",
                "alarm": "",
                "alarmColor": "",
                "ranges": [{"type": "minmax", "min": 0, "max": 100, "style": [True, True], "color": "#ea580c"}],
            },
        },
        "MTR_main_drive": {
            "id": "MTR_main_drive",
            "type": "svg-ext-motor",
            "name": "MainDriveMotor",
            "label": "Motor",
            "property": {
                "events": [],
                "variable": "MotorSpeed",
                "variableId": "tag_motor_speed",
                "variableSrc": DEV_NAME,
                "alarmId": "",
                "alarmSrc": "",
                "alarm": "",
                "alarmColor": "",
                "ranges": [
                    {"type": "range", "min": 0, "max": 0.5, "color": "#d4d4ce"},
                    {"type": "range", "min": 0.5, "max": 200, "color": "#ea580c"},
                ],
            },
        },
        "GSE_run": {
            "id": "GSE_run",
            "type": "svg-ext-gauge_semaphore",
            "name": "AndonRun",
            "label": "HtmlSemaphore",
            "property": {
                "events": [],
                "variable": "StateCode",
                "variableId": "tag_state_code",
                "variableSrc": DEV_NAME,
                "ranges": [
                    {"type": "range", "min": 2, "max": 2, "color": "#ffffff"},
                    {"type": "range", "min": 0, "max": 1, "color": "#333333"},
                    {"type": "range", "min": 3, "max": 7, "color": "#333333"},
                ],
            },
        },
        "GSE_wait": {
            "id": "GSE_wait",
            "type": "svg-ext-gauge_semaphore",
            "name": "AndonWait",
            "label": "HtmlSemaphore",
            "property": {
                "events": [],
                "variable": "StateCode",
                "variableId": "tag_state_code",
                "variableSrc": DEV_NAME,
                "ranges": [
                    {"type": "range", "min": 0, "max": 1, "color": "#ea580c"},
                    {"type": "range", "min": 3, "max": 4, "color": "#ea580c"},
                    {"type": "range", "min": 6, "max": 7, "color": "#ea580c"},
                    {"type": "range", "min": 2, "max": 2, "color": "#333333"},
                    {"type": "range", "min": 5, "max": 5, "color": "#333333"},
                ],
            },
        },
        "GSE_fault": {
            "id": "GSE_fault",
            "type": "svg-ext-gauge_semaphore",
            "name": "AndonFault",
            "label": "HtmlSemaphore",
            "property": {
                "events": [],
                "variable": "StateCode",
                "variableId": "tag_state_code",
                "variableSrc": DEV_NAME,
                "ranges": [
                    {"type": "range", "min": 5, "max": 5, "color": "#ea580c"},
                    {"type": "range", "min": 0, "max": 4, "color": "#333333"},
                    {"type": "range", "min": 6, "max": 7, "color": "#333333"},
                ],
            },
        },
        "HXC_line1_trend": {
            "id": "HXC_line1_trend",
            "type": "svg-ext-html_chart",
            "name": "PET Line 1 Process Trend",
            "label": "HtmlChart",
            "property": {"id": CHART_ID, "type": "realtime1"},
        },
    }

    view = {
        "id": VIEW_ID,
        "name": "Dây chuyền Chiết rót PET 01",
        "profile": {"width": 1280, "height": 800, "bkcolor": "#f3f3f0ff", "margin": 0},
        "items": items,
        "variables": {},
        "svgcontent": build_svg(),
    }

    layout = {
        "start": VIEW_ID,
        "navigation": {
            "mode": "push",
            "type": "block",
            "bkcolor": "#111111",
            "fgcolor": "#ffffff",
            "items": [{"icon": "precision_manufacturing", "view": VIEW_ID, "link": "", "text": "Dây chuyền PET 01"}],
        },
        "header": {"title": "Giám sát Trực tiếp — Dây chuyền PET 01", "bkcolor": "#111111", "fgcolor": "#ffffff"},
    }

    charts = [
        {
            "id": CHART_ID,
            "name": "Đồ thị thông số dây chuyền PET 01",
            "lines": [
                {"id": "tag_motor_speed", "name": "Tốc độ máy (v/p)", "device": DEV_NAME, "color": "#ea580c"},
                {"id": "tag_temperature", "name": "Nhiệt độ dịch (°C)", "device": DEV_NAME, "color": "#111111"},
                {"id": "tag_tank_level", "name": "Mực bồn chứa (%)", "device": DEV_NAME, "color": "#787872"},
            ],
        }
    ]

    return {
        "version": "1.01",
        "name": "SmartFactory_PET_Line1_SCADA",
        "server": {"id": "0", "name": "FUXA Server", "type": "FuxaServer", "property": {}, "polling": 1000},
        "devices": {
            DEV_ID: {
                "id": DEV_ID,
                "name": DEV_NAME,
                "enabled": True,
                "type": "MQTTclient",
                "polling": 500,
                "property": {"address": "mqtt://industrial_mosquitto:1883"},
                "tags": tags,
            },
            OPC_ID: {
                "id": OPC_ID,
                "name": OPC_NAME,
                "enabled": True,
                "type": "OPCUA",
                "polling": 1000,
                "property": {"address": "opc.tcp://industrial_simulator:4841/freeopcua/server/"},
                "tags": opc_tags,
            },
        },
        "hmi": {"views": [view], "layout": layout},
        "charts": charts,
    }


def seed_sqlite_db(db_path: Path, project: dict, force: bool = False) -> bool:
    """Writes the FUXA project directly into project.fuxap.db matching FUXA prjstorage.js schema."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        for table in (
            "general",
            "views",
            "devicesSecurity",
            "texts",
            "alarms",
            "recipes",
            "notifications",
            "scripts",
            "reports",
            "locations",
            "arMarkers",
        ):
            cur.execute(f"CREATE TABLE IF NOT EXISTS {table} (name TEXT PRIMARY KEY, value TEXT)")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS devices (name TEXT PRIMARY KEY, value TEXT, connection TEXT, cntid TEXT, cntpwd TEXT)"
        )

        if not force:
            existing = cur.execute("SELECT name FROM views WHERE name = ?", (VIEW_ID,)).fetchone()
            dev_row = cur.execute("SELECT value FROM devices WHERE name = ?", (DEV_ID,)).fetchone()
            if existing and dev_row and '"subs"' in (dev_row[0] or ""):
                return False

        cur.execute("DELETE FROM views")
        cur.execute("DELETE FROM devices")
        cur.execute("DELETE FROM general")

        cur.execute("INSERT OR REPLACE INTO general (name, value) VALUES (?, ?)", ("version", json.dumps(project["version"])))
        cur.execute("INSERT OR REPLACE INTO general (name, value) VALUES (?, ?)", ("layout", json.dumps(project["hmi"]["layout"])))
        cur.execute("INSERT OR REPLACE INTO general (name, value) VALUES (?, ?)", ("charts", json.dumps(project["charts"])))
        cur.execute("INSERT OR REPLACE INTO general (name, value) VALUES (?, ?)", ("ar", json.dumps({"enabled": False})))

        cur.execute(
            "INSERT OR REPLACE INTO devices (name, value) VALUES (?, ?)",
            ("server", json.dumps(project["server"])),
        )
        for dev_id, dev_val in project["devices"].items():
            cur.execute("INSERT OR REPLACE INTO devices (name, value) VALUES (?, ?)", (dev_id, json.dumps(dev_val)))

        for view in project["hmi"]["views"]:
            cur.execute("INSERT OR REPLACE INTO views (name, value) VALUES (?, ?)", (view["id"], json.dumps(view)))

        conn.commit()
        return True
    finally:
        conn.close()


def push_live_api(fuxa_url: str, project: dict, quiet: bool = False) -> bool:
    """Pushes the project to a running FUXA server via POST /api/project so drivers reload immediately."""
    req = urllib.request.Request(
        f"{fuxa_url.rstrip('/')}/api/project",
        data=json.dumps(project).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            if not quiet:
                print(f"[FUXA SETUP] Live API configured ({resp.status}) at {fuxa_url}")
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if not quiet:
            print(f"[FUXA SETUP] Live FUXA API not reachable ({exc}); offline DB seed remains active.")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Configure FUXA SCADA HMI for PET Bottling Line 1.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to project.fuxap.db")
    parser.add_argument("--url", default=FUXA_URL, help="FUXA base URL")
    parser.add_argument("--seed-only", action="store_true", help="Only seed project.fuxap.db offline")
    parser.add_argument("--force", action="store_true", help="Overwrite existing project.fuxap.db even if already seeded")
    parser.add_argument("--quiet", action="store_true", help="Suppress non-error output")
    args = parser.parse_args()

    project = build_project()
    db_path = Path(args.db)
    if args.seed_only or not db_path.exists() or args.force:
        changed = seed_sqlite_db(db_path, project, force=args.force)
        if not args.quiet:
            print(f"[FUXA SETUP] SQLite DB {'updated' if changed else 'already up-to-date'}: {db_path}")
        if args.seed_only:
            return 0
    else:
        seed_sqlite_db(db_path, project, force=False)

    push_live_api(args.url, project, quiet=args.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
