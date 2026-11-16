# -*- coding: utf-8 -*-
"""
SpyScope MVP — генератор демо-данных под fire-prom.ru.
Ниша: технические и противопожарные двери (B2B), Санкт-Петербург и Ленобласть.

Клиент: fire-prom.ru. Конкуренты: 79 реальных доменов (список — ниже).
Региональные срезы: 'spb' (базовая частотность), 'lo' (×0.32), 'szfo' (×1.5).

Замена на боевые данные: ETL (Wordstat + SERP API) пишет в те же таблицы
с crawl_source='dataforseo' — см. README.md. Код API/фронтенда не меняется.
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
GOOGLE_WEIGHT = 0.4

REGIONS = ('spb', 'lo', 'szfo')
REGION_LABEL = {'spb': 'Санкт-Петербург', 'lo': 'Ленинградская область', 'szfo': 'СЗФО'}
WS_REGION   = {'spb': 1.00, 'lo': 0.32, 'szfo': 1.50}
PRES_REGION = {'spb': 1.00, 'lo': 0.85, 'szfo': 0.95}
CPC_REGION  = {'spb': 1.00, 'lo': 0.85, 'szfo': 0.90}
PPC_REGION  = {'spb': 1.00, 'lo': 0.70, 'szfo': 0.75}

MY_DOMAIN = 'fire-prom.ru'

# ---------- 79 конкурентов из списка клиента (проверено: дублей нет) ----------
COMPETITORS = [
    'econom-doors.ru', 'dverimetallv.ru', 'labrador-spb.ru', 'nw-prime.com',
    'spbdveri.ru', 'spbdvery.ru', 'konturopt.ru', 'smk24.ru', 'dverinevada.ru',
    'taifun.ru', 'amk.com.ru', 'za-door.ru', 'toun.spb.ru', 'dverikondor.ru',
    'dverigranit.ru', 'grant-spb.ru', 'dverimonolit.ru', 'dveri-spb.ru',
    'stroymontazh-spb.ru', 'vindoor.ru', 'yesdoors.ru', 'zavodstalnov.ru',
    'dverisever.ru', 'art-stal.ru', 'imgrand.ru', 'protivopozharnye-spb.ru',
    'adk-dveri.ru', 'stalia.ru', 'zavoddveri.ru', 'svarnik.ru', 'zastava-dveri.ru',
    'pulsardoors.ru', 'dverilava.ru', 'alfatrades.ru', 'galan.ru', 'ksbdoors.ru',
    'dveri-dpm.ru', 'dlgroups.ru', 'garantdveri.spb.ru', 'stopfire.ru',
    'mirkon.ru', 'forssan.ru', 'jupiter-stroy.ru', 'safedoors.ru', 'blt-bereg.ru',
    'engineer.ru', 'steelline-spb.ru', 'fabrika-promet.ru', 'dveri-rosbronya.ru',
    'spb-se-doors.ru', 'dverimetalb.ru', 'optstroi.spb.ru', 'stalnoy-standart.com',
    'dvt.sph.ru', 'bronya-dveri.ru', 'dverjegnit.ru', 'sph.dveri-straj.ru',
    'guardian.ru', 'torex.ru', 'buldoors.ru', 'argushop.ru', 'elbor.ru',
    'sudar-door.com', 'dveri-vdk.ru', 'uraltermo.ru', 'novakey.ru', 'dvekron.ru',
    'dvernoykontinent.ru', 'lvn47.ru', 'guardian.spb.ru', 'vdomdveri.ru',
    'dveriopt24.ru', 'dveri-gpb.ru', 'dveritermo.com', 'kmd-doors.ru',
    'zmdognebor.ru', 'spb.stall-doors.ru', 'proem.spb.ru', 'albatrosdveri.ru',
]

# ---------- Заголовки доменов (узнаваемые бренды; остальные — домен как есть) ----------
TITLES = {
    'fire-prom.ru': 'ФАЙЕРПРОМ — технические и противопожарные двери',
    'guardian.ru': 'Гардиан', 'guardian.spb.ru': 'Гардиан (СПб)',
    'torex.ru': 'Torex', 'kmd-doors.ru': 'КМД Двери', 'zmdognebor.ru': 'Завод Огнебор',
    'elbor.ru': 'Эльбор', 'safedoors.ru': 'Safe Doors', 'spb.stall-doors.ru': 'Сталл-Doors',
    'proem.spb.ru': 'Проём', 'protivopozharnye-spb.ru': 'Противопожарные СПб',
    'dveri-spb.ru': 'Двери СПб', 'zavodstalnov.ru': 'Завод Сталь-Нов', 'stalia.ru': 'Сталия',
    'pulsardoors.ru': 'Pulsar Doors', 'stopfire.ru': 'СтопФайер', 'buldoors.ru': 'Buldoors',
}

# ---------- Сила игроков (оборот/история): лидеры рынка и производители ----------
# домен: (seo_start, seo_end, ppc_affinity)
TIER_TOP = {
    'guardian.ru':   (0.84, 0.84, 0.55),
    'torex.ru':      (0.82, 0.82, 0.50),
    'kmd-doors.ru':  (0.76, 0.79, 0.65),
    'elbor.ru':      (0.74, 0.73, 0.45),
    'zmdognebor.ru': (0.72, 0.75, 0.60),   # завод Огнебор — растёт
    'safedoors.ru':  (0.68, 0.68, 0.70),
    'zavodstalnov.ru': (0.62, 0.62, 0.50),
    'protivopozharnye-spb.ru': (0.59, 0.62, 0.60),
    'stalia.ru':     (0.60, 0.59, 0.40),
    'pulsardoors.ru': (0.56, 0.57, 0.50),
    'dveri-spb.ru':  (0.54, 0.54, 0.55),
    'spb.stall-doors.ru': (0.52, 0.54, 0.45),
}

def domain_params(domain: str):
    """(strength_start, strength_end, ppc_affinity, tiered) — детерминированно для хвоста."""
    if domain == MY_DOMAIN:
        return (0.50, 0.66, 0.55, True)     # клиент: уверенный рост за окно
    if domain in TIER_TOP:
        s0, s1, ppc = TIER_TOP[domain]
        return (s0, s1, ppc, True)
    r = rng_for('tier', domain)
    base = 0.20 + 0.34 * r.random()        # длинный хвост: 0.20..0.54
    drift = (r.random() - 0.5) * 0.06
    ppc = 0.20 + 0.50 * r.random()
    return (base, base + drift, ppc, False)


# ---------- Базовый словарь ниши (технические / противопожарные двери) ----------
BASE_KEYWORDS = [
    # (базовая фраза, популярность 0..1)
    ('технические двери', 0.80),
    ('противопожарные двери', 1.00),
    ('металлические двери', 0.95),
    ('двери для электрощитовой', 0.35),
    ('двери для серверной', 0.30),
    ('люки подвальные', 0.40),
    ('двери для водомерного узла', 0.25),
    ('противопожарные люки', 0.50),
    ('двери ei60', 0.75),
    ('двери ei90', 0.60),
    ('двери ei30', 0.35),
    ('двери ei120', 0.55),
    ('двери для архива', 0.15),
    ('двери для паркинга', 0.30),
]
MODIFIERS = [
    # (суффикс, множитель частотности)
    ('купить спб', 0.60),
    ('цена', 0.35),
    ('от производителя', 0.25),
    ('с установкой', 0.28),
    ('ленинградская область', 0.13),
    ('оптом', 0.18),
    ('для коммерческих объектов', 0.08),
]


def h(s: str) -> str:
    return hashlib.md5(s.encode('utf-8')).hexdigest()


def rng_for(*parts) -> random.Random:
    return random.Random(int(h('|'.join(str(p) for p in parts)), 16))


def ctr_for_position(pos: int) -> float:
    return 0.35 * math.exp(-0.35 * (pos - 1))


def build_phrases():
    """Возвращает список (phrase, wordstat_spb, cpc, competition, intent, base, is_modifier_phrase)."""
    out = {}
    for base, pop in BASE_KEYWORDS:
        # СПб-частотность: 30 .. 1800 показов/мес — B2B-ниша дверей
        ws_base = int(30 * (1800 / 30) ** pop)
        variants = [(base, 1.0)] + [(f'{base} {m}', f) for m, f in MODIFIERS]
        for phrase, factor in variants:
            r = rng_for('ws', phrase)
            ws = max(15, int(ws_base * factor * (0.75 + 0.5 * r.random())))
            cpc = round(10 ** (1.90 + 0.50 * pop + 0.20 * r.random()), 2)   # 80..250 ₽
            competition = round(min(0.97, max(0.45, 0.55 + 0.40 * r.random())), 3)
            out[phrase] = (phrase, ws, cpc, competition, 'buy', base, phrase != base)
    return list(out.values())


def fit_for(domain: str, phrase: str, tiered: bool) -> float:
    """«Профильность» фразы для домена. У лидеров разброс уже и выше."""
    r = rng_for('fit', domain, phrase)
    if tiered:
        fit = 0.95 + (r.random() - 0.5) * 0.50   # 0.70 .. 1.20
    else:
        fit = 0.60 + 0.55 * r.random()           # 0.60 .. 1.15
    if r.random() < 0.15:                        # у 15% фраз — всплеск ×1.35
        fit *= 1.35
    return fit


def main(db_path: str):
    domains = [MY_DOMAIN] + COMPETITORS
    assert len(set(domains)) == len(domains), 'Дубликаты доменов в списке!'
    phrases = build_phrases()
    print(f'Доменов: {len(domains)} (fire-prom.ru + {len(COMPETITORS)} конкурентов)')
    print(f'Фраз: {len(phrases)} (ниша: технические и противопожарные двери)')

    conn = sqlite3.connect(db_path)
    conn.executescript(open('schema.sql', encoding='utf-8').read())
    cur = conn.cursor()
    latest = END_DATE.isoformat()

    cur.executemany(
        'INSERT INTO domains(domain, title, niche, region, seo_strength_start, seo_strength_end, ppc_affinity) '
        'VALUES (?,?,?,?,?,?,?)',
        [(d, TITLES.get(d, d), 'технические и противопожарные двери (B2B)',
          'Санкт-Петербург и Ленобласть', *domain_params(d)[:3]) for d in domains])
    domain_ids = {row[1]: row[0] for row in cur.execute('SELECT id, domain FROM domains')}

    cur.executemany(
        'INSERT INTO keywords(phrase, wordstat_count, cpc, competition, intent) VALUES (?,?,?,?,?)',
        [(p, ws, cpc, comp, intent) for p, ws, cpc, comp, intent, *_ in phrases])
    kw_rows = list(cur.execute('SELECT id, phrase, wordstat_count, cpc, intent FROM keywords'))
    kw_by_phrase = {row[1]: row for row in kw_rows}
    params_by_domain = {d: domain_params(d) for d in domains}

    # ---------- Позиции: регион × двигатель × день × фраза ----------
    stats_rows, rollup = [], {}
    dates = [START_DATE + timedelta(days=i) for i in range(DAYS)]

    for dom in domains:
        did = domain_ids[dom]
        prm = params_by_domain[dom]
        fit_cache = {phrase: fit_for(dom, phrase, prm[3]) for phrase, *_ in phrases}
        for region in REGIONS:
            pres = PRES_REGION[region]
            for di, d in enumerate(dates):
                d_iso = d.isoformat()
                strength = prm[0] + (prm[1] - prm[0]) * (di / (DAYS - 1))
                for phrase, ws, cpc, comp, intent, base, is_mod in phrases:
                    kw_id = kw_by_phrase[phrase][0]
                    eff_base = strength * fit_cache[phrase] * pres
                    for engine in ENGINES:
                        eff = eff_base * (0.85 if engine == 'google' else 1.0)
                        r = rng_for('pos', dom, phrase, engine, region, d_iso)
                        if r.random() >= eff:
                            continue
                        eff_c = max(0.04, min(0.97, eff))
                        mu = 4.45 - 2.75 * eff_c
                        pos = max(1, min(100, int(r.lognormvariate(mu, 1.05))))
                        slug = h(base + phrase)[:10]
                        url = f'https://{dom}/catalog/{slug}/'
                        stats_rows.append((d_iso, did, kw_id, engine, region, pos, url, 'demo-generator'))
                        rr = rollup.setdefault((d_iso, did, engine, region), [0, 0, 0, 0.0, 0.0, 0.0])
                        ws_eff = ws * WS_REGION[region] * (1.0 if engine == 'yandex' else GOOGLE_WEIGHT)
                        ctr = ctr_for_position(pos)
                        rr[0] += pos <= 10
                        rr[1] += pos <= 50
                        rr[2] += pos <= 100
                        rr[3] += ws_eff * ctr
                        rr[4] += ws_eff * 0.35
                        rr[5] += ws_eff / 30 * ctr
    cur.executemany(
        'INSERT INTO domain_keyword_stats(snapshot_date, domain_id, keyword_id, engine, region, position, url, crawl_source) '
        'VALUES (?,?,?,?,?,?,?,?)', stats_rows)
    print(f'Строк позиций: {len(stats_rows)}')

    # ---------- Реклама конкурентов (последний срез) ----------
    AD_CTR = {1: 0.120, 2: 0.070, 3: 0.045, 4: 0.020, 5: 0.015}
    ad_rows = []
    for dom in domains:
        did = domain_ids[dom]
        _, _, ppc = params_by_domain[dom][:3]
        for region in REGIONS:
            for phrase, ws, cpc, comp, intent, base, is_mod in phrases:
                r = rng_for('ad', dom, phrase, region)
                prob = ppc * min(1.0, ws / 500.0) * PPC_REGION[region]
                if r.random() >= prob:
                    continue
                kw_id = kw_by_phrase[phrase][0]
                engine = 'yandex' if r.random() < 0.92 else 'google'
                ad_position = r.choices([1, 2, 3, 4, 5], weights=[30, 28, 20, 12, 10])[0]
                est_cpc = round(cpc * CPC_REGION[region] * (0.85 + 0.35 * r.random()), 2)
                est_clicks = round(ws * WS_REGION[region] / 30 * AD_CTR[ad_position] * (0.7 + 0.6 * r.random()), 2)
                est_budget = round(est_cpc * est_clicks, 2)
                price = int((12 + 90 * r.random())) * 1000
                base_cap = base[0].upper() + base[1:]
                title = r.choice([
                    f'{base_cap} — от производителя от {price:,.0f} ₽'.replace(',', ' '),
                    f'{base_cap} с установкой под ключ для юрлиц',
                    f'{base_cap} EI60/EI90 — сертификат, цена от {price:,.0f} ₽'.replace(',', ' '),
                ])
                text = r.choice([
                    'Производство и монтаж в СПб и ЛО. Сертификаты EI30/60/90. Договор и акт для бухгалтерии, работаем с юрлицами.',
                    'Собственный завод, отгрузка со склада в СПб. Замер и смета за 1 день. Гарантия до 5 лет.',
                    'Поставка и установка под ключ: замер, изготовление, монтаж, акт. Для ТСЖ, девелоперов и производства.',
                ])
                display_url = f'https://{dom}/catalog/' + h(phrase)[:8] + '/'
                ad_rows.append((latest, did, kw_id, engine, region, title, text, display_url,
                                ad_position, est_cpc, est_clicks, est_budget, 'demo-generator'))
    cur.executemany(
        'INSERT INTO ads(snapshot_date, domain_id, keyword_id, engine, region, ad_title, ad_text, display_url, '
        'ad_position, est_cpc, est_clicks_day, est_daily_budget, crawl_source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
        ad_rows)
    print(f'Объявлений (срез {latest}): {len(ad_rows)}')

    # ---------- Роллап ----------
    ad_spend_latest = {}
    for row in ad_rows:
        _, did, _, engine, region = row[0], row[1], row[2], row[3], row[4]
        ad_spend_latest[(did, engine, region)] = ad_spend_latest.get((did, engine, region), 0.0) + row[-2]

    roll_rows = []
    for (d_iso, did, engine, region), (t10, t50, t100, vis_num, vis_den, traffic) in rollup.items():
        visibility = round(vis_num / vis_den * 100, 4) if vis_den else 0.0
        spend = ad_spend_latest.get((did, engine, region), 0.0) if d_iso == latest else 0.0
        roll_rows.append((d_iso, did, engine, region, t10, t50, t100, visibility, round(traffic), round(spend, 2)))
    cur.executemany(
        'INSERT INTO domain_daily(snapshot_date, domain_id, engine, region, keywords_in_top10, keywords_in_top50, '
        'keywords_in_top100, visibility, est_organic_traffic, est_ad_spend) VALUES (?,?,?,?,?,?,?,?,?,?)',
        roll_rows)
    print(f'Строк роллапа: {len(roll_rows)}')

    conn.commit()
    print('\n=== Контроль (СПб, свежий срез): топ-12 по видимости ===')
    for row in conn.execute('''
        SELECT d.domain, ROUND(SUM(dd.visibility),2) AS vis, SUM(dd.est_organic_traffic) AS traffic,
               ROUND(SUM(dd.est_ad_spend),0) AS ad_day
        FROM domain_daily dd JOIN domains d ON d.id = dd.domain_id
        WHERE dd.snapshot_date = ? AND dd.region = 'spb' GROUP BY d.id ORDER BY vis DESC LIMIT 12''', (latest,)):
        mark = ' ★ (клиент)' if row[0] == MY_DOMAIN else ''
        print(f'  {row[0]:22s} видимость {row[1]:6}  трафик~{row[2]}/день  реклама {row[3] * 30:,.0f} ₽/мес{mark}')
    fp = conn.execute('''
        SELECT ROUND(SUM(dd.visibility),2) FROM domain_daily dd JOIN domains d ON d.id = dd.domain_id
        WHERE dd.snapshot_date = ? AND dd.region = 'spb' AND d.domain = ?''', (latest, MY_DOMAIN)).fetchone()[0]
    print(f'\nfire-prom.ru (СПб): видимость {fp}')
    conn.close()
    print('Готово:', db_path)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/spyscope.db')
