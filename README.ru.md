<div align="center">

<a href="https://github.com/oviron/xiaomi-cloud-mcp"><img src="https://raw.githubusercontent.com/oviron/oviron/main/brand/banner-xiaomi-cloud-mcp.jpg" alt="Xiaomi Cloud MCP: устройства Mi Home как инструменты для ИИ-агентов" width="100%"></a>

[English](README.md) · **Русский**

<p>
<a href="https://github.com/oviron/xiaomi-cloud-mcp/releases/latest"><img src="https://img.shields.io/github/v/release/oviron/xiaomi-cloud-mcp?style=flat-square&labelColor=162B3D&color=FF8A3D" alt="Последний релиз"></a>
<a href="https://github.com/oviron/xiaomi-cloud-mcp/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/oviron/xiaomi-cloud-mcp/ci.yml?branch=main&label=CI&style=flat-square&labelColor=162B3D" alt="CI"></a>
<img src="https://img.shields.io/badge/python-3.11--3.14-2B6CB0?style=flat-square&labelColor=162B3D" alt="Python 3.11-3.14">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2B6CB0?style=flat-square&labelColor=162B3D" alt="Лицензия MIT"></a>
</p>

</div>

# xiaomi-cloud-mcp

MCP-сервер, через который ИИ-агент видит устройства вашего аккаунта Xiaomi Mi Home и управляет ими: Yeelight, Mijia и
другими из экосистемы Xiaomi, в любом облачном регионе (cn, de, us, ru, sg, i2). Он использует тот же облачный API, что
и приложение Mi Home, поэтому работает откуда угодно, а не только из домашней сети.

Названия свойств и действий берутся из открытого каталога [miot-spec.org](https://miot-spec.org): агент работает с
`light` и `brightness`, а не с номерами `siid` и `piid`. Вход — по QR-коду или ссылке, пароль сервер не видит.

**Статус:** бета. Python 3.11–3.14, MCP SDK 1.x и 2.x; в CI проверяется на Linux и macOS, на Windows не проверялся.
Неофициальный проект: с Xiaomi не связан, а API приложения не документирован и может измениться.

## Пример

> Сделай настольную лампу тёплой и неяркой.

Агент вызывает (пример, названия вымышлены):

```text
light(device="настольная лампа", brightness=30, color_temp_k=2700)
  -> {"device": "Настольная лампа", "set": {"on": true, "brightness": 30, "color-temperature": 2700}}
```

## Что сервер читает и что меняет

- **Читает:** устройства аккаунта — id, название, модель, дом, комнату, состояние «в сети» — а также спецификацию
  устройства и значения читаемых свойств, кроме сервиса `device-information`.
- **Меняет и запускает:** меняет любое свойство, доступное для записи, и запускает любое действие из спецификации
  устройства. Это касается и бытовой техники, не только ламп.
- **Меняет в аккаунте:** `rename_device` и `set_room` правят сам дом, поэтому новое название или комната появятся в
  приложении Mi Home.

Ответы инструментов получают ваш MCP-клиент и языковая модель, с которой он работает. Инструменты, которые что-то
меняют, помечены особо, чтобы клиент мог спрашивать вас перед каждым вызовом.

## Установка

Нужны [uv](https://docs.astral.sh/uv/getting-started/installation/) и Git. Если подходящего Python нет, uv скачает его
сам.

```bash
uv tool install git+https://github.com/oviron/xiaomi-cloud-mcp
```

Если после этого терминал не находит команду, выполните `uv tool update-shell` и откройте новое окно.

Чтобы остаться на одной версии, добавьте в конец адреса её тег: `@v0.1.2`. В
[релизах](https://github.com/oviron/xiaomi-cloud-mcp/releases) лежат также wheel, `SHA256SUMS` и подтверждение сборки,
которое можно проверить через GitHub CLI:

```bash
gh release download v0.1.2 --repo oviron/xiaomi-cloud-mcp --pattern '*.whl'
gh attestation verify xiaomi_cloud_mcp-0.1.2-py3-none-any.whl --repo oviron/xiaomi-cloud-mcp
```

## Вход

```bash
xiaomi-cloud-mcp login
xiaomi-cloud-mcp status
```

`login` печатает QR-код и ссылку. Отсканируйте код значком сканера в приложении Mi Home или Xiaomi Home либо откройте
ссылку и войдите. Срок действия кода задаёт Xiaomi, это около пяти минут. `--png qr.png` сохранит код картинкой.
`status` показывает сохранённый id пользователя и регионы.

Данные аккаунта с токеном хранятся в `~/.config/xiaomi-cloud-mcp/account.json`, см.
[Безопасность](#безопасность-и-отзыв-доступа).

## Подключение клиента

MCP-клиент — это программа, в которой работает агент. Она сама запускает сервер и общается с ним через stdio.

**Claude Code**

```bash
claude mcp add --scope user xiaomi-cloud -- xiaomi-cloud-mcp
```

**Codex**

```bash
codex mcp add xiaomi-cloud -- xiaomi-cloud-mcp
```

или в `~/.codex/config.toml`:

```toml
[mcp_servers.xiaomi-cloud]
command = "xiaomi-cloud-mcp"
```

**Claude Desktop**

Откройте **Settings > Developer > Edit Config**, добавьте сервер в `claude_desktop_config.json`, затем полностью
закройте и снова откройте приложение. Настольные приложения часто не видят `PATH` терминала, поэтому укажите полный
путь: его выведет `which xiaomi-cloud-mcp`.

```json
{
  "mcpServers": {
    "xiaomi-cloud": {
      "command": "/full/path/to/xiaomi-cloud-mcp"
    }
  }
}
```

**Cursor**

В `~/.cursor/mcp.json` или, для одного проекта, в `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "xiaomi-cloud": {
      "type": "stdio",
      "command": "/full/path/to/xiaomi-cloud-mcp"
    }
  }
}
```

## Инструменты

| Инструмент      | Доступ        | Что делает                                                                                                 |
| --------------- | ------------- | ---------------------------------------------------------------------------------------------------------- |
| `list_devices`  | чтение        | Устройства: id, название, модель, в сети ли, дом и комната                                                 |
| `get_device`    | чтение        | Одно устройство: спецификация без `device-information` и значения читаемых свойств, которые вернуло облако |
| `set_property`  | **изменение** | Задать свойство по названию сервиса и свойства (или по id)                                                 |
| `call_action`   | **изменение** | Выполнить действие по названию сервиса и действия (или по id)                                              |
| `light`         | **изменение** | Для ламп одним вызовом: включение, яркость, температура белого, цвет RGB                                   |
| `rename_device` | **изменение** | Переименовать устройство в аккаунте                                                                        |
| `set_room`      | **изменение** | Перенести устройство в другую существующую комнату его дома                                                |

`device` — это id, название или часть названия, которая подходит только одному устройству.

## Настройка

Обязательных настроек нет. Переменные окружения:

| Переменная            | По умолчанию                              | Назначение                                    |
| --------------------- | ----------------------------------------- | --------------------------------------------- |
| `XIAOMI_CLOUD_CONFIG` | `~/.config/xiaomi-cloud-mcp/account.json` | Где хранятся данные аккаунта                  |
| `XIAOMI_CLOUD_CACHE`  | `~/.cache/xiaomi-cloud-mcp`               | Спецификации с miot-spec.org, хранятся 7 дней |

Чтобы подключить второй аккаунт, войдите с `XIAOMI_CLOUD_CONFIG`, указывающей на другой файл, и добавьте сервер в клиент
ещё раз — под другим именем и с той же переменной:

```bash
XIAOMI_CLOUD_CONFIG=~/.config/xiaomi-cloud-mcp/second.json xiaomi-cloud-mcp login
claude mcp add --scope user xiaomi-cloud-2 -e XIAOMI_CLOUD_CONFIG="$HOME/.config/xiaomi-cloud-mcp/second.json" -- xiaomi-cloud-mcp
```

## Как это работает

1. `login` сохраняет долгоживущий токен аккаунта (pass token). По нему сервер сам получает и обновляет короткоживущий
   токен для запросов (service token).
2. При первом обращении он спрашивает устройства во всех шести регионах и запоминает те, где они нашлись.
3. Запросы подписываются и шифруются RC4 так же, как это делает приложение Mi Home.
4. Для каждой модели сервер скачивает спецификацию с miot-spec.org: по ней он переводит названия в id и проверяет, можно
   ли менять свойство.

Сервер обращается к `account.xiaomi.com`, `sts.api.io.mi.com`, `api.io.mi.com` с региональными адресами и к
`miot-spec.org`: тот узнаёт тип ваших устройств, но не получает данных аккаунта.

## Ограничения

- Если для модели устройства на miot-spec.org нет опубликованной спецификации, устройство видно в списке, но прочитать
  его свойства и управлять им нельзя.
- Список устройств держится в памяти, пока сервер работает. Добавив устройство в приложении, вызовите `list_devices` с
  `refresh=true`.
- Регионы запоминаются при первом обращении. Если позже появятся устройства в другом регионе, войдите заново и
  перезапустите MCP-сервер или клиент.
- `set_room` работает с уже существующими комнатами и новых не создаёт.

## Безопасность и отзыв доступа

Токен аккаунта (pass token) даёт доступ к вашему аккаунту Xiaomi и действует долго. Он лежит открытым текстом в
`~/.config/xiaomi-cloud-mcp/account.json`, читать файл может только ваш пользователь (права `0600`). Не передавайте этот
файл и не добавляйте его в git. Если каталога нет, сервер создаёт его с правами `0700`; права существующего каталога он
не меняет.

Чтобы закрыть доступ, смените пароль на [id.mi.com](https://id.mi.com). По справке Xiaomi, это завершает сеансы на всех
устройствах, где ещё используется старый пароль. С токеном этого сервера это не проверялось.

Как сообщить об уязвимости — в [политике безопасности](https://github.com/oviron/.github/blob/main/SECURITY.md).

## Обновление и удаление

```bash
uv tool upgrade xiaomi-cloud-mcp
```

После обновления перезапустите клиент. Что изменилось — в [CHANGELOG](CHANGELOG.md) (на английском).

Чтобы удалить всё вместе с данными аккаунта:

```bash
claude mcp remove --scope user xiaomi-cloud   # или: codex mcp remove xiaomi-cloud
uv tool uninstall xiaomi-cloud-mcp
rm -r ~/.config/xiaomi-cloud-mcp
rm -r ~/.cache/xiaomi-cloud-mcp
```

Удаление сервера не отзывает доступ к аккаунту; как это сделать — [выше](#безопасность-и-отзыв-доступа).

## Если что-то не работает

| Сообщение                         | Что делать                                                                                                                                                                                         |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `not logged in`                   | Выполните `xiaomi-cloud-mcp login`.                                                                                                                                                                |
| `the Xiaomi login has expired`    | Токен аккаунта больше не действует. Выполните `xiaomi-cloud-mcp login` и перезапустите MCP-сервер или клиент.                                                                                      |
| `no devices on any Xiaomi server` | Ни один регион не вернул устройств. Либо в аккаунте их нет (проверьте, что это тот же аккаунт, что и в Mi Home), либо запросы не прошли: повторите, а затем войдите заново и перезапустите сервер. |
| `no MIoT spec for model ...`      | На miot-spec.org нет опубликованной спецификации этой модели, см. [Ограничения](#ограничения).                                                                                                     |
| `device ... matches N devices`    | В сообщении перечислены подходящие названия. Укажите более длинную часть или id.                                                                                                                   |
| `QR login timed out`              | Срок действия кода истёк. Запустите `login` ещё раз.                                                                                                                                               |
| `request to ... failed: ...`      | Нет связи с этим сервером Xiaomi или с miot-spec.org либо ответ не пришёл вовремя. Проверьте сеть и повторите.                                                                                     |

Если клиент вообще не может запустить сервер, укажите полный путь к команде, как в примере для Claude Desktop.

## Разработка

```bash
git clone https://github.com/oviron/xiaomi-cloud-mcp
cd xiaomi-cloud-mcp
uv run pytest                            # без сети и аккаунта
uv run --with 'mcp<2' python -m pytest   # то же с MCP SDK 1.x
uv run ruff check . && uv run ruff format --check .
uv build
```

При отправке тега `v*` GitHub Actions собирает пакет и публикует релиз.
[Как участвовать](https://github.com/oviron/.github/blob/main/CONTRIBUTING.md).

## Связанные проекты

- [yandex-station-mcp](https://github.com/oviron/yandex-station-mcp): речь, команды Алисе и громкость на Яндекс
  Станциях.
- [tuya-sharing-mcp](https://github.com/oviron/tuya-sharing-mcp): устройства Tuya из Smart Life и Tuya Smart.
- [yandex-iot-mcp](https://github.com/oviron/yandex-iot-mcp): устройства, группы и сценарии Умного дома Яндекса через
  официальный API.
- [dreame-cli](https://github.com/oviron/dreame-cli): CLI и MCP-сервер для роботов-пылесосов Dreame.

## Лицензия и благодарности

[MIT](LICENSE). Подпись запросов и шифрование RC4 сделаны по образцу
[Xiaomi-cloud-tokens-extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor) (MIT). Спецификации
устройств — с [miot-spec.org](https://miot-spec.org).
