import time

from blockchain import Blockchain

coffee_chain = Blockchain(difficulty=5)


def add_and_report(data):
    start = time.time()
    block = coffee_chain.add_block(data)
    elapsed = time.time() - start
    print(f"[ขุดสำเร็จ] {data['stage']} -> nonce={block.nonce}, ใช้เวลา {elapsed:.3f} วินาที")
    return block


# เกษตรกร: ข้อมูล on-chain สั้นๆ + document_hash อ้างอิงไฟล์ที่เก็บแยกไว้ (off-chain)
add_and_report({
    "stage": "เกษตรกร",
    "lot_id": "FARM-2026-001",
    "gps": "19.9105,99.2626",
    "variety": "Catimor",
    "harvest_date": "2026-01-15",
    "weight_kg": 500,
    "document_hash": "a1b2c3...",  # อ้างอิงไฟล์ใบรับรอง organic ที่เก็บไว้ off-chain
})

# โรงแปรรูป: อ้างอิงกลับไปยัง lot จากเกษตรกร
add_and_report({
    "stage": "โรงแปรรูป",
    "lot_id": "MILL-2026-001",
    "source_lot": "FARM-2026-001",
    "process_method": "washed",
    "moisture_percent": 11.5,
    "output_weight_kg": 100,
})

# ผู้ส่งออก: อ้างอิงกลับไปยัง lot จากโรงแปรรูป
add_and_report({
    "stage": "ผู้ส่งออก",
    "lot_id": "EXPORT-2026-001",
    "source_lot": "MILL-2026-001",
    "container_no": "TCLU1234567",
    "ship_date": "2026-03-01",
    "destination_port": "Rotterdam",
})

# ผู้จำหน่าย: อ้างอิงกลับไปยัง lot จากผู้ส่งออก
add_and_report({
    "stage": "ผู้จำหน่าย",
    "lot_id": "ROAST-2026-001",
    "source_lot": "EXPORT-2026-001",
    "roast_date": "2026-03-20",
    "roast_level": "medium",
})

print()

print("=== เชนทั้งหมดตอนนี้ ===\n")
for block in coffee_chain.chain:
    print(block)
    print()

valid, message = coffee_chain.is_chain_valid()
print(f"[ก่อนปลอมแปลง] เชนถูกต้องหรือไม่: {valid} -> {message}")

# ลองปลอมแปลงข้อมูล: แก้น้ำหนักผลผลิตของเกษตรกรให้มากขึ้น
print("\n>>> ลองแก้ไขข้อมูล Block #1 (weight_kg จาก 500 เป็น 5000) แบบไม่ผ่านระบบ...\n")
coffee_chain.chain[1].data["weight_kg"] = 5000

valid, message = coffee_chain.is_chain_valid()
print(f"[หลังปลอมแปลง] เชนถูกต้องหรือไม่: {valid} -> {message}")
