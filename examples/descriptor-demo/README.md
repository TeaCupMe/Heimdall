# Descriptor demo

Демонстрация **HPD** (Heimdall Protocol Descriptor): бинарное описание протокола
во flash, обработчики команд устройства и выдача дескриптора через meta-команды.

## Что показывает пример

### Прошивка (`src/`)

- `protocol_handlers.cpp` — `handle()` для `DeviceInfo`, `Reset`, `ReadSample`, `SetInterval`
- `main.cpp` — вызовы через `Protocol::process`:
  - обычные команды протокола
  - `0xFE` (Info) + `0xFF` (Chunk) — сборка HPD-blob из flash и сверка с `kProtocolDescriptor[]`

Meta-команды обрабатываются **внутри** сгенерированного `server.cpp` (не нужен отдельный handler).

### Host (`run_demo.py`)

1. Генерация C++ с `protocol_descriptor.bin` / `.h` (HPD v2 + zlib)
2. `decode_protocol()` → восстановленная модель
3. Имитация fetch через `BlobTransport` (in-process, без serial)
4. Запись `restored.yaml`

## Сборка и запуск прошивки

Требуется **GCC/Clang** (`__attribute__((packed))`). Пример с MSVC не соберётся.

```bash
# Linux / MSYS2 MinGW
cmake -S examples/descriptor-demo -B examples/descriptor-demo/build-fw -G "MinGW Makefiles"
cmake --build examples/descriptor-demo/build-fw
./examples/descriptor-demo/build-fw/descriptor_demo
```

Либо вручную через `g++` после `python examples/descriptor-demo/run_demo.py` (генерация в `build/generated`).

Ожидаемый вывод: вызовы `handle()`, сборка HPD по чанкам, `All demos OK`.

Структура:

```text
protocol/protocol.yaml      — описание устройства
src/protocol_handlers.cpp   — реализации handle()
src/main.cpp                — Protocol::process + HPD fetch
```

## Быстрый запуск host-side

```bash
pip install -e .
python examples/descriptor-demo/run_demo.py
```

Артефакты: `examples/descriptor-demo/build/generated/`.

## CLI

```bash
python generate.py decode-hpd \
  --input examples/descriptor-demo/build/generated/include/protocol_descriptor.bin \
  --output /tmp/restored.yaml
```

## Meta-команды (зарезервированы, обрабатывает `Protocol::process`)

| Code   | Запрос | Ответ |
|--------|--------|-------|
| `0xFE` | `[code]` | `[code][status][size u32][crc32 u32][format u8]` |
| `0xFF` | `[code][offset u32][max_len u8]` | `[code][status][offset u32][len u8][data…]` |

Распаковка zlib — на хосте в `decode_protocol()`.
