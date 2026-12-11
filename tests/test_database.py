"""가짜 시계로 실제 대기 없이 TTL/LRU/메모리 상호작용을 검증한다."""

import unittest

from mini_redis.database import INTEGER_ERROR, NANOSECONDS, OOM_ERROR, MiniRedis


class FakeClock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += int(seconds * NANOSECONDS)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.db = MiniRedis(clock=self.clock)

    def check(self, command, expected):
        self.assertEqual(self.db.execute(command), expected, command)
        # 모든 명령 이후 데이터/LRU/메모리가 함께 갱신되는지 확인.
        self.assertEqual(self.db._data.size(), self.db._lru.size())
        total = 0
        for key in self.db._data.keys():
            entry = self.db._data.get(key)
            self.assertIs(entry.lru_node.owner, self.db._lru)
            self.assertEqual(entry.lru_node.data, key)
            self.assertEqual(entry.byte_size,
                             len(key.encode("utf-8")) + len(entry.value.encode("utf-8")))
            total += entry.byte_size
        self.assertEqual(self.db.used_memory, total)

    def test_string_commands_quotes_and_case(self):
        self.check("KEYS", "(empty array)")
        self.check("DBSIZE", "(integer) 0")
        self.check('sEt user:1 "Alice Kim"', "OK")
        self.check("GET user:1", '"Alice Kim"')
        self.check("EXISTS user:1", "(integer) 1")
        self.check("DBSIZE", "(integer) 1")
        self.check("KEYS", '1. "user:1"')
        self.check("SET user:1 Bob", "OK")
        self.check("DBSIZE", "(integer) 1")
        self.check("GET user:1", '"Bob"')
        self.check("DEL user:1", "(integer) 1")
        self.check("DEL user:1", "(integer) 0")
        self.check("GET user:1", "(nil)")
        self.check("EXISTS user:1", "(integer) 0")
        self.check('SET "" ""', "OK")
        self.check('GET ""', '""')
        self.check('SET k "a \\\"quote\\\" \\\\ path"', "OK")
        self.check("GET k", '"a \\"quote\\" \\\\ path"')

    def test_assignment_example(self):
        self.check("CONFIG SET maxmemory 30", "OK")
        for command in ('SET user:1 "Alice"', 'SET user:2 "Bob"',
                        'SET user:3 "Charlie"'):
            self.check(command, "OK")
        self.check("GET user:1", "(nil)")
        self.check("INFO memory", "used_memory:22\nmaxmemory:30\nevicted_keys:1")
        self.check("EXPIRE user:2 3", "(integer) 1")
        self.clock.advance(0.1)
        self.check("TTL user:2", "(integer) 2")
        self.clock.advance(3)
        self.check("GET user:2", "(nil)")
        self.check("TTL user:2", "(integer) -2")

    def test_get_and_set_update_lru(self):
        self.check("CONFIG SET maxmemory 4", "OK")
        self.check("SET a 1", "OK")
        self.check("SET b 2", "OK")
        self.check("GET a", '"1"')
        self.check("SET c 3", "OK")
        self.check("GET b", "(nil)")
        self.check("SET a 9", "OK")
        self.check("SET d 4", "OK")
        self.check("GET c", "(nil)")
        self.check("INFO memory", "used_memory:4\nmaxmemory:4\nevicted_keys:2")

    def test_other_commands_do_not_touch_lru(self):
        self.check("SET a 1", "OK")
        self.check("SET b 2", "OK")
        self.check("EXISTS a", "(integer) 1")
        self.check("EXPIRE a 100", "(integer) 1")
        self.check("TTL a", "(integer) 100")
        self.check("GET missing", "(nil)")
        self.check("DEL missing", "(integer) 0")
        self.db.execute("KEYS")
        self.check("DBSIZE", "(integer) 2")
        self.check("CONFIG SET maxmemory 2", "OK")
        self.check("GET a", "(nil)")
        self.check("GET b", '"2"')

    def test_multiple_evictions_and_unlimited(self):
        self.check("CONFIG SET maxmemory 6", "OK")
        for key in ("a", "b", "c"):
            self.check("SET {} 1".format(key), "OK")
        self.check("SET x 12345", "OK")
        self.check("INFO memory", "used_memory:6\nmaxmemory:6\nevicted_keys:3")
        self.check("CONFIG SET maxmemory 0", "OK")
        self.check("SET y 123456789", "OK")
        self.check("DBSIZE", "(integer) 2")

    def test_oom_preserves_value_ttl_lru_and_other_keys(self):
        self.check("CONFIG SET maxmemory 4", "OK")
        self.check("SET a 1", "OK")
        self.check("EXPIRE a 10", "(integer) 1")
        self.check("SET b 2", "OK")
        before = tuple(self.db._lru)
        self.check("SET a 1234", OOM_ERROR)
        self.check("SET new large", OOM_ERROR)
        self.assertEqual(tuple(self.db._lru), before)
        self.check("TTL a", "(integer) 10")
        self.check("GET a", '"1"')
        self.check("GET b", '"2"')
        self.check("INFO memory", "used_memory:4\nmaxmemory:4\nevicted_keys:0")

    def test_utf8_memory_and_overwrite(self):
        self.check("SET 키 값", "OK")
        self.check("INFO memory", "used_memory:6\nmaxmemory:0\nevicted_keys:0")
        self.check("SET 키 🙂", "OK")
        self.check("INFO memory", "used_memory:7\nmaxmemory:0\nevicted_keys:0")
        self.check("CONFIG SET maxmemory 7", "OK")
        self.check("SET 키 🙂🙂", OOM_ERROR)
        self.check("SET 키 a", "OK")
        self.check("INFO memory", "used_memory:4\nmaxmemory:7\nevicted_keys:0")
        self.check("DEL 키", "(integer) 1")
        self.check("INFO memory", "used_memory:0\nmaxmemory:7\nevicted_keys:0")

    def test_ttl_boundaries_and_immediate_expiry(self):
        self.check("TTL absent", "(integer) -2")
        self.check("EXPIRE absent 10", "(integer) 0")
        self.check("SET a 1", "OK")
        self.check("TTL a", "(integer) -1")
        self.check("EXPIRE a 3", "(integer) 1")
        self.check("TTL a", "(integer) 3")
        self.clock.advance(2.5)
        self.check("TTL a", "(integer) 0")
        self.clock.advance(0.5)
        self.check("GET a", "(nil)")
        self.check("TTL a", "(integer) -2")
        for seconds in (0, -10):
            self.check("SET a 1", "OK")
            self.check("EXPIRE a {}".format(seconds), "(integer) 1")
            self.check("EXISTS a", "(integer) 0")
        self.assertEqual(self.db.evicted_keys, 0)

    def test_every_command_observes_expiry(self):
        for command, expected in (
            ("GET a", "(nil)"), ("EXISTS a", "(integer) 0"),
            ("DEL a", "(integer) 0"), ("EXPIRE a 2", "(integer) 0"),
            ("TTL a", "(integer) -2"), ("DBSIZE", "(integer) 0"),
            ("KEYS", "(empty array)"),
            ("INFO memory", "used_memory:0\nmaxmemory:0\nevicted_keys:0"),
        ):
            self.check("SET a 1", "OK")
            self.check("EXPIRE a 1", "(integer) 1")
            self.clock.advance(1)
            self.check(command, expected)
            self.assertEqual(self.db._lru.size(), 0)

    def test_expired_entries_removed_before_eviction(self):
        self.check("CONFIG SET maxmemory 4", "OK")
        self.check("SET a 1", "OK")
        self.check("SET b 2", "OK")
        self.check("EXPIRE b 1", "(integer) 1")
        self.clock.advance(1)
        self.check("SET c 3", "OK")
        self.check("GET a", '"1"')
        self.check("INFO memory", "used_memory:4\nmaxmemory:4\nevicted_keys:0")

    def test_set_clears_ttl(self):
        self.check("SET a old", "OK")
        self.check("EXPIRE a 1", "(integer) 1")
        self.check("SET a new", "OK")
        self.check("TTL a", "(integer) -1")
        self.clock.advance(2)
        self.check("GET a", '"new"')

    def test_expire_extension_shortening_and_equal_deadlines(self):
        self.check("SET a 1", "OK")
        self.check("EXPIRE a 2", "(integer) 1")
        self.check("EXPIRE a 5", "(integer) 1")
        self.clock.advance(2)
        self.check("GET a", '"1"')
        self.check("TTL a", "(integer) 3")
        self.check("EXPIRE a 1", "(integer) 1")
        self.check("SET b 2", "OK")
        self.check("EXPIRE b 1", "(integer) 1")
        self.clock.advance(1)
        self.check("DBSIZE", "(integer) 0")
        self.clock.advance(2)
        self.check("DBSIZE", "(integer) 0")

    def test_delete_recreate_does_not_inherit_old_reservations(self):
        self.check("SET a old", "OK")
        self.check("EXPIRE a 2", "(integer) 1")
        self.check("DEL a", "(integer) 1")
        self.check("SET a new", "OK")
        self.check("EXPIRE a 4", "(integer) 1")
        self.clock.advance(2)
        self.check("GET a", '"new"')
        self.check("TTL a", "(integer) 2")
        self.clock.advance(2)
        self.check("DBSIZE", "(integer) 0")

    def test_eviction_recreate_does_not_inherit_ttl(self):
        self.check("CONFIG SET maxmemory 2", "OK")
        self.check("SET a 1", "OK")
        self.check("EXPIRE a 1", "(integer) 1")
        self.check("SET b 2", "OK")
        self.check("SET a 3", "OK")
        self.clock.advance(1)
        self.check("GET a", '"3"')
        self.check("TTL a", "(integer) -1")
        self.assertEqual(self.db.evicted_keys, 2)

    def test_errors_and_arity(self):
        self.check("HELLO", "(error) ERR unknown command 'HELLO'")
        for name, arity in self.db.COMMANDS:
            if arity > 1:
                self.check(name, "(error) ERR wrong number of arguments for '{}' command".format(name))
            self.check(" ".join((name,) + ("x",) * arity),
                       "(error) ERR wrong number of arguments for '{}' command".format(name))
        self.check('SET key "unterminated', "(error) ERR invalid quoting or escape in command")
        self.check("CONFIG GET maxmemory 1", "(error) ERR only CONFIG SET maxmemory is supported")
        self.check("INFO stats", "(error) ERR unsupported INFO section 'stats'")

    def test_strict_integer_errors_and_limits(self):
        self.check("SET a 1", "OK")
        for invalid in ("abc", "1.0", "1_000", '""', "+", "１２", '" 1"',
                        "9223372036854775808", "-9223372036854775809", "9" * 5000):
            self.check("CONFIG SET maxmemory " + invalid, INTEGER_ERROR)
            self.check("EXPIRE a " + invalid, INTEGER_ERROR)
        self.check("CONFIG SET maxmemory -1", INTEGER_ERROR)
        self.check("CONFIG SET maxmemory +0004", "OK")
        self.check("CONFIG SET maxmemory 9223372036854775807", "OK")
        self.check("EXPIRE a 9223372036854775807", "(integer) 1")
        self.check("TTL a", "(integer) 9223372036854775807")
        self.check("EXPIRE a -9223372036854775808", "(integer) 1")
        self.check("CONFIG SET maxmemory " + "0" * 5000, "OK")

    def test_blank_exit_and_quit(self):
        self.check("", "")
        self.check("   ", "")
        self.check("exit", None)
        self.check("QuIt", None)


if __name__ == "__main__":
    unittest.main()
