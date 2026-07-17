import csv
import io
import json
import math
import os
import random
import time
from datetime import datetime

import qrcode
from flask import Flask, Response, abort, jsonify, redirect, render_template_string, request, send_file, url_for

from blockchain import Blockchain
from qr_generator import build_demo_chain, get_lot_history

app = Flask(__name__)

DIFFICULTY = 3
CHAIN_FILE = "coffee_chain.json"

if os.path.exists(CHAIN_FILE):
    coffee_chain = Blockchain.load_from_file(CHAIN_FILE, difficulty=DIFFICULTY)
else:
    coffee_chain = build_demo_chain()
    coffee_chain.save_to_file(CHAIN_FILE)


# ---------------------------------------------------------------- domain data

STAGE_META = {
    "เกษตรกร": {"color": "green", "en": "Farm / Harvest"},
    "โรงแปรรูป": {"color": "blue", "en": "Processing Mill"},
    "ผู้ส่งออก": {"color": "orange", "en": "Exporter"},
    "ผู้จำหน่าย": {"color": "brown", "en": "Roaster / Retailer"},
}

# แหล่งปลูกอาราบิก้าภาคเหนือ (พิกัด/ความสูงเป็นค่าประมาณเพื่อการสาธิต)
GROWING_REGIONS = [
    {"label": "ดอยช้าง, เชียงราย", "farmer_name": "สหกรณ์ดอยช้าง", "gps": "19.7830,99.3630", "altitude": 1200},
    {"label": "ดอยตุง, เชียงราย", "farmer_name": "มูลนิธิแม่ฟ้าหลวง ดอยตุง", "gps": "20.2760,99.8330", "altitude": 1000},
    {"label": "ดอยแม่สลอง, เชียงราย", "farmer_name": "กลุ่มเกษตรกรดอยแม่สลอง", "gps": "20.1660,99.6720", "altitude": 1300},
    {"label": "แม่แจ่ม, เชียงใหม่", "farmer_name": "สหกรณ์แม่แจ่ม", "gps": "18.5432,98.5210", "altitude": 1100},
    {"label": "ขุนช่างเคี่ยน, เชียงใหม่", "farmer_name": "กลุ่มเกษตรกรขุนช่างเคี่ยน", "gps": "18.8720,98.9000", "altitude": 1400},
    {"label": "ปางขอน, เชียงราย", "farmer_name": "กลุ่มเกษตรกรปางขอน", "gps": "19.9105,99.2626", "altitude": 1200},
]

CERTIFICATIONS = ["GAP (มกษ.)", "Organic Thailand", "EU Organic", "Fair Trade", "Rainforest Alliance", "GI สิ่งบ่งชี้ทางภูมิศาสตร์"]

PORT_COORDS = {
    "Rotterdam, เนเธอร์แลนด์": (51.9244, 4.4777),
    "Hamburg, เยอรมนี": (53.5511, 9.9937),
    "Antwerp, เบลเยียม": (51.2194, 4.4025),
    "Kobe, ญี่ปุ่น": (34.6901, 135.1955),
    "Busan, เกาหลีใต้": (35.1796, 129.0756),
    "Los Angeles, สหรัฐฯ": (33.7405, -118.2668),
    "Singapore": (1.2644, 103.8200),
}

# ราคาฐานอ้างอิงจากแหล่งข่าว ณ ก.ค. 2026 — ใช้เป็นฐาน simulate (ไม่ใช่ live feed จริง)
MARKET_BASE = {
    "arabica_price": 3.31, "arabica_change_30d": 35.2,
    "arabica_range_low": 2.44, "arabica_range_high": 4.32, "arabica_date": "9 ก.ค. 2026",
    "arabica_source_url": "https://tradingeconomics.com/commodity/coffee", "arabica_source_name": "Trading Economics",
    "th_parchment_price": 163, "th_parchment_date": "มี.ค. 2025",
    "th_source_url": "https://www.dailynews.co.th/news/4509954/", "th_source_name": "เดลินิวส์",
    "th_specialty_examples": [
        {"name": "ดอยช้าง", "price": 300}, {"name": "แจ้ซ้อน", "price": 270}, {"name": "เทพเสด็จ", "price": 319},
    ],
}
MARKET_STATE = {"price": MARKET_BASE["arabica_price"], "last_tick": 0}


def tick_market():
    now = time.time()
    if now - MARKET_STATE["last_tick"] > 3:
        delta = random.uniform(-0.012, 0.012)
        new_price = MARKET_STATE["price"] * (1 + delta)
        MARKET_STATE["price"] = round(max(MARKET_BASE["arabica_range_low"], min(MARKET_BASE["arabica_range_high"], new_price)), 3)
        MARKET_STATE["last_tick"] = now
    return MARKET_STATE


def network_status():
    return [{"name": s, "color": m["color"], "latency_ms": random.randint(18, 95)} for s, m in STAGE_META.items()]


# ---------------------------------------------------------------- helpers

def next_lot_id(stage_prefix, stage_name):
    count = sum(1 for b in coffee_chain.chain if isinstance(b.data, dict) and b.data.get("stage") == stage_name)
    return f"{stage_prefix}-{datetime.now().year}-{count + 1:03d}"


def available_lots(stage_name):
    stage_lots = [b.data["lot_id"] for b in coffee_chain.chain if isinstance(b.data, dict) and b.data.get("stage") == stage_name]
    consumed = {b.data.get("source_lot") for b in coffee_chain.chain if isinstance(b.data, dict) and b.data.get("source_lot")}
    return [lot for lot in stage_lots if lot not in consumed]


def block_by_lot(lot_id):
    for b in coffee_chain.chain:
        if isinstance(b.data, dict) and b.data.get("lot_id") == lot_id:
            return b
    return None


def kpi_stats():
    farmer_blocks = [b for b in coffee_chain.chain if isinstance(b.data, dict) and b.data.get("stage") == "เกษตรกร"]
    mill_blocks = [b for b in coffee_chain.chain if isinstance(b.data, dict) and b.data.get("stage") == "โรงแปรรูป"]
    lot_blocks = [b for b in coffee_chain.chain if isinstance(b.data, dict) and "lot_id" in b.data]
    regions = {b.data.get("farmer_name") for b in farmer_blocks if b.data.get("farmer_name")}
    specialty = sum(1 for b in mill_blocks if isinstance(b.data.get("cupping_score"), (int, float)) and b.data["cupping_score"] >= 80)
    return {
        "lot_count": len(lot_blocks), "block_count": len(coffee_chain.chain), "region_count": len(regions),
        "total_harvest_kg": sum(b.data.get("weight_kg", 0) for b in farmer_blocks),
        "total_processed_kg": sum(b.data.get("output_weight_kg", 0) for b in mill_blocks),
        "specialty_lots": specialty,
    }


def region_volumes():
    """ผลผลิตรวมตามแหล่งปลูก สำหรับ bar chart"""
    volumes = {}
    for b in coffee_chain.chain:
        if isinstance(b.data, dict) and b.data.get("stage") == "เกษตรกร":
            name = b.data.get("farmer_name", "ไม่ระบุ")
            volumes[name] = volumes.get(name, 0) + b.data.get("weight_kg", 0)
    total = sum(volumes.values()) or 1
    items = sorted(volumes.items(), key=lambda kv: -kv[1])
    return [{"name": k, "kg": v, "pct": round(v * 100 / max(volumes.values() or [1]))} for k, v in items], total


def recent_activity(limit=6):
    blocks = [b for b in coffee_chain.chain if isinstance(b.data, dict) and "lot_id" in b.data]
    return list(reversed(blocks))[:limit]


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def parse_gps(gps_str):
    try:
        lat_s, lon_s = str(gps_str).split(",")
        lat, lon = float(lat_s), float(lon_s)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return lat, lon
    except (ValueError, AttributeError):
        return None


# ---------------------------------------------------------------- form specs + validation
# เกณฑ์อ้างอิง: SCA green coffee moisture 10-12%, specialty cupping >= 80,
# อัตราแปรรูปเชอร์รี่->สารกาแฟโดยทั่วไป ~12-25% ของน้ำหนักเชอร์รี่

FIELD_SPECS = {
    "mill": {
        "title": "โหนดโรงแปรรูป", "subtitle": "เลือก lot จากเกษตรกรที่ยังไม่ผ่านการแปรรูป แล้วบันทึกผลการแปรรูป",
        "stage_name": "โรงแปรรูป", "prefix": "MILL", "source_stage": "เกษตรกร",
        "fields": [
            {"name": "process_method", "label": "วิธีแปรรูป", "type": "select",
             "options": ["washed (สีเปียก)", "natural (ตากแห้งทั้งผล)", "honey (yellow)", "honey (red)", "honey (black)", "semi-washed"]},
            {"name": "moisture_percent", "label": "ความชื้นหลังตาก (%)", "type": "number", "step": "0.1",
             "hint": "มาตรฐาน SCA: 10–12% (เกิน 12% เสี่ยงเชื้อรา/คุณภาพตกใน 3 เดือน)", "min": 5, "max": 20},
            {"name": "output_weight_kg", "label": "น้ำหนักสารกาแฟที่ได้ (กก.)", "type": "number",
             "hint": "โดยทั่วไปได้ ~12–25% ของน้ำหนักเชอร์รี่ต้นทาง", "min": 1},
            {"name": "defect_count", "label": "จำนวน defect (ต่อ 350 กรัม)", "type": "number", "optional": True,
             "hint": "เกรด specialty: 0 primary defect และไม่เกิน 5 secondary", "min": 0, "max": 500},
            {"name": "cupping_score", "label": "คะแนน cupping (ถ้ามีการชิมประเมิน)", "type": "number", "step": "0.25", "optional": True,
             "hint": "มาตรฐาน SCA: 80 คะแนนขึ้นไป = Specialty Grade", "min": 50, "max": 100},
        ],
    },
    "exporter": {
        "title": "โหนดผู้ส่งออก", "subtitle": "เลือก lot จากโรงแปรรูปที่ยังไม่ถูกส่งออก แล้วบันทึกข้อมูลการส่งออก",
        "stage_name": "ผู้ส่งออก", "prefix": "EXPORT", "source_stage": "โรงแปรรูป",
        "fields": [
            {"name": "container_no", "label": "เลข container", "type": "text",
             "hint": "รูปแบบมาตรฐาน ISO 6346: อักษร 4 ตัว + เลข 7 หลัก เช่น TCLU1234567"},
            {"name": "ship_date", "label": "วันที่ส่งออก", "type": "date"},
            {"name": "destination_port", "label": "ท่าเรือปลายทาง", "type": "select_other", "options": list(PORT_COORDS.keys())},
            {"name": "export_certs", "label": "ใบรับรองที่แนบไปกับ shipment", "type": "multi", "optional": True,
             "options": ["Phytosanitary Certificate", "Certificate of Origin", "ICO Certificate of Origin", "Fumigation Certificate"]},
        ],
    },
    "roaster": {
        "title": "โหนดผู้จำหน่าย", "subtitle": "เลือก lot จากผู้ส่งออกที่ยังไม่ถูกคั่ว แล้วบันทึกข้อมูลการคั่ว",
        "stage_name": "ผู้จำหน่าย", "prefix": "ROAST", "source_stage": "ผู้ส่งออก",
        "fields": [
            {"name": "roast_date", "label": "วันที่คั่ว", "type": "date", "hint": "ต้องไม่ก่อนวันที่ส่งออกของ lot ต้นทาง"},
            {"name": "roast_level", "label": "ระดับการคั่ว", "type": "select",
             "options": ["Light (Cinnamon)", "Medium-Light (City)", "Medium (City+)", "Medium-Dark (Full City)", "Dark (French/Italian)"]},
            {"name": "best_before", "label": "ควรบริโภคก่อน", "type": "date", "optional": True,
             "hint": "แนะนำ 12 เดือนหลังวันคั่วสำหรับเมล็ด, 6 เดือนสำหรับกาแฟบด"},
        ],
    },
}


def validate_node_submission(spec, form, source_block):
    """server-side validation คืน (data, errors, warnings)"""
    errors, warnings = [], []
    data = {}
    today = datetime.now().date().isoformat()

    for f in spec["fields"]:
        raw = (form.get(f["name"], "") or "").strip()
        if f["type"] == "multi":
            values = form.getlist(f["name"])
            if values:
                data[f["name"]] = values
            continue
        if f["type"] == "select_other" and raw == "อื่นๆ":
            raw = (form.get(f["name"] + "_other", "") or "").strip()
        if not raw:
            if not f.get("optional"):
                errors.append(f"กรุณากรอก: {f['label']}")
            continue
        if f["type"] == "number":
            try:
                value = float(raw) if ("." in raw or f.get("step")) else int(raw)
            except ValueError:
                errors.append(f"{f['label']}: ต้องเป็นตัวเลข")
                continue
            if f.get("min") is not None and value < f["min"]:
                errors.append(f"{f['label']}: ต้องไม่ต่ำกว่า {f['min']}")
                continue
            if f.get("max") is not None and value > f["max"]:
                errors.append(f"{f['label']}: ต้องไม่เกิน {f['max']}")
                continue
            data[f["name"]] = value
        else:
            data[f["name"]] = raw

    src = source_block.data if source_block else {}

    if spec["stage_name"] == "โรงแปรรูป":
        moisture = data.get("moisture_percent")
        if isinstance(moisture, (int, float)) and not (10 <= moisture <= 12):
            warnings.append(f"ความชื้น {moisture}% อยู่นอกช่วงมาตรฐาน SCA (10–12%) — บันทึกได้ แต่ควรตรวจสอบคุณภาพ")
        out_kg = data.get("output_weight_kg")
        in_kg = src.get("weight_kg")
        if isinstance(out_kg, (int, float)) and isinstance(in_kg, (int, float)):
            if out_kg > in_kg:
                errors.append(f"น้ำหนักสารกาแฟ ({out_kg} กก.) มากกว่าน้ำหนักเชอร์รี่ต้นทาง ({in_kg} กก.) — เป็นไปไม่ได้")
            else:
                yield_pct = out_kg * 100 / in_kg
                if not (12 <= yield_pct <= 25):
                    warnings.append(f"อัตราแปรรูป {yield_pct:.1f}% อยู่นอกช่วงปกติ (12–25% ของเชอร์รี่) — ควรตรวจสอบตัวเลข")
        score = data.get("cupping_score")
        if isinstance(score, (int, float)) and score >= 80:
            data["grade"] = "Specialty (SCA ≥80)"

    if spec["stage_name"] == "ผู้ส่งออก":
        container = data.get("container_no", "")
        if container:
            compact = container.replace(" ", "").upper()
            if not (len(compact) == 11 and compact[:4].isalpha() and compact[4:].isdigit()):
                warnings.append("เลข container ไม่ตรงรูปแบบ ISO 6346 (อักษร 4 + เลข 7) — บันทึกได้ แต่ควรตรวจสอบ")
            data["container_no"] = compact
        if data.get("ship_date") and data["ship_date"] > today:
            warnings.append("วันที่ส่งออกอยู่ในอนาคต — ตรวจสอบว่าตั้งใจบันทึกล่วงหน้า")

    if spec["stage_name"] == "ผู้จำหน่าย":
        ship_date = src.get("ship_date")
        roast_date = data.get("roast_date")
        if ship_date and roast_date and roast_date < ship_date:
            errors.append(f"วันที่คั่ว ({roast_date}) ก่อนวันที่ส่งออกของ lot ต้นทาง ({ship_date}) — ลำดับเวลาไม่ถูกต้อง")
        if roast_date and data.get("best_before") and data["best_before"] <= roast_date:
            errors.append("วันที่ 'ควรบริโภคก่อน' ต้องอยู่หลังวันที่คั่ว")

    return data, errors, warnings


def validate_farmer_submission(form):
    errors, warnings = [], []
    data = {}
    today = datetime.now().date().isoformat()

    name = (form.get("farmer_name", "") or "").strip()
    if not name:
        errors.append("กรุณากรอกชื่อเกษตรกร/สหกรณ์")
    data["farmer_name"] = name

    gps_raw = (form.get("gps", "") or "").strip()
    if not parse_gps(gps_raw):
        errors.append("พิกัด GPS ไม่ถูกต้อง — ใช้รูปแบบ lat,lon เช่น 19.9105,99.2626")
    data["gps"] = gps_raw

    altitude_raw = (form.get("altitude", "") or "").strip()
    if altitude_raw:
        try:
            altitude = int(altitude_raw)
            if not (300 <= altitude <= 2600):
                errors.append("ความสูงต้องอยู่ระหว่าง 300–2,600 เมตร")
            else:
                if not (800 <= altitude <= 1500):
                    warnings.append(f"ความสูง {altitude} ม. อยู่นอกช่วงปลูกอาราบิก้าไทยทั่วไป (800–1,500 ม.)")
                data["altitude_m"] = altitude
        except ValueError:
            errors.append("ความสูงต้องเป็นตัวเลข (เมตร)")

    data["variety"] = form.get("variety", "อื่นๆ")

    harvest = form.get("harvest_date", "")
    if not harvest:
        errors.append("กรุณาเลือกวันที่เก็บเกี่ยว")
    elif harvest > today:
        errors.append("วันที่เก็บเกี่ยวอยู่ในอนาคต — ไม่สามารถบันทึกได้")
    data["harvest_date"] = harvest

    try:
        weight = int(form.get("weight_kg", ""))
        if not (1 <= weight <= 100000):
            errors.append("น้ำหนักต้องอยู่ระหว่าง 1–100,000 กก.")
        data["weight_kg"] = weight
    except ValueError:
        errors.append("น้ำหนักต้องเป็นตัวเลข")

    certs = form.getlist("certifications")
    if certs:
        data["certifications"] = certs

    return data, errors, warnings


# ---------------------------------------------------------------- styles

THEME_INIT = """
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta charset="utf-8">
<script>document.documentElement.dataset.theme = localStorage.getItem('tac_theme') || 'burgundy';</script>
"""

BASE_STYLE = THEME_INIT + """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Kanit:wght@300;400;500;600;700&family=Trirong:wght@500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
  :root, html[data-theme="burgundy"] {
    --royal: #4A0E2E; --royal-deep: #35081F; --royal-line: #6B2247;
    --gold: #F3A516; --gold-deep: #C77F0A; --gold-strong: #A8690A; --gold-soft: #FDEBC8;
    --sidebar-bg: var(--royal); --sidebar-text: #d9b8c9; --sidebar-border: var(--royal-line);
    --accent: var(--gold-strong); --accent-light: var(--gold-deep);
    --bg: #faf6f1; --card: #ffffff; --text: #241019; --muted: #7d6a72; --border: #ead9d0;
    --success: #2f7a4f; --success-bg: #e8f3ec; --danger: #b3402d; --danger-bg: #fbe9e6;
    --warn: #a15d1f; --warn-bg: #fbeee0;
  }
  html[data-theme="imperial"] {
    --royal: #3B145E; --royal-deep: #2A0D45; --royal-line: #5A2E85;
    --gold: #E6D3A0; --gold-deep: #C6A75B; --gold-strong: #8A6F2B; --gold-soft: #F3EAD2;
    --sidebar-bg: var(--royal); --sidebar-text: #c9b8de; --sidebar-border: var(--royal-line);
    --accent: var(--gold-strong); --accent-light: var(--gold-deep);
    --bg: #f8f6f2; --card: #ffffff; --text: #1d1226; --muted: #776a80; --border: #e3dcd0;
  }
  * { box-sizing: border-box; }
  body { font-family: 'Kanit', -apple-system, sans-serif; background: var(--bg); color: var(--text); margin: 0; }
  .app-shell { display: flex; min-height: 100vh; }
  .sidebar { width: 236px; flex-shrink: 0; background: var(--sidebar-bg); color: var(--sidebar-text);
    padding: 24px 0; display: flex; flex-direction: column; }
  .brand { padding: 0 22px 20px; border-bottom: 1px solid var(--sidebar-border); margin-bottom: 16px; }
  .brand-title { color: var(--gold); font-family: 'Trirong', serif; font-weight: 600; font-size: 18px; letter-spacing: .03em; }
  .brand-sub { font-size: 11px; opacity: .7; margin-top: 3px; letter-spacing: .06em; text-transform: uppercase; }
  .side-nav { flex: 1; display: flex; flex-direction: column; }
  .nav-group-label { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; opacity: .55; padding: 14px 22px 6px; }
  .side-nav a { color: var(--sidebar-text); text-decoration: none; font-size: 14px; padding: 9px 22px;
    display: block; border-left: 3px solid transparent; }
  .side-nav a:hover { color: #fff; background: rgba(255,255,255,0.05); }
  .side-nav a.active { color: var(--gold); border-left-color: var(--gold); background: rgba(255,255,255,0.06); font-weight: 500; }
  .sidebar-footer { font-size: 11px; opacity: .55; padding: 14px 22px 0; }
  .theme-switch { display: flex; gap: 8px; padding: 12px 22px 0; align-items: center; }
  .theme-switch span { font-size: 10px; opacity: .55; text-transform: uppercase; letter-spacing: .05em; }
  .swatch { width: 22px; height: 22px; border-radius: 50%; cursor: pointer; border: 2px solid rgba(255,255,255,.35); padding: 0; }
  .swatch:hover { border-color: rgba(255,255,255,.8); }
  .swatch-burgundy { background: linear-gradient(135deg, #4A0E2E 50%, #F3A516 50%); }
  .swatch-imperial { background: linear-gradient(135deg, #3B145E 50%, #E6D3A0 50%); }
  html[data-theme="burgundy"] .swatch-burgundy, html[data-theme="imperial"] .swatch-imperial { border-color: var(--gold); }
  .main { flex: 1; min-width: 0; padding: 30px 40px 60px; }
  .content { max-width: 980px; margin: 0 auto; }

  .ticker-bar { display: flex; align-items: center; gap: 10px; background: var(--card); border: 1px solid var(--border);
    border-radius: 10px; padding: 10px 16px; margin-bottom: 26px; font-size: 13px; flex-wrap: wrap; }
  .live-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--success); animation: pulse 1.6s ease-in-out infinite; }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.35} }
  .ticker-label { color: var(--muted); }
  .ticker-price { font-family: 'IBM Plex Mono', monospace; font-weight: 500; font-size: 15px; }
  .ticker-updated { color: var(--muted); margin-left: auto; font-size: 12px; }

  h1 { font-family: 'Trirong', serif; font-size: 26px; font-weight: 600; margin: 0 0 6px; }
  h2 { font-size: 16px; font-weight: 500; margin: 0 0 4px; }
  h3 { font-size: 13px; font-weight: 600; color: var(--gold-strong); text-transform: uppercase; letter-spacing: .06em; margin: 30px 0 12px;
    display: flex; align-items: center; gap: 10px; }
  h3::after { content: ''; flex: 1; height: 1px; background: linear-gradient(to right, var(--gold-deep), transparent); opacity: .4; }
  p.subtitle { color: var(--muted); margin-top: 0; margin-bottom: 18px; }
  .status { display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 13px; font-weight: 500; }
  .status.ok { background: var(--success-bg); color: var(--success); }
  .status.bad { background: var(--danger-bg); color: var(--danger); }

  .kpi-grid { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; }
  .kpi-card { background: var(--card); border: 1px solid var(--border); border-top: 3px solid var(--gold-deep);
    border-radius: 12px; padding: 16px 18px; }
  .kpi-value { font-size: 22px; font-weight: 600; font-family: 'IBM Plex Mono', monospace; color: var(--royal); }
  .kpi-label { font-size: 12px; color: var(--muted); margin-top: 4px; }

  table { width: 100%; border-collapse: collapse; margin-top: 12px; background: var(--card);
    border-radius: 12px; overflow: hidden; border: 1px solid var(--border); }
  th, td { text-align: left; padding: 11px 14px; border-bottom: 1px solid var(--border); font-size: 13px; }
  th { background: #f1ede6; color: var(--muted); font-weight: 500; font-size: 11px; text-transform: uppercase; }
  tr:last-child td { border-bottom: none; }
  tr:hover td { background: #fbfaf7; }
  .badge { display: inline-flex; align-items: center; gap: 6px; padding: 3px 12px; border-radius: 999px; font-size: 12px; font-weight: 500; }
  .badge-green { background: #e5f2e8; color: #2f6a41; }
  .badge-blue { background: #e5eef8; color: #2f5f95; }
  .badge-orange { background: #fbeee0; color: #a15d1f; }
  .badge-brown { background: #f0e3d6; color: #6f4e37; }
  .badge-gold { background: var(--gold-soft); color: var(--gold-strong); border: 1px solid var(--gold-deep); }
  .hash { font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: var(--muted); }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; margin-bottom: 14px; }
  .card .field { font-size: 14px; color: #4a4038; padding: 3px 0; }
  .card .field b { color: var(--muted); font-weight: 500; }
  a.link { color: var(--accent); text-decoration: none; font-weight: 500; font-size: 14px; }
  a.link:hover { text-decoration: underline; }
  form.stack { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 26px; }
  .field-group { margin-bottom: 18px; }
  label { display: block; font-size: 13px; font-weight: 500; color: var(--muted); margin-bottom: 6px; }
  .hint { font-size: 12px; color: var(--muted); margin-top: 5px; }
  input, select { width: 100%; padding: 12px 14px; font-size: 15px; font-family: inherit; border: 1px solid var(--border);
    border-radius: 8px; background: #fdfcfa; color: var(--text); }
  input:focus, select:focus { outline: none; border-color: var(--accent-light); }
  .check-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
  .check-item { display: flex; align-items: center; gap: 8px; font-size: 14px; background: #fdfcfa;
    border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; cursor: pointer; }
  .check-item input { width: auto; }
  .gps-row { display: flex; gap: 8px; }
  .gps-row input { flex: 1; }
  button.ghost { background: var(--gold-soft); color: var(--gold-strong); border: none; border-radius: 8px;
    padding: 0 16px; font-size: 13px; font-weight: 500; font-family: inherit; cursor: pointer; white-space: nowrap; }
  button.primary { width: 100%; background: linear-gradient(135deg, var(--gold), var(--gold-deep)); color: var(--royal-deep);
    border: none; border-radius: 8px; padding: 16px; font-size: 16px; font-weight: 600; font-family: inherit;
    cursor: pointer; margin-top: 6px; letter-spacing: .01em; box-shadow: 0 2px 10px rgba(0,0,0,.12); }
  button.primary:hover { filter: brightness(1.06); }
  .success-box { background: var(--success-bg); border: 1px solid #cfe6d5; border-radius: 14px; padding: 28px; text-align: center; }
  .mono-small { font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: var(--muted); word-break: break-all; }

  .alert { border-radius: 10px; padding: 13px 16px; margin-bottom: 12px; font-size: 14px; }
  .alert.error { background: var(--danger-bg); color: var(--danger); }
  .alert.warning { background: var(--warn-bg); color: var(--warn); }
  .alert ul { margin: 4px 0 0 18px; padding: 0; }

  .market-strip { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 14px; }
  .market-card { flex: 1; min-width: 190px; background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; }
  .market-label { font-size: 12px; color: var(--muted); text-transform: uppercase; margin-bottom: 6px; }
  .market-value { font-size: 22px; font-weight: 600; font-family: 'IBM Plex Mono', monospace; }
  .market-unit { font-size: 13px; font-weight: 400; color: var(--muted); margin-left: 2px; }
  .market-change { font-size: 13px; font-weight: 500; margin-top: 4px; color: var(--success); }
  .market-meta { font-size: 12px; color: var(--muted); margin-top: 6px; }
  .market-mini-row { display: flex; justify-content: space-between; font-size: 13px; padding: 2px 0; }
  .market-disclaimer { font-size: 12px; color: var(--muted); margin-top: 10px; }

  .queue-banner { border-radius: 12px; padding: 14px 18px; margin-bottom: 20px; font-size: 14px; }
  .queue-banner.active { background: var(--warn-bg); color: var(--warn); }
  .queue-banner.empty { background: var(--card); border: 1px solid var(--border); color: var(--muted); }

  .activity-row { display: flex; justify-content: space-between; align-items: center; padding: 10px 0;
    border-bottom: 1px solid var(--border); font-size: 14px; }
  .activity-row:last-child { border-bottom: none; }
  .activity-time { color: var(--muted); font-size: 12px; font-family: 'IBM Plex Mono', monospace; }

  .net-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
  .net-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
  .net-top { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 500; }
  .net-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--success); }
  .net-meta { font-size: 11px; color: var(--muted); margin-top: 6px; font-family: 'IBM Plex Mono', monospace; }

  .bar-row { display: flex; align-items: center; gap: 12px; padding: 6px 0; font-size: 13px; }
  .bar-name { width: 220px; flex-shrink: 0; color: #4a4038; }
  .bar-track { flex: 1; background: #f1ede6; border-radius: 6px; height: 22px; overflow: hidden; }
  .bar-fill { height: 100%; background: linear-gradient(to right, var(--royal), var(--gold-deep)); border-radius: 6px;
    display: flex; align-items: center; justify-content: flex-end; color: #fff; font-size: 11px; padding-right: 8px;
    font-family: 'IBM Plex Mono', monospace; min-width: 36px; }

  .search-input { max-width: 320px; margin-top: 4px; }
  .verify-table td { font-family: 'IBM Plex Mono', monospace; font-size: 12px; }
  .ok-mark { color: var(--success); font-weight: 600; }
  .bad-mark { color: var(--danger); font-weight: 600; }

  .route-track { display: flex; align-items: center; margin: 14px 0; }
  .route-node { display: flex; flex-direction: column; align-items: center; font-size: 11px; color: var(--muted); width: 90px; text-align: center; }
  .route-dot { width: 12px; height: 12px; border-radius: 50%; background: var(--accent); margin-bottom: 6px; }
  .route-line { flex: 1; height: 2px; background: var(--border); position: relative; top: -12px; }
  .route-dist { text-align: center; font-size: 12px; color: var(--muted); margin-top: -6px; }

  .about-hero { background: linear-gradient(135deg, var(--royal-deep), var(--royal)); color: #fff; border-radius: 16px;
    border: 1px solid var(--gold-deep); padding: 36px 40px; margin-bottom: 28px; }
  .about-hero h1 { color: var(--gold); font-family: 'Trirong', serif; font-size: 30px; }
  .about-hero p { color: var(--sidebar-text); font-size: 15px; max-width: 640px; }
  .roadmap-item { display: flex; gap: 10px; padding: 8px 0; font-size: 14px; }
  .roadmap-tag { font-size: 11px; background: var(--gold-soft); color: var(--gold-strong); border-radius: 6px; padding: 2px 8px;
    height: fit-content; white-space: nowrap; }
  .qr-box { text-align: center; padding: 10px; }
  .qr-box img { width: 160px; height: 160px; border: 1px solid var(--border); border-radius: 12px; padding: 8px; background: #fff; }

  /* ---------- Mobile version (แสดงเมื่อจอแคบ) ---------- */
  .mobile-top, .mobile-chips, .mobile-tabs { display: none; }

  @media (max-width: 900px) {
    .sidebar { display: none; }
    .app-shell { flex-direction: column; }
    body { padding-bottom: 68px; }

    .mobile-top { display: flex; position: sticky; top: 0; z-index: 60; align-items: center;
      justify-content: space-between; background: var(--royal); padding: 13px 16px;
      border-bottom: 2px solid var(--gold-deep); }
    .mobile-top .brand-title { font-size: 16px; }
    .mobile-top .theme-switch { padding: 0; }

    .mobile-chips { display: flex; gap: 8px; overflow-x: auto; padding: 12px 16px 2px;
      -webkit-overflow-scrolling: touch; scrollbar-width: none; }
    .mobile-chips::-webkit-scrollbar { display: none; }
    .m-chip { flex-shrink: 0; background: var(--card); border: 1px solid var(--border); border-radius: 999px;
      padding: 7px 15px; font-size: 12px; color: var(--text); text-decoration: none; white-space: nowrap; }
    .m-chip.active { background: var(--gold-soft); border-color: var(--gold-deep); color: var(--gold-strong); font-weight: 500; }

    .mobile-tabs { display: flex; position: fixed; bottom: 0; left: 0; right: 0; z-index: 60;
      background: var(--royal); border-top: 2px solid var(--gold-deep);
      padding-bottom: env(safe-area-inset-bottom, 0); }
    .mobile-tabs a { flex: 1; text-align: center; padding: 9px 2px 11px; color: var(--sidebar-text);
      font-size: 11.5px; text-decoration: none; line-height: 1.25; }
    .mobile-tabs a .tab-dot { display: block; width: 5px; height: 5px; border-radius: 50%;
      margin: 0 auto 4px; background: transparent; }
    .mobile-tabs a.active { color: var(--gold); font-weight: 600; }
    .mobile-tabs a.active .tab-dot { background: var(--gold); }

    .main { padding: 16px 16px 40px; }
    h1 { font-size: 21px; }
    .ticker-bar { padding: 9px 12px; margin-bottom: 18px; }
    .ticker-updated { display: none; }
    .kpi-grid { grid-template-columns: repeat(2, 1fr); gap: 10px; }
    .kpi-value { font-size: 19px; }
    .net-grid { grid-template-columns: repeat(2, 1fr); }
    .market-card { min-width: 100%; }
    .bar-name { width: 104px; font-size: 12px; }
    .check-grid { grid-template-columns: 1fr; }
    .content table { display: block; overflow-x: auto; white-space: nowrap; }
    form.stack { padding: 18px; }
    input, select { font-size: 16px; }  /* กัน iOS ซูมอัตโนมัติเมื่อโฟกัส */
    button.primary { padding: 15px; }
    .about-hero { padding: 26px 22px; }
    .kpi-grid[style] { grid-template-columns: repeat(2, 1fr) !important; }
  }
</style>
"""

SIDEBAR_OPEN = """
<div class="app-shell">
<aside class="sidebar">
  <div class="brand">
    <div class="brand-title">Thai Arabica Chain</div>
    <div class="brand-sub">Coffee Traceability Network</div>
  </div>
  <nav class="side-nav">
    <div class="nav-group-label">ภาพรวม</div>
    <a href="/" class="{{ 'active' if active_nav=='home' else '' }}">แดชบอร์ด</a>
    <a href="/verify" class="{{ 'active' if active_nav=='verify' else '' }}">ตรวจสอบความถูกต้อง</a>
    <a href="/about" class="{{ 'active' if active_nav=='about' else '' }}">เกี่ยวกับโครงการ</a>
    <div class="nav-group-label">บันทึกข้อมูล (โหนด)</div>
    <a href="/farmer" class="{{ 'active' if active_nav=='farmer' else '' }}">เกษตรกร</a>
    <a href="/node/mill" class="{{ 'active' if active_nav=='mill' else '' }}">โรงแปรรูป</a>
    <a href="/node/exporter" class="{{ 'active' if active_nav=='exporter' else '' }}">ผู้ส่งออก</a>
    <a href="/node/roaster" class="{{ 'active' if active_nav=='roaster' else '' }}">ผู้จำหน่าย</a>
    <div class="nav-group-label">รายงาน</div>
    <a href="/export.csv">ส่งออกข้อมูล (CSV)</a>
    <a href="/export.json">ส่งออกข้อมูล (JSON)</a>
  </nav>
  <div class="theme-switch">
    <span>ธีม</span>
    <button class="swatch swatch-burgundy" onclick="setTheme('burgundy')" title="Burgundy &amp; Gold" aria-label="ธีม Burgundy and Gold"></button>
    <button class="swatch swatch-imperial" onclick="setTheme('imperial')" title="Imperial Purple &amp; Champagne" aria-label="ธีม Imperial Purple and Champagne"></button>
  </div>
  <div class="sidebar-footer">Prototype v0.5 &middot; ข้อมูลสาธิต<br>อ้างอิงมาตรฐาน SCA / ISO 6346</div>
</aside>

<!-- Mobile version: แถบบน + ชิปลัด + แท็บล่าง (แสดงเฉพาะจอแคบ) -->
<header class="mobile-top">
  <span class="brand-title">Thai Arabica Chain</span>
  <span class="theme-switch">
    <button class="swatch swatch-burgundy" onclick="setTheme('burgundy')" aria-label="ธีม Burgundy and Gold"></button>
    <button class="swatch swatch-imperial" onclick="setTheme('imperial')" aria-label="ธีม Imperial Purple and Champagne"></button>
  </span>
</header>
<nav class="mobile-chips">
  <a class="m-chip {{ 'active' if active_nav=='verify' else '' }}" href="/verify">ตรวจสอบความถูกต้อง</a>
  <a class="m-chip {{ 'active' if active_nav=='about' else '' }}" href="/about">เกี่ยวกับโครงการ</a>
  <a class="m-chip" href="/export.csv">ส่งออก CSV</a>
  <a class="m-chip" href="/export.json">ส่งออก JSON</a>
</nav>
<nav class="mobile-tabs">
  <a class="{{ 'active' if active_nav=='home' else '' }}" href="/"><span class="tab-dot"></span>หน้าหลัก</a>
  <a class="{{ 'active' if active_nav=='farmer' else '' }}" href="/farmer"><span class="tab-dot"></span>เกษตรกร</a>
  <a class="{{ 'active' if active_nav=='mill' else '' }}" href="/node/mill"><span class="tab-dot"></span>โรงแปรรูป</a>
  <a class="{{ 'active' if active_nav=='exporter' else '' }}" href="/node/exporter"><span class="tab-dot"></span>ส่งออก</a>
  <a class="{{ 'active' if active_nav=='roaster' else '' }}" href="/node/roaster"><span class="tab-dot"></span>จำหน่าย</a>
</nav>

<script>
function setTheme(name) {
  document.documentElement.dataset.theme = name;
  localStorage.setItem('tac_theme', name);
}
</script>
<main class="main"><div class="content">
"""

SIDEBAR_CLOSE = "</div></main></div>"

LIVE_TICKER = """
<div class="ticker-bar">
  <span class="live-dot"></span>
  <span class="ticker-label">Arabica C (ICE) &mdash; จำลองข้อมูลสด (demo simulation)</span>
  <span class="ticker-price" id="ticker-price">$--</span>
  <span class="ticker-updated" id="ticker-updated">กำลังเชื่อมต่อ...</span>
</div>
<script>
async function pollMarket() {
  try {
    const res = await fetch('/api/market');
    const data = await res.json();
    document.getElementById('ticker-price').textContent = '$' + data.price.toFixed(3);
    document.getElementById('ticker-updated').textContent = 'อัปเดตล่าสุด ' + data.updated;
  } catch (e) {}
}
pollMarket(); setInterval(pollMarket, 4000);
</script>
"""

MARKET_STRIP = """
<div class="market-strip">
  <div class="market-card">
    <div class="market-label">Arabica C (ICE) ตลาดโลก</div>
    <div class="market-value">${{ market.arabica_price }}<span class="market-unit">/lb</span></div>
    <div class="market-change">+{{ market.arabica_change_30d }}% ใน 30 วัน</div>
    <div class="market-meta">ช่วง 52 สัปดาห์ ${{ market.arabica_range_low }} - ${{ market.arabica_range_high }} &middot; {{ market.arabica_date }}</div>
  </div>
  <div class="market-card">
    <div class="market-label">กะลาไทยเฉลี่ย</div>
    <div class="market-value">{{ market.th_parchment_price }}<span class="market-unit">บาท/กก.</span></div>
    <div class="market-meta">ข้อมูลอ้างอิง {{ market.th_parchment_date }}</div>
  </div>
  <div class="market-card">
    <div class="market-label">สารพิเศษอ้างอิง (ปี 2025)</div>
    {% for item in market.th_specialty_examples %}
    <div class="market-mini-row"><span>{{ item.name }}</span><b>{{ item.price }} บ./กก.</b></div>
    {% endfor %}
  </div>
</div>
<p class="market-disclaimer">ข้อมูลราคาฐานอ้างอิงจากแหล่งข่าว ไม่ใช่ real-time feed &middot; แหล่งข้อมูล:
  <a class="link" href="{{ market.arabica_source_url }}" target="_blank" rel="noopener">{{ market.arabica_source_name }}</a>,
  <a class="link" href="{{ market.th_source_url }}" target="_blank" rel="noopener">{{ market.th_source_name }}</a>
</p>
"""


# ---------------------------------------------------------------- templates

HOME_TEMPLATE = BASE_STYLE + SIDEBAR_OPEN + LIVE_TICKER + """
  <h1>แดชบอร์ดเครือข่ายบล็อกเชนกาแฟอาราบิก้าไทย</h1>
  <p class="subtitle">
    {% if valid %}<span class="status ok">เชนถูกต้อง &#10003;</span>{% else %}<span class="status bad">{{ message }}</span>{% endif %}
  </p>

  <h3>ภาพรวมเครือข่าย</h3>
  <div class="kpi-grid">
    <div class="kpi-card"><div class="kpi-value">{{ stats.lot_count }}</div><div class="kpi-label">Lot ตรวจสอบย้อนกลับได้</div></div>
    <div class="kpi-card"><div class="kpi-value">{{ stats.region_count }}</div><div class="kpi-label">แหล่งปลูกที่เข้าร่วม</div></div>
    <div class="kpi-card"><div class="kpi-value">{{ stats.total_harvest_kg }}</div><div class="kpi-label">ผลผลิตสะสม (กก.)</div></div>
    <div class="kpi-card"><div class="kpi-value">{{ stats.total_processed_kg }}</div><div class="kpi-label">แปรรูปแล้ว (กก.)</div></div>
    <div class="kpi-card"><div class="kpi-value">{{ stats.specialty_lots }}</div><div class="kpi-label">Lot เกรด Specialty</div></div>
    <div class="kpi-card"><div class="kpi-value">{{ stats.block_count }}</div><div class="kpi-label">บล็อกทั้งหมดในเชน</div></div>
  </div>

  <h3>ผลผลิตตามแหล่งปลูก</h3>
  <div class="card">
    {% for r in region_chart %}
    <div class="bar-row">
      <span class="bar-name">{{ r.name }}</span>
      <div class="bar-track"><div class="bar-fill" style="width: {{ r.pct }}%">{{ r.kg }} กก.</div></div>
    </div>
    {% else %}
    <div class="field">ยังไม่มีข้อมูลผลผลิต</div>
    {% endfor %}
  </div>

  <h3>สถานะเครือข่ายโหนด (จำลอง)</h3>
  <div class="net-grid">
    {% for node in network %}
    <div class="net-card">
      <div class="net-top"><span class="net-dot"></span>{{ node.name }} &middot; online</div>
      <div class="net-meta">latency {{ node.latency_ms }} ms</div>
    </div>
    {% endfor %}
  </div>

  <h3>ราคาตลาดอ้างอิง</h3>
""" + MARKET_STRIP + """

  <h3>กิจกรรมล่าสุด</h3>
  <div class="card">
    {% for block in activity %}
    <div class="activity-row">
      <span><span class="badge badge-{{ stage_meta[block.data['stage']].color }}">{{ block.data['stage'] }}</span>
        {{ block.data['lot_id'] }}</span>
      <span class="activity-time">{{ block.timestamp[:16] }}</span>
    </div>
    {% endfor %}
  </div>

  <h3>บล็อกทั้งหมด</h3>
  <input class="search-input" type="text" id="block-search" placeholder="ค้นหา lot ID / ขั้นตอน..." oninput="filterBlocks(this.value)">
  <table id="block-table">
    <tr><th>#</th><th>ขั้นตอน</th><th>Lot ID</th><th>Hash</th><th></th><th></th></tr>
    {% for block in chain %}
    <tr>
      <td>{{ block.index }}</td>
      <td>{% if block.data.get('stage') %}<span class="badge badge-{{ stage_meta[block.data['stage']].color }}">{{ block.data['stage'] }}</span>{% else %}genesis{% endif %}</td>
      <td>{{ block.data.get('lot_id', '-') }}</td>
      <td class="hash">{{ block.hash[:16] }}...</td>
      <td>{% if block.data.get('lot_id') %}<a class="link" href="/lot/{{ block.data['lot_id'] }}">รายละเอียด</a>{% endif %}</td>
      <td>{% if block.data.get('lot_id') %}<a class="link" href="/trace/{{ block.data['lot_id'] }}">มุมมองผู้บริโภค</a>{% endif %}</td>
    </tr>
    {% endfor %}
  </table>
  <script>
  function filterBlocks(q) {
    q = q.toLowerCase();
    document.querySelectorAll('#block-table tr').forEach(function(row, i) {
      if (i === 0) return;
      row.style.display = row.textContent.toLowerCase().includes(q) ? '' : 'none';
    });
  }
  </script>
""" + SIDEBAR_CLOSE

VERIFY_TEMPLATE = BASE_STYLE + SIDEBAR_OPEN + """
  <h1>ตรวจสอบความถูกต้องของเชน</h1>
  <p class="subtitle">ตรวจ 3 เงื่อนไขต่อบล็อก: ข้อมูลตรงกับ hash เดิม / เชื่อมต่อบล็อกก่อนหน้าถูกต้อง / ผ่านเงื่อนไข proof-of-work</p>
  <p>
    {% if all_valid %}<span class="status ok">ผ่านการตรวจสอบทั้ง {{ results|length }} บล็อก &#10003;</span>
    {% else %}<span class="status bad">พบความผิดปกติ — ตรวจสอบรายละเอียดด้านล่าง</span>{% endif %}
  </p>
  <table class="verify-table">
    <tr><th>#</th><th>ขั้นตอน</th><th>Lot ID</th><th>Hash ตรง</th><th>เชื่อมเชนถูกต้อง</th><th>Proof-of-Work</th><th>สรุป</th></tr>
    {% for r in results %}
    <tr>
      <td>{{ r.index }}</td>
      <td>{{ r.stage }}</td>
      <td>{{ r.lot_id }}</td>
      <td>{% if r.hash_ok %}<span class="ok-mark">&#10003;</span>{% else %}<span class="bad-mark">&#10007;</span>{% endif %}</td>
      <td>{% if r.link_ok %}<span class="ok-mark">&#10003;</span>{% else %}<span class="bad-mark">&#10007;</span>{% endif %}</td>
      <td>{% if r.pow_ok %}<span class="ok-mark">&#10003;</span>{% else %}<span class="bad-mark">&#10007;</span>{% endif %}</td>
      <td>{% if r.valid %}<span class="ok-mark">ถูกต้อง</span>{% else %}<span class="bad-mark">ผิดปกติ</span>{% endif %}</td>
    </tr>
    {% endfor %}
  </table>
""" + SIDEBAR_CLOSE

LOT_TEMPLATE = BASE_STYLE + SIDEBAR_OPEN + """
  <a class="link" href="/">&larr; กลับแดชบอร์ด</a>
  <h1 style="margin-top:12px">ประวัติกาแฟ &mdash; lot {{ lot_id }}</h1>
  <p class="subtitle">เส้นทางจากต้นทางถึงปัจจุบัน ({{ history|length }} ขั้นตอน)
    &middot; <a class="link" href="/trace/{{ lot_id }}">เปิดมุมมองผู้บริโภค &rarr;</a></p>

  <div style="display:flex; gap:14px; flex-wrap:wrap">
    <div style="flex:1; min-width:300px">
      {% if route_distance_km %}
      <div class="card">
        <div class="route-track">
          <div class="route-node"><div class="route-dot"></div>แปลงปลูก</div>
          <div class="route-line"></div>
          <div class="route-node"><div class="route-dot"></div>{{ port_name }}</div>
        </div>
        <div class="route-dist">ระยะทางเส้นตรงโดยประมาณ &middot; <b>{{ route_distance_km }} กม.</b></div>
      </div>
      {% endif %}
    </div>
    <div class="card qr-box">
      <img src="/qr/{{ lot_id }}.png" alt="QR code สำหรับ lot {{ lot_id }}">
      <div class="hint">QR สำหรับพิมพ์ลงบรรจุภัณฑ์<br>สแกนแล้วเปิดมุมมองผู้บริโภค</div>
    </div>
  </div>

  {% for block in history %}
  <div class="card">
    <h2>ขั้นที่ {{ loop.index }}:
      <span class="badge badge-{{ stage_meta[block.data['stage']].color }}">{{ block.data['stage'] }}</span>
      <span style="color:var(--muted);font-weight:400">{{ block.data['lot_id'] }}</span>
      {% if block.data.get('grade') %}<span class="badge badge-gold">{{ block.data['grade'] }}</span>{% endif %}
    </h2>
    {% for key, value in block.data.items() %}
      {% if key not in ['stage', 'lot_id', 'grade'] %}
      <div class="field"><b>{{ key }}</b>: {{ value if value is not iterable or value is string else value|join(', ') }}</div>
      {% endif %}
    {% endfor %}
    <div class="field hash" style="margin-top:6px">hash: {{ block.hash }}</div>
  </div>
  {% endfor %}
""" + SIDEBAR_CLOSE

# หน้าผู้บริโภค — standalone ไม่มี sidebar, mobile-first
TRACE_TEMPLATE = THEME_INIT + """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Kanit:wght@300;400;500;600;700&family=Trirong:wght@500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
  :root, html[data-theme="burgundy"] { --bg:#faf6f1; --card:#fff; --text:#241019; --muted:#7d6a72; --border:#ead9d0;
    --royal:#4A0E2E; --royal-deep:#35081F; --gold:#F3A516; --gold-deep:#C77F0A; --gold-strong:#A8690A; --gold-soft:#FDEBC8;
    --accent:var(--gold-strong); --dark:var(--royal); --success:#2f7a4f; --success-bg:#e8f3ec; }
  html[data-theme="imperial"] { --bg:#f8f6f2; --text:#1d1226; --muted:#776a80; --border:#e3dcd0;
    --royal:#3B145E; --royal-deep:#2A0D45; --gold:#E6D3A0; --gold-deep:#C6A75B; --gold-strong:#8A6F2B; --gold-soft:#F3EAD2;
    --accent:var(--gold-strong); --dark:var(--royal); }
  * { box-sizing: border-box; }
  body { font-family:'Kanit',sans-serif; background:var(--bg); color:var(--text); margin:0; }
  .page { max-width: 560px; margin: 0 auto; padding: 0 18px 60px; }
  .hero { background: linear-gradient(160deg, var(--royal-deep), var(--royal)); color: #fff; margin: 0 -18px;
    padding: 40px 26px 34px; text-align: center; border-bottom: 3px solid var(--gold-deep); }
  .hero .brand { font-size: 12px; letter-spacing: .1em; text-transform: uppercase; color: var(--gold); opacity: .85; }
  .hero h1 { font-family:'Trirong',serif; font-size: 26px; font-weight: 600; margin: 10px 0 4px; }
  .hero .lot { font-family:'IBM Plex Mono',monospace; font-size: 13px; color: var(--gold); }
  .verified { display: inline-flex; align-items: center; gap: 6px; background: var(--success-bg); color: var(--success);
    border-radius: 999px; padding: 6px 16px; font-size: 13px; font-weight: 500; margin-top: 14px; }
  .not-verified { background: #fbe9e6; color: #b3402d; }
  .summary { display: flex; gap: 10px; margin: 22px 0; flex-wrap: wrap; }
  .sum-card { flex: 1; min-width: 150px; background: var(--card); border: 1px solid var(--border); border-top: 3px solid var(--gold-deep);
    border-radius: 12px; padding: 14px 16px; text-align: center; }
  .sum-value { font-size: 17px; font-weight: 600; color: var(--royal); }
  .sum-label { font-size: 11px; color: var(--muted); margin-top: 2px; }
  .timeline { position: relative; margin-top: 8px; padding-left: 26px; }
  .timeline::before { content: ''; position: absolute; left: 7px; top: 8px; bottom: 8px; width: 2px; background: var(--border); }
  .step { position: relative; margin-bottom: 18px; }
  .step::before { content: ''; position: absolute; left: -26px; top: 6px; width: 12px; height: 12px; border-radius: 50%;
    background: linear-gradient(135deg, var(--gold), var(--gold-deep)); border: 2px solid var(--bg); }
  .step-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; }
  .step-stage { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
  .step-title { font-size: 16px; font-weight: 600; margin: 3px 0 8px; }
  .step-row { font-size: 13px; color: #4a4038; padding: 2px 0; display: flex; justify-content: space-between; gap: 10px; }
  .step-row b { color: var(--muted); font-weight: 500; flex-shrink: 0; }
  .chip { display: inline-block; background: var(--gold-soft); color: var(--gold-strong); border: 1px solid var(--gold-deep);
    border-radius: 999px; padding: 2px 10px; font-size: 11px; font-weight: 500; margin: 2px 3px 0 0; }
  .footer { text-align: center; margin-top: 30px; font-size: 12px; color: var(--muted); }
  .footer .hash { font-family:'IBM Plex Mono',monospace; font-size: 10px; word-break: break-all; margin-top: 6px; }
  a.link { color: var(--accent); text-decoration: none; font-weight: 500; }
</style>
<div class="page">
  <div class="hero">
    <div class="brand">Thai Arabica Chain &middot; Traceability</div>
    <h1>กาแฟถ้วยนี้มาจากไหน</h1>
    <div class="lot">lot {{ lot_id }}</div>
    {% if valid %}
    <div class="verified">&#10003; ตรวจสอบแล้ว &middot; ข้อมูลบนบล็อกเชนไม่ถูกแก้ไข</div>
    {% else %}
    <div class="verified not-verified">&#9888; ข้อมูลบางส่วนตรวจสอบไม่ผ่าน</div>
    {% endif %}
  </div>

  <div class="summary">
    {% if origin_name %}<div class="sum-card"><div class="sum-value">{{ origin_name }}</div><div class="sum-label">แหล่งปลูก</div></div>{% endif %}
    {% if altitude %}<div class="sum-card"><div class="sum-value">{{ altitude }} ม.</div><div class="sum-label">ความสูงจากระดับน้ำทะเล</div></div>{% endif %}
    {% if route_distance_km %}<div class="sum-card"><div class="sum-value">{{ "{:,}".format(route_distance_km) }} กม.</div><div class="sum-label">เดินทางถึงท่าเรือปลายทาง</div></div>{% endif %}
    {% if cupping %}<div class="sum-card"><div class="sum-value">{{ cupping }}</div><div class="sum-label">คะแนน Cupping (SCA)</div></div>{% endif %}
  </div>

  <div class="timeline">
    {% for step in steps %}
    <div class="step">
      <div class="step-card">
        <div class="step-stage">ขั้นที่ {{ loop.index }} &middot; {{ step.stage_en }}</div>
        <div class="step-title">{{ step.title }}</div>
        {% for row in step.rows %}
        <div class="step-row"><b>{{ row[0] }}</b><span>{{ row[1] }}</span></div>
        {% endfor %}
        {% if step.chips %}
        <div style="margin-top:8px">{% for c in step.chips %}<span class="chip">{{ c }}</span>{% endfor %}</div>
        {% endif %}
      </div>
    </div>
    {% endfor %}
  </div>

  <div class="footer">
    ข้อมูลทั้งหมดบันทึกบนบล็อกเชนและตรวจสอบความถูกต้องแล้ว ณ เวลาที่แสดงผล<br>
    <a class="link" href="/lot/{{ lot_id }}">ดูข้อมูลเชิงเทคนิคทั้งหมด</a>
    <div class="hash">latest hash: {{ latest_hash }}</div>
  </div>
</div>
"""

FORM_ALERTS = """
  {% if errors %}
  <div class="alert error"><b>บันทึกไม่สำเร็จ — พบข้อผิดพลาด:</b>
    <ul>{% for e in errors %}<li>{{ e }}</li>{% endfor %}</ul>
  </div>
  {% endif %}
"""

FARMER_FORM_TEMPLATE = BASE_STYLE + SIDEBAR_OPEN + LIVE_TICKER + """
  <h1>โหนดเกษตรกร</h1>
  <p class="subtitle">กรอกข้อมูลแปลง/ผลผลิต แล้วระบบจะขุดและบันทึกลงบล็อกเชนให้อัตโนมัติ</p>

  <div class="queue-banner active">
    ราคา Arabica ตลาดโลกตอนนี้ <b>${{ market.arabica_price }}/lb</b> (+{{ market.arabica_change_30d }}% ใน 30 วัน)
    &mdash; บันทึกข้อมูลผลผลิตเพื่อเพิ่มความน่าเชื่อถือและอำนาจต่อรองราคา
  </div>
""" + FORM_ALERTS + """
  <form class="stack" method="post" action="/farmer">
    <div class="field-group">
      <label>แหล่งปลูก (เลือกเพื่อกรอกชื่อ/พิกัด/ความสูงอัตโนมัติ)</label>
      <select id="region" onchange="fillRegion(this)">
        <option value="">-- เลือกแหล่งปลูก --</option>
        {% for r in regions %}<option value="{{ loop.index0 }}">{{ r.label }}</option>{% endfor %}
        <option value="custom">อื่นๆ (กรอกเอง)</option>
      </select>
    </div>
    <div class="field-group">
      <label>ชื่อเกษตรกร / สหกรณ์</label>
      <input id="farmer_name" name="farmer_name" value="{{ form_values.get('farmer_name','') }}" placeholder="เช่น สหกรณ์ดอยช้าง" required>
    </div>
    <div class="field-group">
      <label>พิกัดแปลง (GPS)</label>
      <div class="gps-row">
        <input id="gps" name="gps" value="{{ form_values.get('gps','') }}" placeholder="เช่น 19.9105,99.2626" required>
        <button class="ghost" type="button" onclick="useLocation()">ตำแหน่งปัจจุบัน</button>
      </div>
    </div>
    <div class="field-group">
      <label>ความสูงจากระดับน้ำทะเล (เมตร)</label>
      <input id="altitude" name="altitude" type="number" value="{{ form_values.get('altitude','') }}" placeholder="เช่น 1200">
      <div class="hint">อาราบิก้าไทยส่วนใหญ่ปลูกที่ 800–1,500 ม. — ความสูงมีผลต่อรสชาติและราคา</div>
    </div>
    <div class="field-group">
      <label>สายพันธุ์</label>
      <select name="variety">
        {% for v in ['Catimor','Typica','Bourbon','Caturra','Geisha','Java','อื่นๆ'] %}
        <option {% if form_values.get('variety')==v %}selected{% endif %}>{{ v }}</option>
        {% endfor %}
      </select>
    </div>
    <div class="field-group">
      <label>วันที่เก็บเกี่ยว</label>
      <input type="date" name="harvest_date" value="{{ form_values.get('harvest_date','') }}" required>
      <div class="hint">ฤดูเก็บเกี่ยวอาราบิก้าไทย: พ.ย. – มี.ค.</div>
    </div>
    <div class="field-group">
      <label>น้ำหนักเชอร์รี่ที่เก็บได้ (กก.)</label>
      <input type="number" name="weight_kg" value="{{ form_values.get('weight_kg','') }}" min="1" required>
    </div>
    <div class="field-group">
      <label>ใบรับรอง/มาตรฐานที่มี (เลือกได้หลายรายการ)</label>
      <div class="check-grid">
        {% for c in certifications %}
        <label class="check-item"><input type="checkbox" name="certifications" value="{{ c }}"
          {% if c in form_values.get('certifications',[]) %}checked{% endif %}>{{ c }}</label>
        {% endfor %}
      </div>
    </div>
    <button class="primary" type="submit">บันทึกลงบล็อกเชน</button>
  </form>
""" + SIDEBAR_CLOSE + """
<script>
const REGIONS = {{ regions|tojson }};
function fillRegion(select) {
  if (select.value === '' || select.value === 'custom') return;
  const r = REGIONS[parseInt(select.value, 10)];
  document.getElementById('farmer_name').value = r.farmer_name;
  document.getElementById('gps').value = r.gps;
  document.getElementById('altitude').value = r.altitude;
}
function useLocation() {
  if (!navigator.geolocation) return;
  navigator.geolocation.getCurrentPosition(function(pos) {
    document.getElementById('gps').value = pos.coords.latitude.toFixed(4) + ',' + pos.coords.longitude.toFixed(4);
  });
}
</script>
"""

NODE_FORM_TEMPLATE = BASE_STYLE + SIDEBAR_OPEN + LIVE_TICKER + """
  <h1>{{ spec.title }}</h1>
  <p class="subtitle">{{ spec.subtitle }}</p>

  {% if not source_lots %}
  <div class="queue-banner empty">ยังไม่มี lot จาก &ldquo;{{ spec.source_stage }}&rdquo; ที่พร้อมรับช่วงต่อ &mdash; ต้องบันทึกขั้นก่อนหน้าให้เสร็จก่อน</div>
  {% else %}
  <div class="queue-banner active">มี <b>{{ source_lots|length }}</b> lot จาก &ldquo;{{ spec.source_stage }}&rdquo; รอคุณดำเนินการอยู่</div>
""" + FORM_ALERTS + """
  <form class="stack" method="post">
    <div class="field-group">
      <label>เลือก lot ต้นทาง ({{ spec.source_stage }})</label>
      <select name="source_lot">
        {% for lot in source_lots %}<option {% if form_values.get('source_lot')==lot %}selected{% endif %}>{{ lot }}</option>{% endfor %}
      </select>
    </div>
    {% for f in spec.fields %}
    <div class="field-group">
      <label>{{ f.label }}{% if f.optional %} <span style="font-weight:400">(ไม่บังคับ)</span>{% endif %}</label>
      {% if f.type == 'select' %}
      <select name="{{ f.name }}">{% for opt in f.options %}<option {% if form_values.get(f.name)==opt %}selected{% endif %}>{{ opt }}</option>{% endfor %}</select>
      {% elif f.type == 'select_other' %}
      <select name="{{ f.name }}" onchange="toggleOther(this)">
        <option value="">-- เลือก --</option>
        {% for opt in f.options %}<option {% if form_values.get(f.name)==opt %}selected{% endif %}>{{ opt }}</option>{% endfor %}
        <option value="อื่นๆ">อื่นๆ (ระบุเอง)</option>
      </select>
      <input type="text" name="{{ f.name }}_other" placeholder="ระบุ{{ f.label }}" class="other-input" style="display:none;margin-top:8px">
      {% elif f.type == 'multi' %}
      <div class="check-grid">
        {% for opt in f.options %}
        <label class="check-item"><input type="checkbox" name="{{ f.name }}" value="{{ opt }}"
          {% if opt in form_values.get(f.name,[]) %}checked{% endif %}>{{ opt }}</label>
        {% endfor %}
      </div>
      {% else %}
      <input type="{{ f.type }}" name="{{ f.name }}" value="{{ form_values.get(f.name,'') }}"
        {% if f.step %}step="{{ f.step }}"{% endif %} {% if not f.optional %}required{% endif %}>
      {% endif %}
      {% if f.hint %}<div class="hint">{{ f.hint }}</div>{% endif %}
    </div>
    {% endfor %}
    <button class="primary" type="submit">บันทึกลงบล็อกเชน</button>
  </form>
  {% endif %}

  <h3>ราคาตลาดอ้างอิง</h3>
""" + MARKET_STRIP + SIDEBAR_CLOSE + """
<script>
function toggleOther(select) {
  const otherInput = select.parentElement.querySelector('.other-input');
  if (!otherInput) return;
  const isOther = select.value === 'อื่นๆ';
  otherInput.style.display = isOther ? 'block' : 'none';
  otherInput.required = isOther;
}
</script>
"""

SUCCESS_TEMPLATE = BASE_STYLE + SIDEBAR_OPEN + """
  <div class="success-box">
    <h1>บันทึกสำเร็จ</h1>
    <p>lot <b>{{ lot_id }}</b> ถูกขุดและบันทึกลงบล็อกเชนแล้ว</p>
    <p class="mono-small">nonce: {{ nonce }} &middot; hash: {{ hash }}</p>
    {% if warnings %}
    <div class="alert warning" style="text-align:left"><b>คำเตือนคุณภาพ (บันทึกแล้ว แต่ควรตรวจสอบ):</b>
      <ul>{% for w in warnings %}<li>{{ w }}</li>{% endfor %}</ul>
    </div>
    {% endif %}
    <div class="qr-box">
      <img src="/qr/{{ lot_id }}.png" alt="QR code">
      <div class="hint">QR สำหรับ lot นี้ — สแกนเพื่อเปิดมุมมองผู้บริโภค</div>
    </div>
    <p style="margin-top:14px">
      <a class="link" href="/lot/{{ lot_id }}">รายละเอียด lot</a> &nbsp;|&nbsp;
      <a class="link" href="/trace/{{ lot_id }}">มุมมองผู้บริโภค</a> &nbsp;|&nbsp;
      <a class="link" href="{{ return_url }}">บันทึกอีกรายการ</a> &nbsp;|&nbsp;
      <a class="link" href="/">กลับแดชบอร์ด</a>
    </p>
  </div>
""" + SIDEBAR_CLOSE

ABOUT_TEMPLATE = BASE_STYLE + SIDEBAR_OPEN + """
  <div class="about-hero">
    <h1>Thai Arabica Chain</h1>
    <p>แพลตฟอร์มบล็อกเชนตรวจสอบย้อนกลับสำหรับห่วงโซ่อุปทานกาแฟอาราบิก้าไทย เชื่อมเกษตรกร โรงแปรรูป ผู้ส่งออก
      และผู้จำหน่าย เข้าด้วยกันด้วยบัญชีที่แก้ไขย้อนหลังไม่ได้ ให้ผู้บริโภคปลายทางตรวจสอบที่มาได้ตั้งแต่แปลงปลูกจนถึงถ้วยกาแฟ</p>
  </div>

  <h3>ปัญหาที่พบ</h3>
  <div class="card field">เกษตรกรรายย่อยขาดอำนาจต่อรองราคา เพราะไม่มีหลักฐานตรวจสอบย้อนกลับที่น่าเชื่อถือ
    ผู้บริโภคปลายทางไม่สามารถยืนยันแหล่งที่มา วิธีแปรรูป หรือความเป็นธรรมของราคาที่เกษตรกรได้รับ</div>

  <h3>แนวทางแก้ไข</h3>
  <div class="card field">บันทึกทุกขั้นตอนของห่วงโซ่อุปทาน (ปลูก &rarr; แปรรูป &rarr; ส่งออก &rarr; คั่ว) ลงบล็อกเชนแบบ
    permissioned พร้อมตรวจสอบข้อมูลตามมาตรฐานสากล (SCA, ISO 6346) และ QR code ให้ผู้บริโภคตรวจสอบเส้นทางได้ทันที</div>

  <h3>มาตรฐานที่ระบบตรวจสอบให้อัตโนมัติ</h3>
  <div class="card">
    <div class="roadmap-item"><span class="roadmap-tag">SCA</span> ความชื้นสารกาแฟ 10–12% — แจ้งเตือนเมื่อออกนอกช่วง</div>
    <div class="roadmap-item"><span class="roadmap-tag">SCA</span> คะแนน cupping &ge;80 = ติดป้าย Specialty Grade อัตโนมัติ</div>
    <div class="roadmap-item"><span class="roadmap-tag">Yield</span> อัตราแปรรูปเชอร์รี่&rarr;สารกาแฟ 12–25% — ตรวจความสมเหตุสมผลของน้ำหนัก</div>
    <div class="roadmap-item"><span class="roadmap-tag">ISO 6346</span> รูปแบบเลข container (อักษร 4 + เลข 7)</div>
    <div class="roadmap-item"><span class="roadmap-tag">Logic</span> ลำดับเวลา: คั่วต้องไม่ก่อนส่งออก, เก็บเกี่ยวต้องไม่อยู่ในอนาคต</div>
  </div>

  <h3>ผลลัพธ์ปัจจุบัน (ข้อมูลจากต้นแบบ)</h3>
  <div class="kpi-grid" style="grid-template-columns: repeat(4, 1fr)">
    <div class="kpi-card"><div class="kpi-value">{{ stats.lot_count }}</div><div class="kpi-label">Lot ที่ตรวจสอบย้อนกลับได้</div></div>
    <div class="kpi-card"><div class="kpi-value">{{ stats.region_count }}</div><div class="kpi-label">แหล่งปลูกที่เข้าร่วม</div></div>
    <div class="kpi-card"><div class="kpi-value">{{ stats.total_harvest_kg }}</div><div class="kpi-label">ผลผลิตสะสม (กก.)</div></div>
    <div class="kpi-card"><div class="kpi-value">4</div><div class="kpi-label">ประเภทโหนดในเครือข่าย</div></div>
  </div>

  <h3>แผนพัฒนาต่อไป (Roadmap)</h3>
  <div class="card">
    <div class="roadmap-item"><span class="roadmap-tag">Q3</span> เชื่อม API ราคาตลาดจริงแบบ real-time (ICE / Thai Coffee Association)</div>
    <div class="roadmap-item"><span class="roadmap-tag">Q3</span> ระบบสิทธิ์การเข้าถึงแยกตามบทบาท (role-based access control) พร้อมยืนยันตัวตน</div>
    <div class="roadmap-item"><span class="roadmap-tag">Q4</span> แอปมือถือรองรับการทำงาน offline สำหรับเกษตรกรพื้นที่ห่างไกล</div>
    <div class="roadmap-item"><span class="roadmap-tag">Q4</span> ย้ายจากโหนดจำลองสู่เครือข่าย permissioned จริงหลายองค์กร (Hyperledger Fabric)</div>
    <div class="roadmap-item"><span class="roadmap-tag">2027</span> จัดแนวข้อมูลตามมาตรฐาน GS1 EPCIS เพื่อเชื่อมระบบคู่ค้าต่างประเทศ</div>
    <div class="roadmap-item"><span class="roadmap-tag">2027</span> เชื่อมใบรับรองมาตรฐาน (Organic, Fair Trade, Rainforest Alliance) เข้ากับบล็อกเชนโดยตรง</div>
  </div>
""" + SIDEBAR_CLOSE


# ---------------------------------------------------------------- routes

@app.route("/")
def home():
    valid, message = coffee_chain.is_chain_valid()
    chart, _total = region_volumes()
    return render_template_string(
        HOME_TEMPLATE, chain=coffee_chain.chain, valid=valid, message=message,
        stage_meta=STAGE_META, market=MARKET_BASE, stats=kpi_stats(), activity=recent_activity(),
        network=network_status(), region_chart=chart, active_nav="home",
    )


@app.route("/verify")
def verify_page():
    results = coffee_chain.verify_detail()
    return render_template_string(
        VERIFY_TEMPLATE, results=results, all_valid=all(r["valid"] for r in results), active_nav="verify",
    )


@app.route("/api/verify")
def api_verify():
    results = coffee_chain.verify_detail()
    return jsonify({"valid": all(r["valid"] for r in results), "blocks": results})


@app.route("/about")
def about():
    return render_template_string(ABOUT_TEMPLATE, stats=kpi_stats(), active_nav="about")


@app.route("/api/market")
def api_market():
    state = tick_market()
    return jsonify({"price": state["price"], "updated": datetime.now().strftime("%H:%M:%S")})


@app.route("/export.csv")
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["index", "stage", "lot_id", "source_lot", "timestamp", "hash", "previous_hash", "data_json"])
    for b in coffee_chain.chain:
        writer.writerow([
            b.index, b.data.get("stage", ""), b.data.get("lot_id", ""), b.data.get("source_lot", ""),
            b.timestamp, b.hash, b.previous_hash, json.dumps(b.data, ensure_ascii=False),
        ])
    return Response(output.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=coffee_chain_export.csv"})


@app.route("/export.json")
def export_json():
    payload = json.dumps([b.to_dict() for b in coffee_chain.chain], ensure_ascii=False, indent=2)
    return Response(payload, mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=coffee_chain_export.json"})


@app.route("/qr/<lot_id>.png")
def qr_png(lot_id):
    if not block_by_lot(lot_id):
        abort(404)
    trace_url = request.host_url.rstrip("/") + "/trace/" + lot_id
    img = qrcode.make(trace_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


def _route_info(history):
    farm_gps, port_name = None, None
    for block in history:
        if block.data.get("stage") == "เกษตรกร" and block.data.get("gps"):
            farm_gps = parse_gps(block.data["gps"])
        if block.data.get("stage") == "ผู้ส่งออก" and block.data.get("destination_port") in PORT_COORDS:
            port_name = block.data["destination_port"]
    if farm_gps and port_name:
        plat, plon = PORT_COORDS[port_name]
        return round(haversine_km(farm_gps[0], farm_gps[1], plat, plon)), port_name
    return None, port_name


@app.route("/lot/<lot_id>")
def lot_detail(lot_id):
    history = get_lot_history(coffee_chain, lot_id)
    if not history:
        abort(404)
    distance, port_name = _route_info(history)
    return render_template_string(
        LOT_TEMPLATE, lot_id=lot_id, history=history, stage_meta=STAGE_META,
        route_distance_km=distance, port_name=port_name, active_nav="",
    )


@app.route("/trace/<lot_id>")
def trace_public(lot_id):
    history = get_lot_history(coffee_chain, lot_id)
    if not history:
        abort(404)
    valid, _msg = coffee_chain.is_chain_valid()
    distance, _port = _route_info(history)

    origin_name, altitude, cupping = None, None, None
    steps = []
    consumer_labels = {
        "farmer_name": "เกษตรกร/สหกรณ์", "gps": "พิกัดแปลง", "variety": "สายพันธุ์",
        "harvest_date": "วันที่เก็บเกี่ยว", "weight_kg": "น้ำหนักเชอร์รี่ (กก.)", "altitude_m": "ความสูง (ม.)",
        "process_method": "วิธีแปรรูป", "moisture_percent": "ความชื้น (%)", "output_weight_kg": "ได้สารกาแฟ (กก.)",
        "defect_count": "จำนวน defect", "cupping_score": "คะแนน cupping",
        "container_no": "เลข container", "ship_date": "วันที่ส่งออก", "destination_port": "ท่าเรือปลายทาง",
        "roast_date": "วันที่คั่ว", "roast_level": "ระดับการคั่ว", "best_before": "ควรบริโภคก่อน",
    }
    titles = {
        "เกษตรกร": "ปลูกและเก็บเกี่ยว", "โรงแปรรูป": "แปรรูปเป็นสารกาแฟ",
        "ผู้ส่งออก": "ส่งออกไปตลาดโลก", "ผู้จำหน่าย": "คั่วและบรรจุ",
    }
    for block in history:
        d = block.data
        stage = d.get("stage", "")
        if stage == "เกษตรกร":
            origin_name = d.get("farmer_name")
            altitude = d.get("altitude_m")
        if stage == "โรงแปรรูป" and d.get("cupping_score"):
            cupping = d["cupping_score"]
        rows = []
        chips = []
        for key, value in d.items():
            if key in ("stage", "lot_id", "source_lot", "grade"):
                continue
            if key in ("certifications", "export_certs") and isinstance(value, list):
                chips.extend(value)
                continue
            rows.append((consumer_labels.get(key, key), ", ".join(value) if isinstance(value, list) else value))
        if d.get("grade"):
            chips.append(d["grade"])
        steps.append({
            "stage_en": STAGE_META.get(stage, {}).get("en", stage),
            "title": titles.get(stage, stage), "rows": rows, "chips": chips,
        })

    return render_template_string(
        TRACE_TEMPLATE, lot_id=lot_id, valid=valid, steps=steps,
        origin_name=origin_name, altitude=altitude, cupping=cupping,
        route_distance_km=distance, latest_hash=history[-1].hash,
    )


@app.route("/farmer", methods=["GET", "POST"])
def farmer():
    if request.method == "GET":
        return render_template_string(
            FARMER_FORM_TEMPLATE, regions=GROWING_REGIONS, market=MARKET_BASE,
            certifications=CERTIFICATIONS, form_values={}, errors=[], active_nav="farmer",
        )

    data, errors, warnings = validate_farmer_submission(request.form)
    if errors:
        form_values = dict(request.form)
        form_values["certifications"] = request.form.getlist("certifications")
        return render_template_string(
            FARMER_FORM_TEMPLATE, regions=GROWING_REGIONS, market=MARKET_BASE,
            certifications=CERTIFICATIONS, form_values=form_values, errors=errors, active_nav="farmer",
        ), 400

    lot_id = next_lot_id("FARM", "เกษตรกร")
    payload = {"stage": "เกษตรกร", "lot_id": lot_id}
    payload.update(data)
    block = coffee_chain.add_block(payload)
    coffee_chain.save_to_file(CHAIN_FILE)
    return redirect(url_for("submit_success", lot_id=lot_id, nonce=block.nonce, hash=block.hash,
                            return_url="/farmer", w=warnings))


@app.route("/node/<node_key>", methods=["GET", "POST"])
def node(node_key):
    spec = FIELD_SPECS.get(node_key)
    if not spec:
        abort(404)
    source_lots = available_lots(spec["source_stage"])

    if request.method == "GET":
        return render_template_string(
            NODE_FORM_TEMPLATE, spec=spec, source_lots=source_lots, stage_meta=STAGE_META,
            market=MARKET_BASE, form_values={}, errors=[], active_nav=node_key,
        )

    source_lot = request.form.get("source_lot")
    if source_lot not in source_lots:
        abort(400)
    source_block = block_by_lot(source_lot)

    data, errors, warnings = validate_node_submission(spec, request.form, source_block)
    if errors:
        form_values = dict(request.form)
        for f in spec["fields"]:
            if f["type"] == "multi":
                form_values[f["name"]] = request.form.getlist(f["name"])
        return render_template_string(
            NODE_FORM_TEMPLATE, spec=spec, source_lots=source_lots, stage_meta=STAGE_META,
            market=MARKET_BASE, form_values=form_values, errors=errors, active_nav=node_key,
        ), 400

    lot_id = next_lot_id(spec["prefix"], spec["stage_name"])
    payload = {"stage": spec["stage_name"], "lot_id": lot_id, "source_lot": source_lot}
    payload.update(data)
    block = coffee_chain.add_block(payload)
    coffee_chain.save_to_file(CHAIN_FILE)
    return redirect(url_for("submit_success", lot_id=lot_id, nonce=block.nonce, hash=block.hash,
                            return_url=f"/node/{node_key}", w=warnings))


@app.route("/success")
def submit_success():
    return render_template_string(
        SUCCESS_TEMPLATE,
        lot_id=request.args.get("lot_id"), nonce=request.args.get("nonce"),
        hash=request.args.get("hash"), return_url=request.args.get("return_url", "/"),
        warnings=request.args.getlist("w"), active_nav="",
    )


if __name__ == "__main__":
    # ค่าเริ่มต้นปลอดภัยสำหรับ deploy: debug ปิด, bind ทุก interface, พอร์ตอ่านจาก env (Railway/Render ส่ง PORT มาให้)
    port = int(os.environ.get("PORT", 5050))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
