# Mini Redis — 미션 5-1

Python 3.8 이상에서 실행하는 CLI 기반 인메모리 Key-Value 저장소입니다.
필수 명령어 10개와 직접 구현한 해시맵·이중 연결 리스트·최소 힙을 포함합니다.
보너스 기능, 네트워크, 영속성, 동시성은 구현하지 않습니다.

## 실행 및 테스트

프로젝트 루트에서 실행합니다. 외부 패키지 설치는 필요하지 않습니다.

```bash
python3 main.py
```

같은 프로그램을 모듈로 실행할 수도 있습니다.

```bash
python3 -m mini_redis
```

`exit`, `quit`, Ctrl-D 또는 Ctrl-C로 종료합니다. 종료하면 데이터가 사라집니다.

```bash
python3 -m unittest discover -s tests -v
```

테스트는 자료구조, 명령어, 메모리/LRU/TTL 상호작용, 실제 CLI 프로세스를 검증합니다.
TTL 테스트는 주입한 가짜 시계로 진행하므로 몇 초씩 기다릴 필요가 없습니다.

## 파일 구성

| 파일 | 역할 |
| --- | --- |
| `main.py` | 실행 진입점 |
| `mini_redis/cli.py` | 프롬프트, 입력, 출력, 종료 처리 |
| `mini_redis/database.py` | 명령 실행, 메모리 계산, LRU, TTL 통합 |
| `mini_redis/linked_list.py` | 노드와 이중 연결 리스트 |
| `mini_redis/hash_map.py` | 문자열 해시, 체이닝, 버킷 확장 |
| `mini_redis/min_heap.py` | 최소 힙, 배열 확장, heapify |
| `tests/test_structures.py` | 자료구조 단위 테스트 |
| `tests/test_database.py` | 필수 명령어와 경계 조건 테스트 |
| `tests/test_cli.py` | 두 실행 진입점과 REPL 검증 |
| [EVALUATION.md](EVALUATION.md) | 평가 문항별 답변과 코드 근거 |

## 지원 명령어

| 명령 | 동작 / 반환 |
| --- | --- |
| `SET key value` | 저장·덮어쓰기, TTL 초기화, LRU 갱신. `OK` 또는 OOM |
| `GET key` | 값이 있으면 `"value"`와 LRU 갱신, 없으면 `(nil)` |
| `DEL key` | 삭제 여부를 `(integer) 1` 또는 `(integer) 0`으로 반환 |
| `EXISTS key` | 존재 여부를 `(integer) 1` 또는 `(integer) 0`으로 반환 |
| `DBSIZE` | 만료되지 않은 키 개수 |
| `KEYS` | 번호를 붙인 전체 키 목록, 없으면 `(empty array)` |
| `CONFIG SET maxmemory bytes` | UTF-8 데이터 바이트 제한. 0은 무제한 |
| `INFO memory` | `used_memory`, `maxmemory`, `evicted_keys` |
| `EXPIRE key seconds` | TTL 설정 성공 시 1, 키가 없으면 0. 0 이하이면 즉시 삭제 |
| `TTL key` | 남은 초, TTL 없으면 -1, 키가 없으면 -2 |

명령어와 `SET maxmemory`, `memory` 옵션은 대소문자를 구분하지 않습니다.
키와 값은 대소문자를 구분합니다. `DEL`은 한 번에 키 하나만 받으며 `KEYS`는 패턴 인자를 받지 않습니다.

공백이 없는 값, 큰따옴표나 작은따옴표로 감싼 값, 빈 문자열을 지원합니다.
파싱에는 표준 라이브러리 `shlex`를 사용하며, 큰따옴표 안의 `\"`와 `\\`는 각각 따옴표와 역슬래시를 나타냅니다.
이는 셸 실행이 아니라 문자열 분리만 수행합니다. 주석 문법은 지원하지 않습니다.

```text
mini-redis> SET name "Alice Kim"
OK
mini-redis> GET name
"Alice Kim"
mini-redis> SET empty ""
OK
mini-redis> GET empty
""
```

## 과제 예시 재현

새 프로세스에서 다음을 입력합니다.

```text
mini-redis> CONFIG SET maxmemory 30
OK
mini-redis> SET user:1 "Alice"
OK
mini-redis> SET user:2 "Bob"
OK
mini-redis> SET user:3 "Charlie"
OK
mini-redis> GET user:1
(nil)
mini-redis> INFO memory
used_memory:22
maxmemory:30
evicted_keys:1
mini-redis> KEYS
1. "user:2"
2. "user:3"
mini-redis> EXPIRE user:2 3
(integer) 1
mini-redis> TTL user:2
(integer) 2
```

`KEYS`의 순서는 보장하지 않습니다. `TTL` 결과는 입력까지 걸린 시간에 따라 달라집니다.
만료 예약 후 3초 이상 지나 다음 명령을 실행하면 다음과 같습니다.

```text
mini-redis> GET user:2
(nil)
mini-redis> TTL user:2
(integer) -2
mini-redis> INFO memory
used_memory:13
maxmemory:30
evicted_keys:1
```

만료에 의한 삭제는 메모리를 줄이지만 `evicted_keys`를 증가시키지 않습니다.

## 명시적으로 선택한 동작

- **메모리:** `Σ(len(key.encode('utf-8')) + len(value.encode('utf-8')))`만 집계합니다. 노드, 버킷, 힙, Python 객체 오버헤드는 제외합니다. 한글과 이모지는 글자 수와 바이트 수가 다릅니다.
- **제한 변경:** `CONFIG SET maxmemory`로 제한을 낮추면 즉시 LRU 제거를 수행합니다. 이후 `SET`도 저장 직후 제한을 맞춥니다.
- **OOM:** 단일 엔트리가 제한을 초과하면 저장 전 거절합니다. 기존의 살아 있는 값·TTL·LRU 순서와 다른 살아 있는 키는 유지합니다. 명령 시작 시 이미 만료된 키는 정상적으로 정리됩니다.
- **접근 기록:** 성공한 `SET`과 `GET`만 LRU 순서를 갱신합니다. `EXISTS`, `TTL`, `EXPIRE`, `KEYS` 등은 갱신하지 않습니다.
- **TTL 반올림:** 남은 나노초를 초로 내림합니다. 남은 시간이 0초 초과 1초 미만이면 `TTL`은 0이지만, 실제 기한 전까지 값은 존재합니다. 기한과 같은 시각부터 만료입니다.
- **시계:** 시스템 날짜 변경에 영향을 받지 않도록 `time.monotonic_ns()`를 사용합니다.
- **만료 정리 시점:** 정상적인 명령 실행 시작 시 힙에서 만료된 예약을 정리합니다. 입력을 기다리는 동안 실행되는 백그라운드 타이머는 없습니다. 따라서 다음 `DBSIZE`, `KEYS`, `INFO memory`에도 만료된 키가 포함되지 않습니다.
- **TTL 예약 삭제:** lazy deletion을 사용합니다. `DEL`·덮어쓰기·eviction 시 유효한 TTL은 즉시 무효화하고, 힙의 과거 예약은 해당 기한에 도달한 후 명령 실행 시 제거합니다. 전역 버전으로 새 엔트리와 구별합니다.
- **정수:** ASCII 숫자와 선택적인 `+`/`-` 부호만 허용하고 signed 64-bit 범위로 제한합니다. `maxmemory`는 음수를 거절합니다. 정수가 잘못되면 키 존재 여부보다 먼저 정수 에러를 반환합니다.

lazy deletion의 단순함을 위해 오래된 예약의 선제 압축은 구현하지 않았습니다.
먼 미래의 TTL을 반복 설정하면 무효 예약이 힙에 누적될 수 있으며, 이는 과제의 `used_memory`에는 포함되지 않아도 실제 메모리를 차지합니다.
개선 방법과 복잡도는 [평가 답변](EVALUATION.md)에 설명합니다.

## 오류 예시

```text
mini-redis> CONFIG SET maxmemory abc
(error) ERR value is not an integer or out of range
mini-redis> GET
(error) ERR wrong number of arguments for 'GET' command
mini-redis> HELLO
(error) ERR unknown command 'HELLO'
mini-redis> CONFIG SET maxmemory 1
OK
mini-redis> SET a long
(error) OOM command not allowed when used_memory > 'maxmemory'
```

## 제약 준수

해시맵·캐시·TTL 인덱스를 내장 `dict`, `set`, `collections`로 대체하지 않습니다.
`hash()`와 `heapq`도 사용하지 않습니다. 해시맵 버킷과 힙 저장소의 `list`는 고정 길이 배열처럼 인덱스로만 조작하며, 용량 증가 시 더 큰 배열을 할당해 직접 재배치합니다.
`tuple`은 고정된 레코드에 사용하고, 파서가 반환하는 인자 목록은 명령 해석에만 사용합니다.
테스트의 정렬 등은 결과를 검증하기 위한 것으로 저장소 알고리즘에 사용하지 않습니다.

별도의 동적 배열 ADT, 스택/큐/덱, 트리/BST, Pub/Sub 등 보너스 기능은 포함하지 않습니다.
