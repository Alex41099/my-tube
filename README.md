# my-tube

Личная страница-прослойка над YouTube: показывает только ролики из заранее заданного списка каналов, с фильтром по тегам и встроенным плеером. Никакого поиска, рекомендаций, комментариев и переходов на youtube.com.

- Хостинг: GitHub Pages (из папки `docs/`).
- Сборка: GitHub Actions, раз в сутки и по кнопке.
- Правки: только через коммит в `channels.yaml`.

## Как добавить канал

1. Узнай `channel_id` (строка вида `UC...` из 24 символов). Самый простой путь — открыть канал на YouTube, `View page source` и найти `"channelId":"UC..."`.
2. Добавь запись в `channels.yaml`:
   ```yaml
   channels:
     - id: UCxxxxxxxxxxxxxxxxxxxxxx
       name: Имя канала
       tags: [docs, interview]

   tags:
     docs: Документалистика
     interview: Интервью
   ```
3. Каждый тег, который ты используешь в канале, должен быть объявлен в верхнем словаре `tags`.
4. Закоммить изменение в `main` — workflow сам пересоберёт `docs/feed.json` и задеплоит страницу.

## Запуск локально

```bash
python3 -m pip install pyyaml
python3 scripts/build_feed.py
```

Результат — `docs/feed.json`. Чтобы посмотреть страницу:

```bash
python3 -m http.server --directory docs 8000
# открой http://localhost:8000
```

## Как включить Pages

1. Settings → Pages.
2. Source: `GitHub Actions`.
3. Первый запуск: Actions → `build-and-deploy` → `Run workflow`.

После успешного деплоя страница будет на `https://<user>.github.io/my-tube/`.

## Настройки в `channels.yaml`

- `max_videos_per_channel` — сколько свежих роликов брать с одного канала (по умолчанию 15).
- `max_age_days` — максимальный возраст ролика в днях (365).
- `shorts: false` — исключать Shorts. Проверка через HTTP HEAD на `/watch?v=ID` и чтение `Location` (эвристика, но рабочая).
