# Device-wrapper example (`handlers=object`)

Демонстрация OO-режима: устройство **наследует** `hm::<module>::Protocol`,
реализует `handle()` как методы класса и отдаёт `bind()` в HeimdallHub `ProcessFn`.

Без proxy `Handlers` / второго экземпляра `Protocol`.

## Запуск (host, без CMake)

```bash
pip install -e .
python examples/device-wrapper/run_demo.py
```

Скрипт генерирует код с `--handlers object`, собирает через g++ (если есть) и запускает demo.

## CMake (GCC/Clang)

```bash
cmake -S examples/device-wrapper -B examples/device-wrapper/build-fw -G "MinGW Makefiles"
cmake --build examples/device-wrapper/build-fw
./examples/device-wrapper/build-fw/device_wrapper_demo
```

## Интеграция с HeimdallHub

```cpp
FakeAccelerometer device;
hub.add_local(0x10, device.bind());
```

`bind()` возвращает `size_t (*)(const uint8_t*, size_t, uint8_t*, size_t)` —
тот же тип, что `heimdall_hub::ProcessFn`. Один `bind()` на module.
