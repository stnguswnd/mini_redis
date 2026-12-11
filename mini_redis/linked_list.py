"""노드 참조를 알면 삽입·삭제·이동이 O(1)인 이중 연결 리스트."""


class Node:
    """data와 양방향 링크를 저장한다. owner는 잘못된 노드 조작을 막는다."""

    __slots__ = ("prev", "next", "data", "owner")

    def __init__(self, data):
        self.prev = None
        self.next = None
        self.data = data
        self.owner = None


class DoublyLinkedList:
    """head/tail을 유지하므로 양 끝에 접근할 때 순회하지 않는다."""

    def __init__(self):
        self.head = None
        self.tail = None
        self._size = 0

    def size(self):
        return self._size

    def insert_front(self, data):
        """새 노드를 앞에 삽입하고, 이후 O(1) 조작에 쓸 참조를 반환한다."""
        node = Node(data)
        node.owner = self
        node.next = self.head
        if self.head is None:
            self.tail = node
        else:
            self.head.prev = node
        self.head = node
        self._size += 1
        return node

    def insert_back(self, data):
        """새 노드를 뒤에 삽입하고 노드 참조를 반환한다."""
        node = Node(data)
        node.owner = self
        node.prev = self.tail
        if self.tail is None:
            self.head = node
        else:
            self.tail.next = node
        self.tail = node
        self._size += 1
        return node

    def remove_front(self):
        """앞 노드를 삭제해 data를 반환한다. 빈 리스트면 None."""
        return None if self.head is None else self.remove_node(self.head)

    def remove_back(self):
        """뒤 노드를 삭제해 data를 반환한다. 빈 리스트면 None."""
        return None if self.tail is None else self.remove_node(self.tail)

    def remove_node(self, node):
        """이웃 링크만 바꾼다. 노드 검색을 하지 않으므로 O(1)."""
        if node.owner is not self:
            raise ValueError("node does not belong to this list")
        if node.prev is None:
            self.head = node.next
        else:
            node.prev.next = node.next
        if node.next is None:
            self.tail = node.prev
        else:
            node.next.prev = node.prev
        node.prev = None
        node.next = None
        node.owner = None
        self._size -= 1
        return node.data

    def move_to_front(self, node):
        """노드 객체를 재사용해 앞으로 이동한다. 검색·새 노드 생성 없음."""
        if node.owner is not self:
            raise ValueError("node does not belong to this list")
        if node is self.head:
            return
        self.remove_node(node)
        node.owner = self
        node.next = self.head
        self.head.prev = node
        self.head = node
        self._size += 1

    def __iter__(self):
        node = self.head
        while node is not None:
            yield node.data
            node = node.next
