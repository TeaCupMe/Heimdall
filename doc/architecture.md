# Архитектура

## Назначение

Heimdall держит **одно описание протокола** (YAML) и генерирует согласованный код
для прошивки (C/C++) и хоста (Python). Цель — не писать вручную сериализацию,
коды команд и диспетчер кадров.

Версия пакета: см. [`VERSION`](../VERSION) (сейчас `0.3.0`).
Мажорная версия в YAML (`protocol_version: 2.x`) выбирает генератор v2.

## Высокоуровневый поток

```text
protocol.yaml
     │
     ▼
 load_protocol()          # generators/run.py
     │
     ▼
 build_protocol_model()   # generators/v2/model.py + types.py
     │
     ▼
 getGenerator(major, lang) → CppGenerator / CGenerator / PythonGenerator
     │
     ▼
 Jinja2 templates         # generators/v2/templates/{cpp,c,python}/
     │
     ├── include/ + src/          (C/C++)
     ├── python/<module>/         (Python)
     └── protocol_descriptor.*    (HPD blob для flash, C/C++)
```

CLI (`generate.py`) и CMake (`cmake/Heimdall.cmake`) вызывают один и тот же API:
`generate_protocol()` / `validate_protocol()`.

## Структура репозитория

```text
Heimdall/
├── generate.py              # CLI: generate, validate, decode-hpd
├── generators/
│   ├── run.py               # programmatic API
│   ├── Generator.py         # базовый класс (логгер по модулю класса)
│   ├── cmake_manifest.py    # heimdall_targets.cmake
│   ├── v1/                  # legacy (protocol_version 1.x)
│   └── v2/                  # актуальный генератор
│       ├── model.py         # ProtocolModel, команды, телеметрия
│       ├── types.py         # примитивы, struct, array, wire size
│       ├── descriptor.py    # HPD encode/decode
│       ├── descriptor_client.py  # fetch 0xFE/0xFF (транспорт абстрактный)
│       ├── log_utils.py
│       └── templates/
├── cmake/Heimdall.cmake     # heimdall_generate() → target heimdall_protocol
├── protocol/                # эталонные YAML (в т.ч. protocol_v2.yaml)
├── examples/
├── tests/
└── doc/                     # эта документация
```

## Модель протокола (v2)

YAML описывает:

| Секция | Смысл |
|--------|--------|
| `module` | Имя и версия модуля (пространство имён C++: `hm::<name>`) |
| `types` | Именованные `struct` / `array` поверх примитивов |
| `telemetry` | Структуры телеметрии; для каждой автоматически создаётся GET-команда |
| `commands` | Обычные команды: `params`, `response`, опционально явный `code` |

Поле `code` доступно в `telemetry` и `commands`. Генератор резервирует явные коды
и назначает свободные остальным записям (сначала telemetry-get, затем commands).
Диапазон: `0…255`, кроме зарезервированных `0xFE` / `0xFF`
(meta-команды HPD).

`ProtocolModel` считает wire-размеры кадров (`max_request_frame_size`,
`max_reply_frame_size`) — они попадают в константы сервера и ограничивают
буферы на устройстве.

## Генерация C++ (основной путь для прошивки)

Типичный output:

```text
output/
├── include/
│   ├── protocol.h              # umbrella
│   ├── types.h, commands.h, handlers.h, server.h, …
│   ├── protocol_descriptor.h   # const uint8_t[] + process_info/chunk
│   └── protocol_descriptor.bin
└── src/
    ├── types.cpp, commands.cpp, server.cpp, …
    └── protocol_descriptor.cpp
```

- `Protocol::process(in, in_len, out, out_len)` — разбор кадра и вызов `handle()`.
- Meta-команды HPD обрабатываются **внутри** `server.cpp`, до диспетчера команд.
- `HANDLERS none` — только объявления; реализацию пишете в прошивке.
- `HANDLERS stub` — weak-заглушки для прототипирования.
- `HANDLERS object` — `Protocol` как ABC: virtual `handle` + instance `process`/`bind()`;
  `handlers.h` не генерируется. Класс устройства наследует `Protocol` (см. `examples/device-wrapper`).

## C и Python

- **C** — плоские типы и serialize/deserialize без C++-сервера с `std::variant`.
- **Python** — пакет `python/<module>/` для хост-инструментов (pack/unpack, модели команд).

## HPD (Heimdall Protocol Descriptor)

Компактный бинарный снимок протокола для flash. При генерации C/C++ blob
вшивается в `protocol_descriptor.h`. Генератор C99 экспортирует массив
`<module>_protocol_descriptor`, его размер и CRC32. Выбор между HPD v2 и v3
зависит от кодов GET в схеме. Обе версии поддерживают zlib.

Хост может:

1. прочитать `.bin` и вызвать `decode_protocol()`;
2. или запросить blob с устройства meta-командами `0xFE` / `0xFF`
   (`descriptor_client.fetch_hpd`).

Подробности — в [additional.md](additional.md).

## Точки расширения

- Новые языки / layout — генератор в `generators/v2/` + шаблоны Jinja2.
- Новые примитивы — `PRIMITIVE_DEFS` / `PRIMITIVE_IDS` в `types.py` и `descriptor.py`.
- Транспорт (UART/USB) — **вне** Heimdall: передаёте кадры в `Protocol::process`
  и реализуете `TransportFn` для fetch HPD.

## Тесты

`tests/` покрывают модель типов, wire-формат, API/CLI, HPD roundtrip и
(при наличии g++) компиляцию сгенерированного C/C++.
