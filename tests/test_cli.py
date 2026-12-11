"""별도 프로세스에서 실제 진입점, 프롬프트, 종료 동작을 확인한다."""

from pathlib import Path
import subprocess
import sys
import unittest


class CliTests(unittest.TestCase):
    def run_cli(self, arguments, commands):
        return subprocess.run(
            (sys.executable,) + arguments,
            input=commands, text=True, capture_output=True, timeout=5,
            cwd=str(Path(__file__).resolve().parents[1]),
        )

    def test_both_entrypoints_and_exit(self):
        for arguments in (("main.py",), ("-m", "mini_redis")):
            result = self.run_cli(arguments, 'SET user "Alice Kim"\nGET user\nquit\nSET ignored value\n')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(result.stdout,
                             'mini-redis> OK\nmini-redis> "Alice Kim"\nmini-redis> ')

    def test_eof_and_errors_do_not_crash(self):
        result = self.run_cli(("main.py",), 'GET\nHELLO\nSET a "bad\nSET a ok\nGET a\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertIn("(error) ERR wrong number of arguments", result.stdout)
        self.assertIn("(error) ERR unknown command", result.stdout)
        self.assertIn("(error) ERR invalid quoting", result.stdout)
        self.assertIn('mini-redis> "ok"\n', result.stdout)


if __name__ == "__main__":
    unittest.main()
