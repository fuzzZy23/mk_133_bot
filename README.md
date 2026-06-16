# Telegram-бот язвительных комментариев

Небольшой бот для групп и супергрупп Telegram. Пользователь отвечает реплаем на текст или фото, упоминает бота через `@username`, а бот отправляет короткий комментарий от Gemini. Обычные сообщения без упоминания бот игнорирует.

Бот не хранит историю и пользовательские данные, не использует базу данных и перечитывает файлы промпта при каждом вызове.

## Подготовка

Для тестового запуска на macOS нужен Python 3.12+. Для серверного запуска нужны Docker и Docker Compose.

1. Откройте [BotFather](https://t.me/BotFather), выполните `/newbot` и сохраните выданный токен.
2. Откройте настройки бота в BotFather и отключите Privacy Mode через `/setprivacy`, если бот должен видеть обычные сообщения и реплаи в группе.
3. Добавьте бота в нужную группу.
4. Получите Gemini API key в [Google AI Studio](https://aistudio.google.com/app/apikey).

## Настройка

Создайте `.env` из примера:

```bash
cp .env.example .env
```

Заполните как минимум:

```dotenv
TELEGRAM_BOT_TOKEN=токен_от_BotFather
GEMINI_API_KEY=ключ_Gemini
BOT_USERNAME=username_бота_без_знака_собаки
```

`ALLOWED_CHAT_IDS` принимает разделённые запятыми Telegram chat ID. Пустое значение разрешает все группы. Для супергрупп ID обычно начинается с `-100`.

Основной стиль находится в `config/prompt.txt`, дополнительный локальный контекст — в `config/chat_context.txt`. Оба файла перечитываются при каждом запросе, поэтому контейнер после их изменения перезапускать не нужно.

## Тестовый запуск на macOS

Если Python 3.12 ещё не установлен:

```bash
brew install python@3.12
```

Создайте и заполните `.env`:

```bash
cp .env.example .env
```

Запустите бота локально:

```bash
./scripts/run-local.sh
```

Скрипт сам создаст `.venv`, установит зависимости и запустит `python -m app.main`. Бот работает в текущем терминале; остановить его можно через `Ctrl+C`.

Если macOS скажет `permission denied`, запустите так:

```bash
bash scripts/run-local.sh
```

Для локального теста добавьте бота в Telegram-группу и вызовите его реплаем:

```text
@my_comment_bot оцени
```

## Запуск на Linux-сервере через Docker

На Linux-сервере один раз включите автоматический запуск Docker и containerd:

```bash
sudo systemctl enable --now docker.service
sudo systemctl enable --now containerd.service
```

На Debian и Ubuntu Docker обычно уже включён при установке, но эти команды безопасно фиксируют нужное состояние.

```bash
docker compose up -d --build
```

В `docker-compose.yml` задана политика `restart: always`. После создания контейнера командой выше бот будет автоматически запускаться при старте Docker, включая перезагрузку Linux-сервера. Отдельный systemd-unit для Compose не требуется.

Проверить политику перезапуска:

```bash
docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' telegram-comment-bot
```

Ожидаемый результат:

```text
always
```

Проверка после перезагрузки сервера:

```bash
sudo reboot
# После повторного подключения:
docker ps --filter name=telegram-comment-bot
docker logs --tail 50 telegram-comment-bot
```

Посмотреть логи:

```bash
docker logs -f telegram-comment-bot
```

Перезапустить:

```bash
docker compose restart
```

Остановить:

```bash
docker compose down
```

Важно: `docker compose down` удаляет контейнер. После этого автозапуск невозможен, пока контейнер снова не будет создан через `docker compose up -d`. Для временной остановки используйте `docker compose stop`; с политикой `always` контейнер снова запустится после перезапуска Docker или сервера.

## Использование

В группе ответьте реплаем на текст или фотографию и напишите, например:

```text
@my_comment_bot оцени
```

Фото отправляется в Gemini только на время обработки. Временный файл после запроса удаляется. Стикеры, видео, голосовые и документы в MVP не поддерживаются.

## Если бот видит апдейты, но молчит

Если в логах есть строки вида `Update id=... is handled`, но нет `Bot invoked in chat_id=...`, значит бот получил сообщение, но проигнорировал его на раннем фильтре.

Для диагностики временно включите подробные логи в `.env`:

```dotenv
LOG_LEVEL=DEBUG
```

Перезапустите локальный запуск или контейнер и повторите тест. В логах появится причина: не тот тип чата, нет точного mention, сообщение от самого бота или chat ID не входит в `ALLOWED_CHAT_IDS`.

Проверьте самое частое:

```dotenv
BOT_USERNAME=mk_133_bot
ALLOWED_CHAT_IDS=
```

Вызов должен быть именно реплаем на исходный текст или фото:

```text
@mk_133_bot оцени
```

Если используете `ALLOWED_CHAT_IDS`, chat ID из лога должен быть в этом списке. Если бот не видит реплаи в группе, отключите Privacy Mode у бота через BotFather: `/setprivacy` → выбрать бота → `Disable`.

После отключения Privacy Mode отправьте в группу новое тестовое сообщение или фото и отвечайте уже на него. Старые сообщения, которые бот не видел до смены privacy-настройки, Telegram может не передать как полноценный `reply_to_message`.

Проверить, что Telegram действительно применил настройку:

```bash
.venv/bin/python scripts/check-telegram-access.py
```

Ожидаемое значение:

```text
can_read_all_group_messages: True
```

Если там `False`, удалите бота из группы, добавьте заново и снова отправьте новое тестовое сообщение. Если `webhook_url` не пустой, его нужно удалить перед polling-запуском.

## Если Gemini пишет про регион

Ошибка в логах:

```text
User location is not supported for the API use.
```

означает, что Telegram-часть уже работает: бот увидел reply, определил тип исходного сообщения и дошёл до вызова Gemini. Дальше запрос отклонил Google из-за региона, из которого выполняется API-запрос.

Проверьте официальный список доступных стран и территорий: [Available regions for Google AI Studio and Gemini API](https://ai.google.dev/gemini-api/docs/available-regions).

Рабочие варианты:

1. Запустить бота на сервере в регионе, где Gemini API доступен.
2. Использовать Google Cloud / Vertex AI Gemini, если ваш Google Cloud проект и биллинг поддерживают нужный регион.
3. Подключить другой LLM-провайдер вместо Gemini.

## Локальная проверка

Установите зависимости в виртуальное окружение и запустите стандартные unit-тесты:

```bash
python -m unittest discover -s tests -v
```

Используется официальный пакет `google-genai`: он поддерживает актуальный Gemini API, асинхронные запросы и мультимодальные входные данные.
