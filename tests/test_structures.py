"""포인터 불변식, 실제 해시 충돌/리사이즈, 힙 정렬을 검증한다."""

import random
import unittest

from mini_redis.hash_map import HashMap
from mini_redis.linked_list import DoublyLinkedList
from mini_redis.min_heap import MinHeap


class LinkedListTests(unittest.TestCase):
    def assert_links(self, linked, expected):
        self.assertEqual(tuple(linked), expected)
        self.assertEqual(linked.size(), len(expected))
        node = linked.head
        previous = None
        for value in expected:
            self.assertIsNotNone(node)
            self.assertEqual(node.data, value)
            self.assertIs(node.prev, previous)
            self.assertIs(node.owner, linked)
            previous, node = node, node.next
        self.assertIsNone(node)
        self.assertIs(linked.tail, previous)
        if linked.head is not None:
            self.assertIsNone(linked.head.prev)
            self.assertIsNone(linked.tail.next)

    def test_all_operations_and_identity(self):
        linked = DoublyLinkedList()
        self.assertIsNone(linked.remove_front())
        self.assertIsNone(linked.remove_back())
        a = linked.insert_front("a")
        b = linked.insert_back("b")
        c = linked.insert_front("c")
        self.assert_links(linked, ("c", "a", "b"))
        linked.move_to_front(b)
        self.assertIs(linked.head, b)
        self.assert_links(linked, ("b", "c", "a"))
        linked.move_to_front(b)
        self.assert_links(linked, ("b", "c", "a"))
        self.assertEqual(linked.remove_node(c), "c")
        self.assert_links(linked, ("b", "a"))
        self.assertIsNone(c.prev)
        self.assertIsNone(c.next)
        self.assertIsNone(c.owner)
        self.assertEqual(linked.remove_back(), "a")
        self.assert_links(linked, ("b",))
        self.assertEqual(linked.remove_front(), "b")
        self.assert_links(linked, ())
        with self.assertRaises(ValueError):
            linked.remove_node(a)

    def test_foreign_node_and_singleton(self):
        first, second = DoublyLinkedList(), DoublyLinkedList()
        node = first.insert_back(1)
        first.move_to_front(node)
        self.assert_links(first, (1,))
        with self.assertRaises(ValueError):
            second.move_to_front(node)
        with self.assertRaises(ValueError):
            second.remove_node(node)
        first.remove_node(node)
        self.assert_links(first, ())


class HashMapTests(unittest.TestCase):
    def test_collisions_updates_and_removals(self):
        mapping = HashMap(8)
        # 한 바이트 키의 해시는 바이트 값: 97, 105, 113은 모두 mod 8 = 1.
        for key in ("a", "i", "q"):
            self.assertEqual(mapping._hash(key) % 8, 1)
            self.assertTrue(mapping.put(key, key.upper()))
        self.assertFalse(mapping.put("i", None))
        self.assertEqual(mapping.size(), 3)
        self.assertTrue(mapping.contains("i"))
        self.assertIsNone(mapping.get("i"))
        self.assertEqual(mapping.get("missing", "fallback"), "fallback")
        for key in ("i", "a", "q"):
            self.assertTrue(mapping.remove(key))
            self.assertFalse(mapping.contains(key))
        self.assertFalse(mapping.remove("q"))
        self.assertEqual(mapping.size(), 0)

    def test_resize_threshold_and_rehash(self):
        mapping = HashMap(4)
        for index in range(3):
            mapping.put(str(index), index)
        self.assertEqual(mapping.capacity, 4)
        mapping.put("0", "updated")
        self.assertEqual(mapping.capacity, 4)
        mapping.put("3", 3)
        self.assertEqual(mapping.capacity, 8)
        for index in range(4, 1000):
            mapping.put(str(index), index)
        self.assertEqual(mapping.size(), 1000)
        self.assertEqual(mapping.get("0"), "updated")
        for index in range(1, 1000):
            self.assertEqual(mapping.get(str(index)), index)
        self.assertEqual(len(tuple(mapping.keys())), 1000)
        for index in range(0, 1000, 2):
            mapping.remove(str(index))
        self.assertEqual(mapping.size(), 500)
        for index in range(1, 1000, 2):
            self.assertTrue(mapping.contains(str(index)))

    def test_empty_and_unicode_keys(self):
        mapping = HashMap(1)
        mapping.put("", "empty")
        mapping.put("사용자🙂", "한글")
        self.assertEqual(mapping.get(""), "empty")
        self.assertEqual(mapping.get("사용자🙂"), "한글")
        self.assertEqual(mapping.size(), 2)
        with self.assertRaises(ValueError):
            HashMap(0)


class HeapTests(unittest.TestCase):
    def test_growth_duplicates_and_order(self):
        heap = MinHeap()
        self.assertIsNone(heap.peek())
        self.assertIsNone(heap.pop())
        values = tuple(random.Random(42).sample(range(-2000, 2000), 1000))
        for value in values + (7, 7):
            heap.push(value)
        self.assertEqual(heap.size(), 1002)
        self.assertEqual(heap.peek(), min(values))
        self.assertEqual(tuple(heap.pop() for _ in range(1002)),
                         tuple(sorted(values + (7, 7))))
        self.assertEqual(heap.size(), 0)
        self.assertIsNone(heap.pop())
        heap.push(42)
        self.assertEqual(heap.pop(), 42)

    def test_expiration_pairs_and_interleaving(self):
        heap = MinHeap()
        heap.push((30, "late"))
        heap.push((10, "b"))
        heap.push((10, "a"))
        self.assertEqual(heap.pop(), (10, "a"))
        heap.push((5, "early"))
        self.assertEqual(heap.pop(), (5, "early"))
        self.assertEqual(heap.pop(), (10, "b"))
        self.assertEqual(heap.pop(), (30, "late"))


if __name__ == "__main__":
    unittest.main()
