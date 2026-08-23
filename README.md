# CLI-поиск недвижимости на Циан

Консольное приложение на Python для поиска объявлений о недвижимости на [cian.ru](https://www.cian.ru)
с использованием LLM для извлечения фильтров из естественного языка и формирования кратких рекомендаций.

Поиск выполняется прямым HTTP-запросом к `cat.php` (обход Cloudflare через `cloudscraper`) с парсингом
HTML через BeautifulSoup. LLM используется **только** для двух задач: извлечение фильтров из текста
пользователя и краткое сравнение реально найденных объявлений. LLM не ищет объявления сама и не выдумывает их.

## Возможности

- Запрос обычным русским языком: «Снять двушку в Москве у метро Речной вокзал до 120 тысяч, можно с собакой».
- Одноразовый запрос из командной строки и интерактивный режим.
- Сохранение фильтров между запусками (`.realestate_state.json`), сброс через `--new` или `/reset`.
- Команды `/help`, `/filters`, `/reset`, `/repeat`, `/exit`.
- Детерминированное ранжирование (Python scoring) + человекочитаемая рекомендация LLM.
- Красивый вывод через Rich: таблицы, панели, цвета, корректные ₽ и м².

## Архитектура pipeline

```
Пользователь → LLM (extract_filters) → merge_filters → CianService.search
            → normalize → apply_post_filters → rank_listings
            → LLM (recommend) → Rich UI
```

1. Пользователь вводит запрос (CLI-аргумент или интерактивно).
2. `LLMService.extract_filters_chain` извлекает `FilterUpdate` (Pydantic structured output).
3. `merge_filters` объединяет обновление с предыдущими фильтрами (детерминированно, не через LLM).
4. `CianService.search` запрашивает `cat.php` через `CianHttpParser` (cloudscraper + BeautifulSoup).
5. Сырой HTML нормализуется в модель `Listing`.
6. `apply_post_filters` применяет фильтры, недоступные в URL Циан.
7. `rank_listings` ранжирует детерминированным scoring (score + reasons).
8. `LLMService.recommend_listings_chain` формирует краткую рекомендацию по топ-N объявлениям.
9. `UI` (Rich) выводит таблицу фильтров и карточки рекомендаций.
10. Фильтры сохраняются в `.realestate_state.json`.

## Структура проекта

```
cian_cli/
├── __init__.py   # пустой (без реэкспортов — избегаем циклов импорта)
├── config.py    # env, логгер, STATE_FILE, HARD_TOP_N, SEARCH_TIMEOUT_SECONDS
├── errors.py     # CianSearchError, CianTimeoutError, CianCaptchaError, LLMError
├── models.py     # SearchFilters, FilterUpdate, Listing, RankedListing, LLMRecommendation(Item)
├── metro.py      # маппинги город→метро/регион, _resolve_metro, find_metro_id
├── parser.py     # CianHttpParser (cloudscraper + BeautifulSoup)
├── service.py    # CianCache + CianService (search, normalize, post_filters, rank)
├── prompts.py    # тексты промптов (EXTRACT_FILTERS_SYSTEM, RECOMMEND_SYSTEM)
├── llm.py        # LLMService (цепочки langchain)
├── state.py      # StateStore + merge_filters
├── ui.py         # UI (Rich)
└── app.py        # App + main() — оркестрация, таймаут, interactive/run_once
script.py         # тонкая обёртка: реэкспорты + точка входа
tests/            # unit-тесты (filters, normalization, ranking)
```

## Установка

Требуется Python 3.11+ (тестировалось на 3.14).

```bash
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/macOS
pip install -r requirements.txt
```

## Настройка .env

Скопируйте `.env.example` в `.env` и заполните ключ OpenRouter (или OpenAI-compatible API):

```bash
cp .env.example .env       # Linux/macOS
copy .env.example .env     # Windows
```

```dotenv
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=openai/gpt-4o-mini
TEMPERATURE=0.1
LOG_LEVEL=INFO
MAX_LISTINGS_TO_ANALYZE=5
SEARCH_CACHE_TTL_SECONDS=300
SEARCH_TIMEOUT_SECONDS=60
LLM_TIMEOUT_SECONDS=30
LLM_MAX_RETRIES=2
```

| Переменная | Назначение |
|---|---|
| `OPENROUTER_API_KEY` | Ключ OpenRouter (или `OPENAI_API_KEY`). |
| `OPENROUTER_BASE_URL` | Базовый URL API (или `OPENAI_BASE_URL`). |
| `OPENROUTER_MODEL` | Идентификатор модели (или `OPENAI_MODEL`). |
| `TEMPERATURE` | Температура сэмплинга LLM (по умолчанию 0.1). |
| `MAX_LISTINGS_TO_ANALYZE` | Сколько объявлений ранжировать и отдавать LLM (1–10, по умолчанию 5). |
| `SEARCH_CACHE_TTL_SECONDS` | TTL in-memory кэша поиска (по умолчанию 300). |
| `SEARCH_TIMEOUT_SECONDS` | Жёсткий таймаут HTTP-запроса к Циан (по умолчанию 60). |
| `LLM_TIMEOUT_SECONDS` | Таймаут запроса к LLM (по умолчанию 30). |
| `LLM_MAX_RETRIES` | Число ретраев LLM (по умолчанию 2). |

## Примеры запуска

Одноразовый запрос:

```bash
python script.py "Снять двухкомнатную квартиру в Москве до 120 тысяч, можно с собакой"
```

Покупка с фильтром по метро:

```bash
python script.py "покупка 2комнатной в москве речной вокзал бюджет до 20 млн"
```

Интерактивный режим:

```bash
python script.py
# Поиск недвижимости > Хочу снять двушку у метро Речной вокзал, до 120 тысяч
# Поиск недвижимости > Только до 10 минут пешком от метро
# Поиск недвижимости > /filters
# Поиск недвижимости > /exit
```

Сброс сохранённого состояния и новый интерактивный сеанс:

```bash
python script.py --new
```

## Интерактивные команды

| Команда | Действие |
|---|---|
| `/help` | Справка и примеры запросов. |
| `/filters` | Показать активные фильтры (Rich-таблица). |
| `/reset` | Сбросить фильтры и сохранённое состояние. |
| `/repeat` | Повторить поиск с текущими фильтрами без нового LLM-извлечения. |
| `/exit`, `/quit` | Выход. |

## Запуск тестов и линтера

```bash
python -m pytest          # unit-тесты
ruff check .              # линтер
python -m compileall .    # проверка компиляции
```

## Как работает поиск

Парсер `CianHttpParser` делает HTTP-запрос к `https://www.cian.ru/cat.php` через `cloudscraper`
(обход Cloudflare-челленджей) и парсит HTML напрямую: `article[data-name="CardComponent"]` → `Listing`.
Ранее использовалась библиотека `cianparser`, но она перестала парсить новую вёрстку Циан и зависала —
от неё оставлено только использование справочника станций метро (`cianparser.constants.METRO_STATIONS`).

Обнаружение CAPTCHA: если HTML содержит `captcha`, но не содержит `CardComponent`, парсер
бросает `CianCaptchaError` (3 ретрая с паузами 5с/10с). Скрипт не обходит защиту, а сообщает пользователю.

## Известные ограничения

- Прямой HTML-парсинг чувствителен к изменению вёрстки Циан — при изменении селекторов парсер нужно обновлять.
- Циан может возвращать CAPTCHA или блокировать запросы — скрипт не обходит защиту, а сообщает об ошибке.
- Данные о животных, детях, залоге и времени пешком до метро есть не во всех объявлениях —
  такие поля помечаются как «не указано» и не исключают объявление автоматически.
- Поиск выполняется только по одной первой станции метро из списка; остальные фильтруются в Python.
- Ранжирование детерминированное (Python scoring), LLM не занимается численным ранжированием.

## Обработка ошибок

Скрипт не падает с traceback, а показывает понятные сообщения:

- Нет API-ключа → подсказка создать `.env` на основе `.env.example`.
- Не указан тип сделки → «Уточните: вы хотите купить или арендовать недвижимость?»
- Не указан город → «Уточните город поиска.»
- Таймаут Циан → подсказка про Cloudflare/перегрузку и повтор.
- CAPTCHA → подсказка подождать или открыть Циан в браузере.
- Ошибка LLM → fallback-рекомендация (детерминированная) + подсказка переформулировать запрос.

Технические детали пишутся в `realestate_cli.log` (без секретов и ключей).

## Предупреждение

Используйте скрипт ответственно и соблюдайте правила сайта Циан, `robots.txt` и применимое
законодательство. Скрипт не предназначен для массового парсинга и не реализует агрессивные
техники обхода защиты.
