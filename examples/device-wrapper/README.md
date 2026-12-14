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
if (auto process = device.bind()) {
    hub.add_local(0x10, process);
}
```

`bind()` возвращает `size_t (*)(const uint8_t*, size_t, uint8_t*, size_t)` —
тот же тип, что `heimdall_hub::ProcessFn`. На модуль доступна одна привязка.
Повторный вызов на том же объекте возвращает тот же callback. Для другого
живого устройства `bind()` возвращает `nullptr`. Прямой вызов `process()`
доступен у каждого экземпляра.

Удалите маршрут из Hub до уничтожения устройства. Деструктор освобождает
привязку, и следующий экземпляр может занять её. Callback относится к общей
привязке модуля, поэтому старый маршрут после её повторного использования
обратился бы к новому устройству. Регистрацию и уничтожение выполняйте,
когда Hub завершил обработку текущего запроса.
