import copy

from blockchain import Blockchain


class Node:
    def __init__(self, name, blockchain):
        self.name = name
        self.blockchain = blockchain


def build_reference_chain():
    chain = Blockchain(difficulty=4)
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
    return chain


def sync_network(nodes):
    print("\n=== ตรวจสอบเชนของแต่ละโหนด ===")
    reference_chain = None
    for node in nodes:
        valid, message = node.blockchain.is_chain_valid()
        print(f"{node.name}: valid={valid} -> {message}")
        if valid and reference_chain is None:
            reference_chain = node.blockchain.chain

    print("\n=== ซิงก์เครือข่าย (โหนดที่เชนเสียจะดึงเชนที่ถูกต้องจากเพื่อนโหนดมาแทน) ===")
    for node in nodes:
        valid, _ = node.blockchain.is_chain_valid()
        if not valid:
            node.blockchain.chain = copy.deepcopy(reference_chain)
            print(f"{node.name}: ซิงก์เชนใหม่จากเพื่อนโหนดเรียบร้อย")
        else:
            print(f"{node.name}: เชนถูกต้องอยู่แล้ว ไม่ต้องซิงก์")


if __name__ == "__main__":
    base_chain = build_reference_chain()

    farmer_node = Node("โหนดเกษตรกร", copy.deepcopy(base_chain))
    mill_node = Node("โหนดโรงแปรรูป", copy.deepcopy(base_chain))
    exporter_node = Node("โหนดผู้ส่งออก", copy.deepcopy(base_chain))
    nodes = [farmer_node, mill_node, exporter_node]

    print(">>> ทุกโหนดเริ่มต้นด้วยเชนเดียวกัน (ซิงก์กันอยู่)")
    sync_network(nodes)

    print("\n>>> มีคนพยายามปลอมแปลงข้อมูลที่ 'โหนดผู้ส่งออก' (แก้ weight_kg โดยไม่ขุดใหม่)")
    exporter_node.blockchain.chain[1].data["weight_kg"] = 99999

    sync_network(nodes)
