"""String 명령, UTF-8 메모리 계산, LRU 및 힙 기반 TTL을 통합한다."""

import shlex
import time

from .hash_map import HashMap
from .linked_list import DoublyLinkedList
from .min_heap import MinHeap


INTEGER_ERROR = "(error) ERR value is not an integer or out of range"
OOM_ERROR = "(error) OOM command not allowed when used_memory > 'maxmemory'"
NANOSECONDS = 1_000_000_000


class Entry:
    """해시맵이 보관하는 값. LRU 노드 참조로 검색 없는 이동이 가능하다."""

    __slots__ = ("value", "byte_size", "lru_node", "expire_at", "ttl_version")

    def __init__(self, value, byte_size, lru_node):
        self.value = value
        self.byte_size = byte_size
        self.lru_node = lru_node
        self.expire_at = None
        self.ttl_version = None


class MiniRedis:
    """단일 스레드 저장소. clock은 테스트 가능한 나노초 단조 시계다."""

    # 명령 종류는 고정 개수이며 내장 키-값 컬렉션으로 디스패치하지 않는다.
    COMMANDS = (
        ("SET", 3), ("GET", 2), ("DEL", 2), ("EXISTS", 2),
        ("DBSIZE", 1), ("KEYS", 1), ("CONFIG", 4), ("INFO", 2),
        ("EXPIRE", 3), ("TTL", 2), ("EXIT", 1), ("QUIT", 1),
    )

    def __init__(self, clock=None):
        self._data = HashMap()
        self._lru = DoublyLinkedList()
        self._expires = MinHeap()
        self._next_version = 0
        self._clock = time.monotonic_ns if clock is None else clock
        self.used_memory = 0
        self.maxmemory = 0
        self.evicted_keys = 0

    def execute(self, line):
        """입력 한 줄을 실행한다. 종료는 None, 빈 입력은 ''."""
        try:
            args = shlex.split(line, comments=False, posix=True)
        except ValueError:
            return "(error) ERR invalid quoting or escape in command"
        if not args:
            return ""
        command = args[0].upper()
        for name, arity in self.COMMANDS:
            if command == name:
                if len(args) != arity:
                    return (
                        "(error) ERR wrong number of arguments for "
                        "'{}' command".format(args[0])
                    )
                break
        else:
            return "(error) ERR unknown command '{}'".format(args[0])
        if command in ("EXIT", "QUIT"):
            return None

        # 전역 조회에도 만료 키가 보이지 않도록 모든 명령에서 먼저 청소한다.
        now = self._clock()
        self._purge_expired(now)
        if command == "SET":
            return self._set(args[1], args[2])
        if command == "GET":
            entry = self._data.get(args[1])
            if entry is None:
                return "(nil)"
            self._lru.move_to_front(entry.lru_node)
            return self._quote(entry.value)
        if command == "DEL":
            return self._integer(1 if self._delete(args[1]) else 0)
        if command == "EXISTS":
            return self._integer(1 if self._data.contains(args[1]) else 0)
        if command == "DBSIZE":
            return self._integer(self._data.size())
        if command == "KEYS":
            return "\n".join(
                "{}. {}".format(index, self._quote(key))
                for index, key in enumerate(self._data.keys(), start=1)
            ) or "(empty array)"
        if command == "CONFIG":
            return self._config(args)
        if command == "INFO":
            if args[1].lower() != "memory":
                return "(error) ERR unsupported INFO section '{}'".format(args[1])
            return "used_memory:{}\nmaxmemory:{}\nevicted_keys:{}".format(
                self.used_memory, self.maxmemory, self.evicted_keys
            )
        if command == "EXPIRE":
            return self._expire(args[1], args[2], now)
        # 위 분기 이후 남는 명령은 TTL뿐이다.
        entry = self._data.get(args[1])
        if entry is None:
            return self._integer(-2)
        if entry.expire_at is None:
            return self._integer(-1)
        return self._integer((entry.expire_at - now) // NANOSECONDS)

    def _set(self, key, value):
        byte_size = len(key.encode("utf-8")) + len(value.encode("utf-8"))
        # OOM이면 기존 값, TTL, LRU 순서와 다른 살아 있는 키를 보존한다.
        if self.maxmemory > 0 and byte_size > self.maxmemory:
            return OOM_ERROR
        entry = self._data.get(key)
        if entry is None:
            entry = Entry(value, byte_size, self._lru.insert_front(key))
            self._data.put(key, entry)
        else:
            self.used_memory -= entry.byte_size
            entry.value = value
            entry.byte_size = byte_size
            entry.expire_at = None
            entry.ttl_version = None
            self._lru.move_to_front(entry.lru_node)
        self.used_memory += byte_size
        self._evict_to_limit()
        return "OK"

    def _delete(self, key):
        """모든 삭제 경로가 데이터, LRU, TTL, 메모리 갱신을 공유한다."""
        entry = self._data.get(key)
        if entry is None:
            return False
        self._data.remove(key)
        self._lru.remove_node(entry.lru_node)
        self.used_memory -= entry.byte_size
        # 힙의 과거 레코드는 lazy deletion으로 나중에 버린다.
        entry.expire_at = None
        entry.ttl_version = None
        return True

    def _evict_to_limit(self):
        while self.maxmemory > 0 and self.used_memory > self.maxmemory:
            self._delete(self._lru.tail.data)
            self.evicted_keys += 1

    def _config(self, args):
        if args[1].upper() != "SET" or args[2].lower() != "maxmemory":
            return "(error) ERR only CONFIG SET maxmemory is supported"
        try:
            limit = self._parse_integer(args[3])
        except ValueError:
            return INTEGER_ERROR
        if limit < 0:
            return INTEGER_ERROR
        self.maxmemory = limit
        # 제한을 줄였을 때도 즉시 제한을 만족하도록 하는 구현 정책.
        self._evict_to_limit()
        return "OK"

    def _expire(self, key, seconds_text, now):
        try:
            seconds = self._parse_integer(seconds_text)
        except ValueError:
            return INTEGER_ERROR
        entry = self._data.get(key)
        if entry is None:
            return self._integer(0)
        if seconds <= 0:
            self._delete(key)
            return self._integer(1)
        self._next_version += 1
        entry.expire_at = now + seconds * NANOSECONDS
        entry.ttl_version = self._next_version
        # 같은 키를 삭제 후 재생성해도 이전 예약과 구별하는 전역 버전.
        self._expires.push((entry.expire_at, entry.ttl_version, key))
        return self._integer(1)

    def _purge_expired(self, now):
        """최소 힙의 루트만 확인하고, 기한이 지난 유효한 예약만 삭제한다."""
        while self._expires.size() > 0 and self._expires.peek()[0] <= now:
            expire_at, version, key = self._expires.pop()
            entry = self._data.get(key)
            if (entry is not None and entry.ttl_version == version
                    and entry.expire_at == expire_at):
                self._delete(key)

    @staticmethod
    def _parse_integer(text):
        """ASCII 부호/숫자만 허용하고 signed 64-bit 범위로 제한한다."""
        digits = text[1:] if text[:1] in ("+", "-") else text
        if not digits or any(char < "0" or char > "9" for char in digits):
            raise ValueError("invalid integer")
        # 긴 선행 0은 허용하되 거대한 정수 변환은 피한다.
        significant = digits.lstrip("0") or "0"
        if len(significant) > 19:
            raise ValueError("integer out of range")
        value = int(significant)
        if text.startswith("-"):
            value = -value
        if value < -(2 ** 63) or value > 2 ** 63 - 1:
            raise ValueError("integer out of range")
        return value

    @staticmethod
    def _integer(number):
        return "(integer) {}".format(number)

    @staticmethod
    def _quote(value):
        escaped = (value.replace("\\", "\\\\").replace('"', '\\"')
                   .replace("\n", "\\n").replace("\r", "\\r")
                   .replace("\t", "\\t"))
        return '"' + escaped + '"'
