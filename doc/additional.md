# Дополнительная информация

## Wire-формат кадров (v2, C++)

**Запрос:**

```text
[cmd_code u8][params…]
```

**Ответ:**

```text
[cmd_code u8][status u8][payload…]
```

- `status = 0` — Success, payload = Response / Ok (Ok — 0 байт)
- `status = 1` — Failure, payload = `Error` (1 байт `code`)

Многобайтовые поля — **little-endian**. Размеры фиксированы на этапе генерации
(`kWireSize`, `REQUEST_FRAME_SIZE`, `Protocol::kMaxReplyFrameSize`).

Телеметрия запрашивается отдельными командами (автогенерируемые GET), без params.

## HPD — бинарный дескриптор

### Контейнер

| Версия | Magic | Особенности |
|--------|-------|-------------|
| v1 | `HPD\x01` | без сжатия |
| v2 | `HPD\x02` | опциональный zlib (`HPD_FLAG_ZLIB`) |
| v3 | `HPD\x03` | после индекса имени каждой записи телеметрии записан код GET (`u8`), поддерживается zlib |

В конце blob — CRC32 (LE) по содержимому без последних 4 байт.
Флаг `HPD_FLAG_DESCRIPTIONS` — включены ли строки `description`.

Генератор встраивает сжатый дескриптор с описаниями. Для кодов GET,
совпадающих с индексами записей телеметрии (начиная с нуля), он сохраняет
формат v2. Когда хотя бы один код отличается от индекса, используется v3.
Перед выпуском такой схемы обновите декодер HPD на хосте. Версия в ответе
Info совпадает с версией встроенного дескриптора.
Распаковка zlib выполняется на **хосте** (`decode_protocol`), не на МК.

### Meta-команды (зарезервированы)

| Code | Имя | Запрос | Ответ (успех) |
|------|-----|--------|----------------|
| `0xFE` | Info | `[FE]` | `[FE][status][total_size u32][crc32 u32][format u8]` |
| `0xFF` | Chunk | `[FF][offset u32][max_len u8]` | `[FF][status][offset u32][len u8][data…]` |

`total_size` — размер всего массива в flash (включая trailing CRC).
Пользовательские команды не могут занимать `0xFE`/`0xFF` — валидатор модели отклонит YAML.

`max_reply_frame_size` гарантированно ≥ 11 байт (размер Info-ответа), даже если
прикладные ответы короче.

### API на Python

```python
from generators.v2.descriptor import encode_protocol, decode_protocol, describe_container
from generators.v2.descriptor_client import fetch_and_decode_protocol, BlobTransport

blob = encode_protocol(protocol_dict, include_descriptions=True, compress=True)
info = describe_container(blob)
restored = decode_protocol(blob)

# in-process имитация устройства:
transport = BlobTransport(blob, max_chunk_payload=64)
protocol = fetch_and_decode_protocol(transport, chunk_size=32)
```

CLI: `python generate.py decode-hpd --input … [--output …]`.

## Примитивы и типы

Поддерживаемые примитивы: `uint8/16/32/64_t`, `int8/16/32_t`, `bool`, `float`
(и алиасы вроде `uint8`, `float32`).

Именованные типы:

- `kind: struct` — поля со ссылками на примитивы или другие именованные типы
- `kind: array` — `base` только примитив, `len` > 0
- `kind: enum` — именованные значения поверх `base` (`uint8_t` / `uint16_t` / `uint32_t`);
  на wire — тот же integer, что у `base`

```yaml
types:
  - name: Scale
    kind: enum
    base: uint8_t
    values:
      - { name: G2, value: 0 }
      - { name: G4, value: 1 }
```

Inline-массивы в полях (`uint8_t[8]`) разрешены в модели, но для C/C++ обычно
удобнее именованный array-тип.

## Ограничения

- Размер request/reply кадра ≤ 255 байт (счётчики/`uint8_t` в API serialize).
- Коды команд — один байт; два кода зарезервированы под HPD.
- C++ packed-структуры используют `__attribute__((packed))` — ориентир **GCC/Clang**;
  MSVC для примеров может не собраться.
- Генератор v1 сохранён для старых YAML (`protocol_version` 1.x); новый функционал
  (HPD, server, handlers) — в v2.

## Версионирование

| Что | Где |
|-----|-----|
| Версия пакета Heimdall | `VERSION`, `pyproject.toml` |
| Версия схемы протокола | `protocol_version` в YAML |
| Версия модуля устройства | `module.version` |
| Версия контейнера HPD | magic / `kFormatVersion` в descriptor |

CMake: `MIN_VERSION` в `heimdall_generate` сверяется с файлом `VERSION`.

## Полезные ссылки в коде

| Тема | Файлы |
|------|--------|
| API генерации | `generators/run.py` |
| Модель | `generators/v2/model.py`, `types.py` |
| HPD | `generators/v2/descriptor.py`, `descriptor_client.py` |
| CMake | `cmake/Heimdall.cmake` |
| Эталонный YAML | `protocol/protocol_v2.yaml` |
