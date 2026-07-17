from blockchain import Blockchain

CHAIN_FILE = "coffee_chain.json"

print(">>> ขั้นที่ 1: สร้างเชนใหม่แล้วบันทึกลงไฟล์ (จำลอง 'โหนดหนึ่งบันทึกข้อมูล')\n")

coffee_chain = Blockchain(difficulty=3)
coffee_chain.add_block({
    "stage": "เกษตรกร",
    "lot_id": "FARM-2026-001",
    "gps": "19.9105,99.2626",
    "variety": "Catimor",
    "harvest_date": "2026-01-15",
    "weight_kg": 500,
})
coffee_chain.add_block({
    "stage": "โรงแปรรูป",
    "lot_id": "MILL-2026-001",
    "source_lot": "FARM-2026-001",
    "process_method": "washed",
    "output_weight_kg": 100,
})

coffee_chain.save_to_file(CHAIN_FILE)
print(f"บันทึกเชน ({len(coffee_chain.chain)} บล็อก) ลงไฟล์ '{CHAIN_FILE}' แล้ว")

# ลบตัวแปรในหน่วยความจำทิ้ง จำลองว่าโปรแกรมปิดไปแล้ว
del coffee_chain

print("\n>>> ขั้นที่ 2: 'ปิดโปรแกรม' แล้วเปิดใหม่ โหลดเชนกลับจากไฟล์ (ไม่มีข้อมูลใน RAM หลงเหลือ)\n")

reloaded_chain = Blockchain.load_from_file(CHAIN_FILE, difficulty=3)
print(f"โหลดเชนกลับมาได้ {len(reloaded_chain.chain)} บล็อก จากไฟล์")

valid, message = reloaded_chain.is_chain_valid()
print(f"ตรวจสอบเชนที่โหลดมา: valid={valid} -> {message}\n")

for block in reloaded_chain.chain:
    print(block)
    print()
