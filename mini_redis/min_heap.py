"""고정 길이 배열의 인덱스를 조작하는 최소 힙. heapq 사용 없음."""


class MinHeap:
    """비교 가능한 값 또는 (expire_at, key) 등의 튜플을 저장한다."""

    def __init__(self):
        self._items = [None] * 8
        self._size = 0

    def size(self):
        return self._size

    def peek(self):
        return None if self._size == 0 else self._items[0]

    def push(self, item):
        """맨 뒤에 배치한 뒤 부모보다 작은 동안 위로 올린다."""
        if self._size == len(self._items):
            expanded = [None] * (len(self._items) * 2)
            for index in range(self._size):
                expanded[index] = self._items[index]
            self._items = expanded
        self._items[self._size] = item
        self._size += 1
        self._heapify_up(self._size - 1)

    def pop(self):
        """최솟값을 반환하고 마지막 원소를 루트로 옮겨 순서를 복원한다."""
        if self._size == 0:
            return None
        result = self._items[0]
        self._size -= 1
        self._items[0] = self._items[self._size]
        self._items[self._size] = None
        if self._size:
            self._heapify_down(0)
        return result

    def _heapify_up(self, index):
        while index > 0:
            parent = (index - 1) // 2
            if self._items[parent] <= self._items[index]:
                break
            self._items[parent], self._items[index] = (
                self._items[index], self._items[parent]
            )
            index = parent

    def _heapify_down(self, index):
        while 2 * index + 1 < self._size:
            child = 2 * index + 1
            right = child + 1
            if right < self._size and self._items[right] < self._items[child]:
                child = right
            if self._items[index] <= self._items[child]:
                break
            self._items[index], self._items[child] = (
                self._items[child], self._items[index]
            )
            index = child
