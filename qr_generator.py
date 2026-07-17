import os

import qrcode

from blockchain import Blockchain

TRACE_BASE_URL = "http://localhost:5050/trace"


def build_demo_chain():
    chain = Blockchain(difficulty=3)
    chain.add_block({
        "stage": "เกษตรกร",
        "lot_id": "FARM-2026-001",
        "gps": "19.9105,99.2626",
        "variety": "Catimor",
        "harvest_date": "2026-01-15",
        "weight_kg": 500,
    })
    chain.add_block({
        "stage": "โรงแปรรูป",
        "lot_id": "MILL-2026-001",
        "source_lot": "FARM-2026-001",
        "process_method": "washed",
        "output_weight_kg": 100,
    })
    chain.add_block({
        "stage": "ผู้ส่งออก",
        "lot_id": "EXPORT-2026-001",
        "source_lot": "MILL-2026-001",
        "container_no": "TCLU1234567",
    })
    chain.add_block({
        "stage": "ผู้จำหน่าย",
        "lot_id": "ROAST-2026-001",
        "source_lot": "EXPORT-2026-001",
        "roast_date": "2026-03-20",
        "roast_level": "medium",
    })
    return chain


def get_lot_history(chain, lot_id):
    """ไล่ย้อนจาก lot_id ปลายทาง กลับไปยัง source_lot ทีละขั้น จนถึงต้นทาง"""
    blocks_by_lot = {
        block.data["lot_id"]: block
        for block in chain.chain
        if isinstance(block.data, dict) and "lot_id" in block.data
    }

    history = []
    current_id = lot_id
    while current_id and current_id in blocks_by_lot:
        block = blocks_by_lot[current_id]
        history.append(block)
        current_id = block.data.get("source_lot")

    history.reverse()
    return history


def generate_qr(lot_id, output_dir="qr_codes"):
    os.makedirs(output_dir, exist_ok=True)
    url = f"{TRACE_BASE_URL}/{lot_id}"
    img = qrcode.make(url)
    path = os.path.join(output_dir, f"{lot_id}.png")
    img.save(path)
    return path, url


if __name__ == "__main__":
    coffee_chain = build_demo_chain()

    valid, message = coffee_chain.is_chain_valid()
    print(f"เชนถูกต้องหรือไม่: {valid} -> {message}\n")

    final_lot = "ROAST-2026-001"
    qr_path, qr_url = generate_qr(final_lot)
    print(f"สร้าง QR code สำหรับ lot '{final_lot}' แล้ว")
    print(f"  ไฟล์ : {qr_path}")
    print(f"  ลิงก์ที่ QR ชี้ไป (ตัวอย่าง) : {qr_url}\n")

    print(f"=== ประวัติที่ผู้บริโภคจะเห็นเมื่อสแกน QR ของ lot '{final_lot}' ===\n")
    for step, block in enumerate(get_lot_history(coffee_chain, final_lot), start=1):
        print(f"ขั้นที่ {step}: {block.data['stage']} (lot_id={block.data['lot_id']})")
        for key, value in block.data.items():
            if key not in ("stage", "lot_id"):
                print(f"    {key}: {value}")
        print()
