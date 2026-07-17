import hashlib
import json
from datetime import datetime


class Block:
    def __init__(self, index, timestamp, data, previous_hash):
        self.index = index
        self.timestamp = timestamp
        self.data = data
        self.previous_hash = previous_hash
        self.nonce = 0
        self.hash = self.calculate_hash()

    def calculate_hash(self):
        block_content = (
            f"{self.index}{self.timestamp}{json.dumps(self.data, sort_keys=True)}"
            f"{self.previous_hash}{self.nonce}"
        )
        return hashlib.sha256(block_content.encode()).hexdigest()

    def mine_block(self, difficulty):
        target = "0" * difficulty
        while self.hash[:difficulty] != target:
            self.nonce += 1
            self.hash = self.calculate_hash()

    def to_dict(self):
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
            "hash": self.hash,
        }

    @staticmethod
    def from_dict(block_data):
        block = Block(block_data["index"], block_data["timestamp"], block_data["data"], block_data["previous_hash"])
        block.nonce = block_data["nonce"]
        block.hash = block_data["hash"]
        return block

    def __repr__(self):
        return (
            f"Block #{self.index}\n"
            f"  เวลา       : {self.timestamp}\n"
            f"  ข้อมูล      : {self.data}\n"
            f"  hash ก่อนหน้า : {self.previous_hash}\n"
            f"  nonce      : {self.nonce}\n"
            f"  hash       : {self.hash}"
        )


class Blockchain:
    def __init__(self, difficulty=4):
        self.difficulty = difficulty
        self.chain = [self._create_genesis_block()]

    def _create_genesis_block(self):
        return Block(0, str(datetime.now()), {"info": "Genesis Block - Thai Arabica Coffee Chain"}, "0")

    def get_latest_block(self):
        return self.chain[-1]

    def add_block(self, data):
        previous_block = self.get_latest_block()
        new_block = Block(len(self.chain), str(datetime.now()), data, previous_block.hash)
        new_block.mine_block(self.difficulty)
        self.chain.append(new_block)
        return new_block

    def is_chain_valid(self):
        for i in range(1, len(self.chain)):
            current = self.chain[i]
            previous = self.chain[i - 1]

            if current.hash != current.calculate_hash():
                return False, f"Block #{current.index} ถูกแก้ไข ข้อมูลไม่ตรงกับ hash เดิม"

            if current.hash[: self.difficulty] != "0" * self.difficulty:
                return False, f"Block #{current.index} hash ไม่ผ่านเงื่อนไข proof-of-work"

            if current.previous_hash != previous.hash:
                return False, f"Block #{current.index} หลุดจากเชน (previous_hash ไม่ตรงกับ Block #{previous.index})"

        return True, "เชนถูกต้องทั้งหมด"

    def verify_detail(self):
        """ตรวจสอบรายบล็อก คืน list ของผลตรวจ ใช้แสดงใน integrity check UI"""
        results = []
        for i, block in enumerate(self.chain):
            checks = {"hash_ok": block.hash == block.calculate_hash()}
            if i == 0:
                checks["link_ok"] = block.previous_hash == "0"
                checks["pow_ok"] = True
            else:
                checks["link_ok"] = block.previous_hash == self.chain[i - 1].hash
                checks["pow_ok"] = block.hash[: self.difficulty] == "0" * self.difficulty
            results.append({
                "index": block.index,
                "lot_id": block.data.get("lot_id", "-") if isinstance(block.data, dict) else "-",
                "stage": block.data.get("stage", "genesis") if isinstance(block.data, dict) else "-",
                "hash": block.hash,
                "hash_ok": checks["hash_ok"],
                "link_ok": checks["link_ok"],
                "pow_ok": checks["pow_ok"],
                "valid": all(checks.values()),
            })
        return results

    def save_to_file(self, filepath):
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump([block.to_dict() for block in self.chain], f, ensure_ascii=False, indent=2)

    @classmethod
    def load_from_file(cls, filepath, difficulty=4):
        blockchain = cls.__new__(cls)
        blockchain.difficulty = difficulty
        with open(filepath, "r", encoding="utf-8") as f:
            blocks_data = json.load(f)
        blockchain.chain = [Block.from_dict(block_data) for block_data in blocks_data]
        return blockchain
