# Комбайн конкурентной разведки (Fireprom)

Комплексная система для мониторинга конкурентов в нише производства и продажи технических, противопожарных и подъездных дверей (Санкт-Петербург и СЗФО).

Проект объединяет два независимых микросервиса в единую экосистему:
1. **Ценовая разведка (E-commerce Scraper)** — реальный парсинг цен конкурентов.
2. **SEO-Аналитика** — анализ поисковой видимости и упущенной семантики.

## 🏗️ Архитектура проектов

### 1. Модуль парсинга цен (`/razvedka`)
* **Порт по умолчанию:** `8000`
* **Стек:** Python (`http.server`), SQLite, Vanilla JS.
* **Функционал:** 
  * Сбор цен с сайтов конкурентов (с соблюдением `robots.txt` и задержками).
  * Сопоставление товаров с номенклатурой `fire-prom.ru`.
  * Расчет индекса цен (кто демпингует, а кто завышает).
  * Мониторинг истории цен и уведомления об изменениях.
* **Запуск:** `cd razvedka && python3 server.py`

### 2. Модуль SEO-аналитики (`/spywords-mvp`)
* **Порт по умолчанию:** `8001`
* **Стек:** Python (Flask), SQLite, Vanilla JS.
* **Функционал:**
  * Срезы по регионам (СПб, ЛО, СЗФО).
  * Битва доменов (пересечение семантики).
  * Gap-анализ (поиск фраз, где конкуренты в ТОПе, а вас нет).
  * Графики динамики видимости.
* **Запуск:** `cd spywords-mvp && python3 app.py`

*Примечание: Модуль SEO в текущей версии использует синтетические данные (`demo-generator`), но архитектура готова к подключению реальных API (DataForSEO / Яндекс.Вордстат).*

## 🚀 Быстрый старт (на локальной машине)

Для работы требуются только Python 3 и установленные зависимости.

1. Склонируйте репозиторий:
   ```bash
   git clone https://github.com/lomachenkogennady-design/fireprom-razvedka.git
   cd fireprom-razvedka

## Bootstrap БД и запуск (для агентов)

База `razvedka/data/seo.db` не хранится в git. Симлинк `spywords-mvp/data/spyscope.db` ведёт на `../../razvedka/data/seo.db`, поэтому после клонирования создайте БД:

~~~bash
python3 _archive/build_door_seo.py
python3 _archive/door_seo_v2.py
~~~

Запуск серверов (Termux):

~~~bash
(cd ~/fireprom_combine/razvedka && RAZVEDKA_NO_SCHEDULER=1 python3 server.py > ~/razvedka.log 2>&1 &)
(cd ~/fireprom_combine/spywords-mvp && python3 app.py > ~/spyscope.log 2>&1 &)
(python3 ~/fireprom_combine/_archive/gateway.py > ~/gateway.log 2>&1 &)
~~~

Проверка: `http://127.0.0.1:8080/` (Разведка), `/seo/` (SpyScope), `/api/seo/gap`, `/seo/api/gap`.

Офлайн-сборка:

~~~bash
cd razvedka && python3 tools/make_snapshot.py && python3 tools/make_preview.py
~~~

Android-клиент и офлайн-UI: `https://github.com/genn1970nnady-dev/razvedka-mobile.git`
