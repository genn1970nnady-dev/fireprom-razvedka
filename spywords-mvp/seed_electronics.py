# -*- coding: utf-8 -*-
"""
SpyScope MVP — детерминированный генератор демо-данных.

Генерирует правдоподобную картину рынка электроники (Москва, 30 дней):
  - справочник доменов с «силой» SEO/PPC, меняющейся во времени (у sbermegamarket.ru — взлёт);
  - ~1 300 фраз с частотностью (Wordstat), CPC и интентом;
  - ежедневные срезы позиций в Yandex/Google (таблица domain_keyword_stats);
  - текущие рекламные объявления + оценки CPC/кликов/дневного бюджета (ads);
  - роллап domain_daily (аналог материализованного представления).

ВАЖНО: генератор — это временная «заглушка источника данных».
Чтобы перейти на боевые данные, достаточно написать ETL-задание
(например, на DataForSEO SERP API + Wordstat), которое будет делать INSERT
в те же таблицы с crawl_source='dataforseo'. Остальной код (API, фронтенд,
агрегаты) менять не нужно. Идемпотентность обеспечивается UNIQUE-ключами.
"""
import hashlib
import math
import random
import sqlite3
import sys
from datetime import date, timedelta

DAYS = 30
END_DATE = date(2026, 11, 16)
START_DATE = END_DATE - timedelta(days=DAYS - 1)
ENGINES = ('yandex', 'google')
GOOGLE_WEIGHT = 0.4  # доля Google в суммарной оценке трафика; Yandex = 0.6

# ---------- Справочник конкурирующих доменов ----------
# seo_strength_start/end — «сила выдачи» от/к на конец окна (для трендов-взлётов)
DOMAINS = [
    # domain, title, strength_start, strength_end, ppc_affinity
    ('dns-shop.ru',       'DNS — цифровая и бытовая техника', 0.90, 0.92, 0.75),
    ('mvideo.ru',         'М.Видео — электроника и бытовая техника', 0.88, 0.87, 0.35),
    ('citilink.ru',       'Ситилинк — электроника и техника', 0.82, 0.83, 0.65),
    ('eldorado.ru',       'Эльдорадо — электроника и бытовая техника', 0.80, 0.71, 0.80),
    ('sbermegamarket.ru', 'СберМегаМаркет — маркетплейс',    0.55, 0.80, 0.60),
    ('holodilnik.ru',     'Holodilnik.ru — бытовая техника', 0.50, 0.49, 0.40),
]

# ---------- Товары ниши и их «популярность» (лог-шкала) ----------
PRODUCTS = [
    # (товар, базовая популярность 0..1)
    ('смартфон', 1.00), ('телевизор', 0.95), ('ноутбук', 0.97), ('холодильник', 0.93),
    ('стиральная машина', 0.90), ('пылесос', 0.82), ('микроволновая печь', 0.74),
    ('моноблок', 0.52), ('планшет', 0.80), ('наушники', 0.85), ('телевизор 55 дюймов', 0.70),
    ('кондиционер', 0.78), ('роутер wifi', 0.65), ('игровая приставка', 0.76), ('монитор', 0.72),
    ('посудомоечная машина', 0.60), ('электрическая плита', 0.55), ('кофемашина', 0.68),
    ('мультиварка', 0.50), ('фен', 0.45), ('утюг', 0.38), ('электрический чайник', 0.47),
    ('блендер', 0.52), ('мясорубка', 0.30), ('соковыжималка', 0.28), ('тостер', 0.33),
    ('вафельница', 0.22), ('аэрогриль', 0.25), ('робот-пылесос', 0.62), ('электросамокат', 0.58),
    ('умные часы', 0.79), ('фитнес-браслет', 0.44), ('клавиатура', 0.55), ('мышь', 0.57),
    ('ssd накопитель', 0.48), ('внешний жесткий диск', 0.42), ('флешка', 0.40), ('видеокарта', 0.66),
    ('процессор', 0.60), ('материнская плата', 0.46), ('блок питания', 0.30), ('корпус для пк', 0.26),
    ('оперативная память', 0.43), ('веб-камера', 0.38), ('колонки', 0.35), ('саундбар', 0.41),
    ('электронная книга', 0.34), ('проектор', 0.29), ('тв-приставка', 0.51), ('домофон', 0.24),
    ('газовая плита', 0.39), ('духовой шкаф', 0.36), ('вытяжка', 0.31), ('посудомоечная машина встраиваемая', 0.27),
    ('водонагреватель', 0.37), ('обогреватель', 0.49), ('тепловентилятор', 0.32), ('увлажнитель воздуха', 0.34),
    ('очиститель воздуха', 0.28), ('ионизатор', 0.15), ('сушилка для белья', 0.12), ('парогенератор', 0.16),
    ('электробритва', 0.33), ('эпилятор', 0.20), ('лазерный принтер', 0.44), ('мфу', 0.47),
    ('сканер', 0.19), ('plotter', 0.08), ('калькулятор', 0.10), ('лампа светодиодная', 0.23),
    ('розетка с usb', 0.14), ('тройник', 0.11), ('удлинитель', 0.21), ('сетевой фильтр', 0.18),
    ('инверторный генератор', 0.17), ('пауэрбанк', 0.39), ('зарядное устройство', 0.36), ('кабель hdmi', 0.25),
    ('переходник usb c', 0.13),
]

# (шаблон фразы, доля от базовой частотности, интент)
MODIFIERS = [
    ('{p}',                        1.00, 'buy'),
    ('купить {p}',                 0.55, 'buy'),
    ('{p} цена',                   0.36, 'buy'),
    ('{p} купить в москве',        0.13, 'buy'),
    ('заказать {p}',               0.29, 'buy'),
    ('{p} недорого',               0.17, 'buy'),
    ('{p} с доставкой',            0.07, 'buy'),
    ('{p} акция',                  0.06, 'buy'),
    ('{p} цена купить',            0.21, 'buy'),
    ('{p} москва',                 0.15, 'buy'),
    ('{p} отзывы',                 0.26, 'info'),
    ('{p} характеристики',         0.09, 'info'),
    ('{p} обзор',                  0.11, 'info'),
    ('как выбрать {p}',            0.08, 'info'),
]

BRAND_QUERIES = ['официальный сайт', 'каталог', 'скидки', 'распродажа']


def h(s: str) -> str:
    return hashlib.md5(s.encode('utf-8')).hexdigest()


def rng_for(*parts) -> random.Random:
    return random.Random(int(h('|'.join(str(p) for p in parts)), 16))


def ctr_for_position(pos: int) -> float:
    """CTR органической позиции (кривая для Яндекса, близкая к открытой статистике)."""
    return 0.35 * math.exp(-0.35 * (pos - 1))


def build_phrases():
    """Возвращает список (phrase, wordstat_count, cpc, competition, intent, product)."""
    phrases = {}
    for product, pop in PRODUCTS:
        base = int(10 ** (2.7 + 2.9 * pop))  # ~500 .. ~400 000 показов/мес
        for tpl, factor, intent in MODIFIERS:
            phrase = tpl.format(p=product)
            r = rng_for('ws', phrase)
            ws = max(30, int(base * factor * (0.75 + 0.5 * r.random())))
            cpc_base = 10 ** (1.15 + 0.75 * pop + 0.25 * r.random())  # ~14..140 ₽, мед. для головных фраз выше
            if intent == 'info':
                cpc_base *= 0.45
            cpc = round(cpc_base, 2)
            competition = round(min(0.97, max(0.08, 0.45 + 0.0006 * ws**0.5 / 10 + (cpc - 60) / 220 + r.random() * 0.1)), 3)
            competition = min(0.97, max(0.08, competition))
            phrases.setdefault(phrase, (phrase, ws, cpc, competition, intent, product))
    for domain_name, title, *_ in DOMAINS:
        brand = title.split(' — ')[0].lower()
        for bq in BRAND_QUERIES:
            phrase = f'{brand} {bq}'
            r = rng_for('brand', phrase)
            ws = int(8_000 + 60_000 * r.random())
            phrases.setdefault(phrase, (phrase, ws, round(12 + 30 * r.random(), 2), 0.25, 'nav', brand))
    return list(phrases.values())


def effective_strength(domain_row, phrase, day_idx):
    _, _, s0, s1, _ = domain_row
    strength = s0 + (s1 - s0) * (day_idx / (DAYS - 1))
    r = rng_for('fit', domain_row[0], phrase)
    fit = 0.55 + 0.60 * r.random()          # домен может быть силён/слаб в конкретной фразе
    if r.random() < 0.10:                    # ~10% фраз — «профильные» категории домена
        fit = 1.30 + 0.25 * r.random()
    return max(0.04, min(0.97, strength * fit))


def main(db_path: str):
    phrases = build_phrases()
    print(f'Фраз сгенерировано: {len(phrases)}')

    conn = sqlite3.connect(db_path)
    conn.executescript(open('schema.sql', encoding='utf-8').read())
    cur = conn.cursor()

    # ---------- domains ----------
    cur.executemany(
        'INSERT INTO domains(domain, title, niche, region, seo_strength_start, seo_strength_end, ppc_affinity) '
        'VALUES (?,?,?,?,?,?,?)',
        [(d, t, 'электроника и бытовая техника', 'Россия (Москва)', s0, s1, ppc)
         for d, t, s0, s1, ppc in DOMAINS])
    domain_ids = {row[1]: row[0] for row in cur.execute('SELECT id, domain FROM domains')}

    # ---------- keywords ----------
    cur.executemany(
        'INSERT INTO keywords(phrase, wordstat_count, cpc, competition, intent) VALUES (?,?,?,?,?)',
        [(p, ws, cpc, comp, intent) for p, ws, cpc, comp, intent, _ in phrases])
    kw_rows = list(cur.execute('SELECT id, phrase, wordstat_count, cpc, intent FROM keywords'))
    kw_by_phrase = {row[1]: row for row in kw_rows}
    print(f'Ключей в базе: {len(kw_rows)}')

    # ---------- domain_keyword_stats (30 дней) ----------
    stats_rows = []
    rollup = {}  # (date, domain_id, engine) -> [top10, top50, top100, vis_num, vis_den, traffic]
    dates = [START_DATE + timedelta(days=i) for i in range(DAYS)]

    for dom in DOMAINS:
        domain_name, _, _, _, _ = dom
        did = domain_ids[domain_name]
        for di, d in enumerate(dates):
            d_iso = d.isoformat()
            for phrase, ws, cpc, comp, intent, product in phrases:
                kw = kw_by_phrase[phrase]
                for engine in ENGINES:
                    eff = effective_strength(dom, phrase, di)
                    if engine == 'google':
                        eff *= 0.92  # в Google обычно чуть ниже позиции/охват для этих игроков
                    r = rng_for('pos', domain_name, phrase, engine, d_iso)
                    if r.random() >= eff:
                        continue  # вне топ-100 — факта нет
                    mu = 4.35 - 2.65 * eff
                    pos = int(r.lognormvariate(mu, 1.05))
                    pos = max(1, min(100, pos))
                    slug = h(product + phrase)[:10]
                    url = f'https://{domain_name}/catalog/{slug}/'
                    stats_rows.append((d_iso, did, kw[0], engine, pos, url, 'demo-generator'))
                    rr = rollup.setdefault((d_iso, did, engine), [0, 0, 0, 0.0, 0.0, 0.0])
                    ctr = ctr_for_position(pos)
                    ws_eff = ws * (1.0 if engine == 'yandex' else GOOGLE_WEIGHT)
                    rr[0] += pos <= 10
                    rr[1] += pos <= 50
                    rr[2] += pos <= 100
                    rr[3] += ws_eff * ctr
                    rr[4] += ws_eff * 0.35
                    rr[5] += ws_eff / 30 * ctr

    cur.executemany(
        'INSERT INTO domain_keyword_stats(snapshot_date, domain_id, keyword_id, engine, position, url, crawl_source) '
        'VALUES (?,?,?,?,?,?,?)', stats_rows)
    print(f'Строк в domain_keyword_stats: {len(stats_rows)}')

    # ---------- ads (только последний срез — текущие креативы) ----------
    latest = END_DATE.isoformat()
    ad_rows = []
    AD_CTR = {1: 0.120, 2: 0.070, 3: 0.045, 4: 0.020, 5: 0.015}
    for dom in DOMAINS:
        domain_name, _, _, _, ppc = dom
        did = domain_ids[domain_name]
        for phrase, ws, cpc, comp, intent, product in phrases:
            if intent != 'buy':
                continue
            r = rng_for('ad', domain_name, phrase)
            # закупка тем шире, чем выше ppc_affinity и частотность фразы
            prob = ppc * (0.35 + 0.65 * min(1.0, ws / 30_000))
            if r.random() >= prob:
                continue
            kw = kw_by_phrase[phrase]
            engine = 'yandex' if r.random() < 0.92 else 'google'
            ad_position = r.choices([1, 2, 3, 4, 5], weights=[30, 28, 20, 12, 10])[0]
            est_cpc = round(cpc * (0.85 + 0.35 * r.random()), 2)
            est_clicks = round(ws / 30 * AD_CTR[ad_position] * (0.7 + 0.6 * r.random()), 1)
            est_budget = round(est_cpc * est_clicks, 2)
            price = int((0.9 + 2.4 * r.random()) * 1000) * 10
            product_cap = product[0].upper() + product[1:]
            title = r.choice([
                f'{product_cap} — цена от {price:,.0f} ₽, доставка завтра'.replace(',', ' '),
                f'{product_cap} недорого | Рассрочка 0-0-12',
                f'{product_cap} — скидки до −15% в каталоге',
            ])
            text = r.choice([
                f'Официальный дилер: {product} с гарантией. Кредит и рассрочка. Доставка по России, самовывоз из 250+ магазинов.',
                f'{product_cap} по честной цене. Установка и Trade-In. Более 1 000 000 товаров в наличии.',
                f'Скидки на {product} до конца месяца. Оплата при получении. Возврат 30 дней.',
            ])
            display_url = f'https://{domain_name}/catalog/' + h(phrase)[:8]
            ad_rows.append((latest, did, kw[0], engine, title, text, display_url,
                            ad_position, est_cpc, est_clicks, est_budget, 'demo-generator'))
    cur.executemany(
        'INSERT INTO ads(snapshot_date, domain_id, keyword_id, engine, ad_title, ad_text, display_url, '
        'ad_position, est_cpc, est_clicks_day, est_daily_budget, crawl_source) '
        'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', ad_rows)
    print(f'Объявлений в ads (срез {latest}): {len(ad_rows)}')

    # ---------- domain_daily (роллап) ----------
    roll_rows = []
    ad_rows_by_dom_eng = {}
    for row in ad_rows:
        _, did, _, engine = row[0], row[1], row[2], row[3]
        add = row[-2]  # est_daily_budget
        ad_rows_by_dom_eng[(did, engine)] = ad_rows_by_dom_eng.get((did, engine), 0.0) + add
    for (d_iso, did, engine), (t10, t50, t100, vis_num, vis_den, traffic) in rollup.items():
        visibility = round(vis_num / vis_den * 100, 4) if vis_den else 0.0
        spend = ad_rows_by_dom_eng.get((did, engine), 0.0) if d_iso == latest else 0.0
        roll_rows.append((d_iso, did, engine, t10, t50, t100, visibility, round(traffic), round(spend, 2)))
    cur.executemany(
        'INSERT INTO domain_daily(snapshot_date, domain_id, engine, keywords_in_top10, keywords_in_top50, '
        'keywords_in_top100, visibility, est_organic_traffic, est_ad_spend) VALUES (?,?,?,?,?,?,?,?,?)',
        roll_rows)
    print(f'Строк в domain_daily: {len(roll_rows)}')

    conn.commit()
    conn.close()
    print('Готово:', db_path)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/spyscope.db')
