# Краткое использование

## Установка

```bash
pip install -e .
# для тестов:
pip install -e ".[dev]"
```

Требования: Python 3.10+, PyYAML, Jinja2, coloredlogs.

## CLI

```bash
# проверка YAML
python generate.py validate --yaml protocol/protocol.yaml

# генерация
python generate.py generate \
  --yaml protocol/protocol.yaml \
  --lang cpp \          # cpp | c | python
  --output build/generated/protocol \
  --handlers none       # none | stub (только для cpp)

# восстановить YAML из HPD blob
python generate.py decode-hpd \
  --input build/generated/protocol/include/protocol_descriptor.bin \
  --output restored.yaml

# подробные логи
python generate.py generate ... --verbose
```

После `pip install -e .` доступна команда `heimdall-generate` (тот же entry point).

Устаревший вызов без подкоманды всё ещё поддерживается:

```bash
python generate.py --yaml protocol.yaml --cpp --c-output build/out
```

## Минимальный YAML

```yaml
protocol_version: 2.0

module:
  name: my_device
  version: 1.0

types:
  - name: Version
    kind: struct
    fields:
      - { name: major, type: uint8_t }
      - { name: minor, type: uint8_t }

telemetry:
  - name: Version
    fields:
      - { name: version, type: Version }

commands:
  - name: Reset
    description: Soft reset
```

## CMake (прошивка)

```cmake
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

add_executable(firmware src/main.cpp src/protocol_handlers.cpp)
target_link_libraries(firmware PRIVATE heimdall_protocol)
```

При изменении YAML код перегенерируется на сборке.

## Обработчики

При `HANDLERS none` реализуйте `handle()` сами:

```cpp
#include "protocol.h"

namespace hm::my_device {

commands::Reset::Result handle(const commands::Reset::Params& request) {
    (void)request;
    return Ok{};
}

requests::Version::Result handle(const requests::Version& request) {
    (void)request;
    telemetry::Version response{};
    response.version.major = 1;
    return response;
}

} // namespace hm::my_device
```

В цикле прошивки:

```cpp
uint8_t out[hm::my_device::Protocol::kMaxReplyFrameSize];
size_t n = hm::my_device::Protocol::process(in, in_len, out, sizeof(out));
// отправить out[0..n) по UART/USB
```

## Programmatic API

```python
from generators.run import generate_protocol, load_protocol, validate_protocol

protocol = load_protocol("protocol/protocol.yaml")
validate_protocol(protocol)
generate_protocol("protocol/protocol.yaml", "cpp", "build/out", handlers="none")
```

## Примеры

```bash
# минимальная интеграция
cmake -S examples/minimal-firmware -B examples/minimal-firmware/build
cmake --build examples/minimal-firmware/build

# HPD на хосте (без serial)
python examples/descriptor-demo/run_demo.py
```

Подробнее: [идеи использования](usage-ideas.md), [архитектура](architecture.md).
