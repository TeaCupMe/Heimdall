# Heimdall

Генератор протокола из YAML в C, C++ и Python.

## Быстрый старт

```bash
pip install -e .

python generate.py generate \
  --yaml protocol/protocol_v2.yaml \
  --lang cpp \
  --output build/generated/protocol \
  --handlers none

python generate.py validate --yaml protocol/protocol_v2.yaml
```

Для выпущенной схемы укажите `code` у каждой команды и записи телеметрии.
Проверка `validate --yaml current.yaml --against released.yaml` сверяет назначение
кодов, порядок и типы полей с предыдущим релизом. Новые коды можно добавлять.
При позиционных кодах телеметрии генератор сохраняет формат HPD v2. Для остальных
кодов он выпускает HPD v3, который требует обновлённого декодера на хосте.

## Структура output

```text
build/generated/protocol/
├── include/          # заголовки (protocol.h — umbrella header)
│   └── protocol.h
└── src/              # реализация
    ├── types.cpp
    ├── commands.cpp
    └── server.cpp
```

Для Python:

```text
build/generated/protocol/python/test_stnd/
├── types.py
└── protocol.py
```

## Интеграция в прошивку (git submodule + CMake)

### 1. Submodule

```bash
git submodule add <heimdall-repo-url> third_party/heimdall
```

### 2. `protocol/protocol.yaml`

В каждой прошивке — свой YAML с описанием протокола устройства.

### 3. CMakeLists.txt прошивки

```cmake
cmake_minimum_required(VERSION 3.16)
project(my_device CXX)

list(APPEND CMAKE_MODULE_PATH "${CMAKE_SOURCE_DIR}/third_party/heimdall/cmake")
include(Heimdall)

heimdall_generate(
    YAML        ${CMAKE_CURRENT_SOURCE_DIR}/protocol/protocol.yaml
    OUTPUT_DIR  ${CMAKE_CURRENT_BINARY_DIR}/generated/protocol
    LANG        cpp
    HANDLERS    none
    MIN_VERSION 0.2.0
    CXX_STANDARD 17
)

add_executable(firmware
    src/main.cpp
    src/protocol_handlers.cpp
)
target_link_libraries(firmware PRIVATE heimdall_protocol)
```

### 4. Обработчики команд

По умолчанию (`HANDLERS none`) генерируется только `handlers.h` с объявлениями `handle()`.
Реализацию пишете в прошивке, например `src/protocol_handlers.cpp`:

```cpp
#include "protocol.h"

namespace hm::my_module {

commands::Reset::Result handle(const commands::Reset::Params& request) {
    (void)request;
    return Ok{};
}

} // namespace hm::my_module
```

Для быстрого прототипирования используйте `HANDLERS stub` — будут сгенерированы weak-заглушки,
возвращающие `Error{0xFF}`.

Режим `HANDLERS object`: `Protocol` — абстрактный базовый класс с virtual `handle`,
instance `process` и `bind()` для HeimdallHub `ProcessFn`. Класс устройства наследует
`Protocol` (см. [examples/device-wrapper](examples/device-wrapper)).

### 5. Сборка

```bash
cmake -B build
cmake --build build
```

При изменении `protocol.yaml` код перегенерируется автоматически.

## CLI

```text
python generate.py generate --yaml PATH --lang {cpp|c|python} --output DIR [--handlers {none|stub|object}]
python generate.py validate --yaml PATH
```

### Устаревшие флаги (совместимость)

```bash
python generate.py --yaml protocol.yaml --cpp --c-output build/generated/protocol
```

## add_subdirectory

```cmake
add_subdirectory(third_party/heimdall)
# или
set(HEIMDALL_ROOT ${CMAKE_SOURCE_DIR}/third_party/heimdall)
include(${HEIMDALL_ROOT}/cmake/Heimdall.cmake)
```

## Пример

См. [examples/minimal-firmware](examples/minimal-firmware),
[examples/descriptor-demo](examples/descriptor-demo) (HPD) и
[examples/device-wrapper](examples/device-wrapper) (`handlers=object`).

## Документация

Подробнее: [doc/](doc/) — архитектура, использование, идеи сценариев, HPD и wire-формат.

## Зависимости

- Python 3.10+
- PyYAML, Jinja2, coloredlogs

## Тесты

```bash
pip install -e ".[dev]"
pytest
```
