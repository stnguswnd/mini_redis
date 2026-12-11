"""입력 → 파싱/실행 → 출력의 REPL. 네트워크·영속성 없음."""

from .database import MiniRedis


def main():
    """exit/quit, EOF(Ctrl-D), Ctrl-C로 정상 종료한다."""
    database = MiniRedis()
    while True:
        try:
            line = input("mini-redis> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        result = database.execute(line)
        if result is None:
            break
        if result:
            print(result)
