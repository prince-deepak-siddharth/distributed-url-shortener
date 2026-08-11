import hashlib

class ShardedNoSQLMock:
    def __init__(self, num_shards: int = 16):
        self.num_shards = num_shards
        # In-memory dictionaries acting as shards
        self.shards = [{} for _ in range(num_shards)]

    def _get_shard_index(self, key: str) -> int:
        # Hash the alias to determine shard
        hash_val = int(hashlib.md5(key.encode()).hexdigest(), 16)
        return hash_val % self.num_shards

    def get(self, key: str) -> str | None:
        shard_idx = self._get_shard_index(key)
        return self.shards[shard_idx].get(key)

    def set(self, key: str, value: str) -> None:
        shard_idx = self._get_shard_index(key)
        self.shards[shard_idx][key] = value

db = ShardedNoSQLMock()
