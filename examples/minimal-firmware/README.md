# Minimal firmware example

Демонстрация интеграции Heimdall как submodule (здесь — через `HEIMDALL_ROOT=../..`).

```bash
cmake -B build
cmake --build build
./build/minimal_firmware
```

Структура:

- `protocol/protocol.yaml` — описание протокола устройства
- `src/protocol_handlers.cpp` — реализация `handle()` (не перезаписывается генератором)
- generated code — в `build/generated/protocol/`
