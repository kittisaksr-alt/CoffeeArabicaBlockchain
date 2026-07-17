# Thai Arabica Chain ☕

**ระบบบล็อกเชนตรวจสอบย้อนกลับสำหรับห่วงโซ่อุปทานกาแฟอาราบิก้าไทย**
Blockchain traceability platform for the Thai Arabica coffee supply chain — from farm to cup.

> ต้นแบบ (prototype) เพื่อการศึกษาและนำเสนอแนวคิด — ข้อมูลราคา/สถานะโหนดเป็นการจำลอง

---

## ความสามารถหลัก (Features)

**บล็อกเชน**
- Proof-of-work mining (SHA-256, ปรับ difficulty ได้)
- ตรวจสอบความถูกต้องรายบล็อก 3 เงื่อนไข: hash ตรง / เชื่อมเชนถูกต้อง / ผ่าน proof-of-work
- บันทึกถาวรลงไฟล์ JSON — ปิดเปิดเซิร์ฟเวอร์ข้อมูลไม่หาย
- ส่งออกข้อมูลทั้งเชนเป็น CSV / JSON

**ห่วงโซ่อุปทาน 4 ขั้น**
- เกษตรกร → โรงแปรรูป → ผู้ส่งออก → ผู้จำหน่าย
- ทุก lot อ้างอิงกลับถึงต้นทาง (source_lot) ตรวจสอบย้อนกลับได้ครบเส้นทาง
- ระบบกัน lot ถูกใช้ซ้ำ (แต่ละ lot รับช่วงต่อได้ครั้งเดียว)

**ตรวจสอบข้อมูลตามมาตรฐานสากล**
- ความชื้นสารกาแฟ 10–12% ตามมาตรฐาน SCA (แจ้งเตือนเมื่อออกนอกช่วง)
- คะแนน cupping ≥ 80 ติดป้าย Specialty Grade อัตโนมัติ
- อัตราแปรรูปเชอร์รี่→สารกาแฟ 12–25% (ตรวจความสมเหตุสมผลของน้ำหนัก)
- เลข container ตามรูปแบบ ISO 6346
- ตรวจลำดับเวลา: วันคั่วต้องไม่ก่อนวันส่งออก, วันเก็บเกี่ยวต้องไม่อยู่ในอนาคต

**ผู้บริโภค**
- QR code ต่อ lot — สแกนแล้วเปิดหน้า timeline สวยงามแบบ mobile-first
- แสดงแหล่งปลูก ความสูง ใบรับรอง ระยะทางขนส่ง (คำนวณ haversine จาก GPS จริง)

**Interface 2 เวอร์ชันในโค้ดเดียว**
- **Desktop**: sidebar dashboard พร้อม KPI, กราฟผลผลิต, live ticker, ตารางค้นหาได้
- **Mobile**: แถบบนติดหนึบ + แท็บนำทางด้านล่างแบบแอปมือถือ + ปุ่มขนาดสัมผัสง่าย
- ธีมหรู 2 แบบสลับได้: **Burgundy & Gold** / **Imperial Purple & Champagne**

---

## เริ่มใช้งาน (Quick Start)

```bash
# 1. Clone
git clone https://github.com/YOUR_USERNAME/coffee-blockchain.git
cd coffee-blockchain

# 2. ติดตั้ง dependencies
pip install -r requirements.txt

# 3. รัน
python app.py

# 4. เปิดเบราว์เซอร์
#    http://localhost:5050
```

ตัวแปรแวดล้อม (ไม่บังคับ):

| ตัวแปร | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `PORT` | `5050` | พอร์ตของเว็บเซิร์ฟเวอร์ |
| `FLASK_DEBUG` | `0` | ตั้ง `1` เพื่อเปิด debug/auto-reload ตอนพัฒนา |

---

## Deploy ขึ้น Cloud

### Railway (แนะนำ)
1. Push โปรเจ็คขึ้น GitHub
2. เข้า [railway.app](https://railway.app) → New Project → Deploy from GitHub repo
3. Railway อ่าน `Procfile` และ `requirements.txt` อัตโนมัติ — ได้ URL สาธารณะทันที

### Render
1. เข้า [render.com](https://render.com) → New Web Service → เชื่อม GitHub repo
2. Build command: `pip install -r requirements.txt`
3. Start command: `python app.py`

---

## โครงสร้างโปรเจ็ค

```
coffee-blockchain/
├── app.py               # เว็บแอป Flask: dashboard, ฟอร์ม 4 โหนด, หน้าผู้บริโภค, API
├── blockchain.py        # แกนบล็อกเชน: Block, Blockchain, mining, verification
├── qr_generator.py      # สร้าง QR code + ไล่ประวัติ lot + demo chain
├── demo.py              # สาธิต: ขุดบล็อก + ทดลองปลอมแปลงข้อมูล
├── network.py           # สาธิต: หลายโหนด + ตรวจจับการปลอมแปลง + ซิงก์เชน
├── persistence_demo.py  # สาธิต: บันทึก/โหลดเชนจากไฟล์
├── requirements.txt
├── Procfile             # สำหรับ Railway/Render
└── README.md
```

## เส้นทางหลัก (Routes)

| Path | ความหมาย |
|---|---|
| `/` | แดชบอร์ด: KPI, กราฟ, ticker, ตารางบล็อก |
| `/farmer` `/node/mill` `/node/exporter` `/node/roaster` | ฟอร์มบันทึกของแต่ละโหนด |
| `/lot/<lot_id>` | รายละเอียดเชิงเทคนิคของ lot + QR |
| `/trace/<lot_id>` | หน้าผู้บริโภค (ปลายทางของ QR) |
| `/verify` | ตรวจสอบความถูกต้องรายบล็อก |
| `/qr/<lot_id>.png` | รูป QR ของ lot |
| `/export.csv` `/export.json` | ส่งออกข้อมูลทั้งเชน |
| `/api/market` `/api/verify` | JSON API |

---

## มาตรฐานอ้างอิง

- [SCA — Specialty Coffee Association grading](https://sca.coffee) (ความชื้น 10–12%, cupping ≥80 = specialty)
- [FAO — Green coffee classification](https://www.fao.org/4/x6939e/x6939e13.htm)
- ISO 6346 — รูปแบบหมายเลขตู้คอนเทนเนอร์
- แนวคิดจากแพลตฟอร์มจริง: IBM Food Trust / Farmer Connect, Bext360

## ข้อจำกัดของต้นแบบ

- ราคาตลาดเป็น snapshot + จำลองการขยับ (ไม่ใช่ live feed) — ระบุชัดใน UI
- สถานะโหนดเป็นการจำลอง (โหนดจริงต้องใช้เครือข่าย permissioned เช่น Hyperledger Fabric)
- ยังไม่มีระบบยืนยันตัวตน/สิทธิ์ผู้ใช้ (อยู่ใน roadmap)

## License

MIT
