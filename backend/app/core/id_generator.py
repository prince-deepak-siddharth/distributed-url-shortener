import time
import threading

class SnowflakeGenerator:
    """
    Twitter Snowflake algorithm for 64-bit ID generation.
    1 bit sign, 41 bits timestamp, 5 bits datacenter_id, 5 bits machine_id, 12 bits sequence.
    """
    def __init__(self, datacenter_id: int, machine_id: int, custom_epoch: int = 1609459200000):
        # custom_epoch default: 2021-01-01T00:00:00Z
        self.datacenter_id = datacenter_id
        self.machine_id = machine_id
        self.custom_epoch = custom_epoch

        self.datacenter_id_bits = 5
        self.machine_id_bits = 5
        self.sequence_bits = 12

        self.max_datacenter_id = -1 ^ (-1 << self.datacenter_id_bits)
        self.max_machine_id = -1 ^ (-1 << self.machine_id_bits)

        if self.datacenter_id > self.max_datacenter_id or self.datacenter_id < 0:
            raise ValueError(f"datacenter_id must be between 0 and {self.max_datacenter_id}")
        if self.machine_id > self.max_machine_id or self.machine_id < 0:
            raise ValueError(f"machine_id must be between 0 and {self.max_machine_id}")

        self.machine_id_shift = self.sequence_bits
        self.datacenter_id_shift = self.sequence_bits + self.machine_id_bits
        self.timestamp_left_shift = self.sequence_bits + self.machine_id_bits + self.datacenter_id_bits
        self.sequence_mask = -1 ^ (-1 << self.sequence_bits)

        self.last_timestamp = -1
        self.sequence = 0
        self.lock = threading.Lock()

    def _gen_timestamp(self) -> int:
        return int(time.time() * 1000)

    def generate(self) -> int:
        with self.lock:
            timestamp = self._gen_timestamp()

            if timestamp < self.last_timestamp:
                raise Exception("Clock moved backwards. Refusing to generate id.")

            if timestamp == self.last_timestamp:
                self.sequence = (self.sequence + 1) & self.sequence_mask
                if self.sequence == 0:
                    # Sequence exhausted, wait for next millisecond
                    while timestamp <= self.last_timestamp:
                        timestamp = self._gen_timestamp()
            else:
                self.sequence = 0

            self.last_timestamp = timestamp

            return ((timestamp - self.custom_epoch) << self.timestamp_left_shift) | \
                   (self.datacenter_id << self.datacenter_id_shift) | \
                   (self.machine_id << self.machine_id_shift) | \
                   self.sequence
