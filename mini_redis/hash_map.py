"""직접 계산한 문자열 해시와 연결 리스트 체이닝을 사용하는 해시맵."""

from .linked_list import DoublyLinkedList


class HashMap:
    """문자열 키 전용 해시맵. 내장 dict/set/hash는 사용하지 않는다."""

    def __init__(self, capacity=8):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self._buckets = [None] * capacity
        self._size = 0

    @property
    def capacity(self):
        return len(self._buckets)

    @staticmethod
    def _hash(key):
        """UTF-8 바이트를 131진 다항식으로 누적하고 64비트로 제한한다."""
        value = 0
        for byte in key.encode("utf-8"):
            value = (value * 131 + byte) & 0xFFFFFFFFFFFFFFFF
        return value

    def _find_node(self, key):
        bucket = self._buckets[self._hash(key) % self.capacity]
        node = None if bucket is None else bucket.head
        while node is not None:
            if node.data[0] == key:
                return node
            node = node.next
        return None

    def put(self, key, value):
        """기존 키를 갱신하거나 새 키를 삽입한다. 새 키일 때만 True."""
        node = self._find_node(key)
        if node is not None:
            node.data = (key, value)
            return False
        self._insert_new(key, value)
        # 나눗셈 없이 load factor > 0.75를 판정한다.
        if self._size * 4 > self.capacity * 3:
            self._resize()
        return True

    def _insert_new(self, key, value):
        index = self._hash(key) % self.capacity
        if self._buckets[index] is None:
            self._buckets[index] = DoublyLinkedList()
        self._buckets[index].insert_back((key, value))
        self._size += 1

    def _resize(self):
        """용량을 두 배로 늘린 뒤 바뀐 나머지 연산으로 모든 키를 재배치."""
        old_buckets = self._buckets
        self._buckets = [None] * (len(old_buckets) * 2)
        self._size = 0
        for bucket in old_buckets:
            if bucket is not None:
                for key, value in bucket:
                    self._insert_new(key, value)

    def get(self, key, default=None):
        node = self._find_node(key)
        return default if node is None else node.data[1]

    def contains(self, key):
        return self._find_node(key) is not None

    def remove(self, key):
        """키를 찾아 체인에서 삭제한다. 삭제 여부를 반환한다."""
        node = self._find_node(key)
        if node is None:
            return False
        index = self._hash(key) % self.capacity
        bucket = self._buckets[index]
        bucket.remove_node(node)
        if bucket.size() == 0:
            self._buckets[index] = None
        self._size -= 1
        return True

    def keys(self):
        """키를 순서 보장 없이 순회한다. 별도 내장 컬렉션을 만들지 않는다."""
        for bucket in self._buckets:
            if bucket is not None:
                for key, _ in bucket:
                    yield key

    def size(self):
        return self._size
