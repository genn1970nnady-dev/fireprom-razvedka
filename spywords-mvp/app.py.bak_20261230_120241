# -*- coding: utf-8 -*-
"""
SpyScope MVP (fire-prom.ru) — API + раздача фронтенда.

Данные: data/spyscope.db (SQLite), наполняется seed.py.
Региональный срез: ?region=spb|lo|szfo (по умолчанию spb).
Замена на боевые данные: ETL пишет в те же таблицы — код ниже не меняется.

Запуск:  python3 app.py   →  http://0.0.0.0:8000
"""
import csv
import io
import sqlite3
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

BASE = Path(__file__).parent
DB_PATH = BASE / 'data' / 'spyscope.db'

REGIONS = {'spb': 'Санкт-Петербург', 'lo': 'Ленинградская область', 'szfo': 'СЗФО'}
REGION_WS_HINT = {'spb': 1.0, 'lo': 0.32, 'szfo': 1.5}

app = Flask(__name__, static_folder=str(BASE / 'static'), static_url_path='')


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def latest_date(conn):
    return conn.execute('SELECT MAX(snapshot_date) AS d FROM domain_daily').fetchone()['d']


def region_param():
    r = request.args.get('region', 'spb')
    return r if r in REGIONS else 'spb'


def domain_or_none(conn, name):
    return conn.execute('SELECT * FROM domains WHERE domain = ?', (name,)).fetchone()


# ---------- Фронтенд ----------
@app.get('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


# ---------- Мета / справочники ----------
@app.get('/api/meta')
def meta():
    region = region_param()
    conn = db()
    latest = latest_date(conn)
    first = conn.execute('SELECT MIN(snapshot_date) AS d FROM domain_daily').fetchone()['d']
    kw = conn.execute('SELECT COUNT(*) AS n, SUM(wordstat_count) AS ws FROM keywords').fetchone()
    dks = conn.execute('SELECT COUNT(*) AS n FROM domain_keyword_stats WHERE region = ?', (region,)).fetchone()
    ads = conn.execute('SELECT COUNT(*) AS n FROM ads WHERE region = ?', (region,)).fetchone()
    monthly = conn.execute('''
        SELECT ROUND(SUM(est_daily_budget) * 30, 0) AS m FROM ads
        WHERE region = ? AND engine = 'yandex' AND snapshot_date = ?''', (region, latest)).fetchone()
    conn.close()
    return jsonify({
        'product': 'SpyScope',
        'tagline': 'Конкурентная разведка в поисковом маркетинге — технические и противопожарные двери (B2B)',
        'client': 'fire-prom.ru',
        'latest_snapshot': latest, 'window_start': first,
        'keywords_in_base': kw['n'], 'keywords_wordstat_sum': kw['ws'],
        'position_rows': dks['n'], 'ads_rows': ads['n'],
        'engines': ['yandex', 'google'],
        'regions': [{'id': k, 'label': v} for k, v in REGIONS.items()],
        'region': region,
        'data_source': 'demo-generator (детерминированный синтетический корпус)',
        'niche': 'технические и противопожарные двери, B2B',
        'market': 'СПб и Ленобласть',
    })


@app.get('/api/domains')
def domains():
    region = region_param()
    conn = db()
    latest = latest_date(conn)
    rows = conn.execute('''
        SELECT d.domain, d.title,
               COALESCE(SUM(dd.keywords_in_top10), 0)  AS top10,
               COALESCE(SUM(dd.keywords_in_top50), 0)  AS top50,
               COALESCE(SUM(dd.keywords_in_top100), 0) AS top100,
               ROUND(COALESCE(SUM(dd.visibility), 0), 2)    AS visibility,
               COALESCE(SUM(dd.est_organic_traffic), 0)    AS est_traffic,
               ROUND(COALESCE(SUM(dd.est_ad_spend), 0), 0) AS est_ad_spend_day
        FROM domains d
        LEFT JOIN domain_daily dd ON dd.domain_id = d.id AND dd.snapshot_date = ? AND dd.region = ?
        GROUP BY d.id
        ORDER BY visibility DESC
    ''', (latest, region)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ---------- «Взлёт» домена: среднее первых/последних 5 дней окна ----------
@app.get('/api/movers')
def movers():
    region = region_param()
    conn = db()
    latest = latest_date(conn)
    rows = conn.execute('''
        WITH dates AS (SELECT DISTINCT snapshot_date FROM domain_daily WHERE region = ?),
        num AS (SELECT COUNT(*) AS n FROM dates),
        ranked AS (SELECT snapshot_date, ROW_NUMBER() OVER (ORDER BY snapshot_date) AS rn FROM dates),
        win AS (
            SELECT CASE WHEN rn <= 5 THEN 'first' ELSE 'last' END AS bucket, snapshot_date
            FROM ranked, num WHERE rn <= 5 OR rn > num.n - 5
        )
        SELECT d.domain, d.title,
               ROUND(COALESCE(SUM(CASE WHEN w.bucket = 'last'  THEN dd.visibility END) / 5.0, 0), 2) AS vis_last,
               ROUND(COALESCE(SUM(CASE WHEN w.bucket = 'first' THEN dd.visibility END) / 5.0, 0), 2) AS vis_first,
               COALESCE(SUM(CASE WHEN dd.snapshot_date = ? THEN dd.est_organic_traffic END), 0)  AS traffic_last,
               ROUND(COALESCE(SUM(CASE WHEN dd.snapshot_date = ? THEN dd.est_ad_spend END), 0), 0) AS ad_spend_last
        FROM domains d
        JOIN domain_daily dd ON dd.domain_id = d.id AND dd.region = ?
        JOIN win w ON w.snapshot_date = dd.snapshot_date
        GROUP BY d.id
    ''', (region, latest, latest, region)).fetchall()
    conn.close()
    out = []
    for r in rows:
        delta = r['vis_last'] - r['vis_first']
        delta_pct = (delta / r['vis_first'] * 100) if r['vis_first'] else 0.0
        out.append({**dict(r), 'vis_delta': round(delta, 2), 'vis_delta_pct': round(delta_pct, 1)})
    # Сортировка по АБСОЛЮТНОМУ приросту доли видимости: на малой базе хвоста
    # «+160%» — шум (+2.7 пункта), тогда как +10 пунктов — реальная экспансия.
    out.sort(key=lambda r: r['vis_delta'], reverse=True)
    return jsonify(out)


# ---------- Ряд видимости (линейный график) ----------
@app.get('/api/visibility-series')
def visibility_series():
    region = region_param()
    names = [x for x in (request.args.get('domains') or '').split(',') if x][:6]
    engine = request.args.get('engine', 'all')
    if not names:
        return jsonify({'series': {}})
    conn = db()
    q = '''
        SELECT dd.snapshot_date AS d, d.domain, SUM(dd.visibility) AS visibility
        FROM domain_daily dd JOIN domains d ON d.id = dd.domain_id
        WHERE d.domain IN (%s) AND dd.region = ?
    ''' % ','.join('?' * len(names))
    args = [*names, region]
    if engine in ('yandex', 'google'):
        q += ' AND dd.engine = ?'
        args.append(engine)
    q += ' GROUP BY dd.snapshot_date, d.id ORDER BY dd.snapshot_date'
    rows = conn.execute(q, args).fetchall()
    conn.close()
    series = {n: [] for n in names}
    for r in rows:
        series[r['domain']].append({'d': r['d'], 'v': round(r['visibility'], 2)})
    return jsonify({'series': series, 'region': region})


# ---------- Битва доменов ----------
@app.get('/api/battle')
def battle():
    region = region_param()
    a = request.args.get('a', 'fire-prom.ru')
    b = request.args.get('b', 'zmdognebor.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest = latest_date(conn)
    da, db_ = domain_or_none(conn, a), domain_or_none(conn, b)
    if not da or not db_:
        conn.close()
        return jsonify({'error': 'Домен не найден'}), 404

    eng_filter, eng_args = '', []
    if engine in ('yandex', 'google'):
        eng_filter, eng_args = ' AND engine = ?', [engine]

    def kw_map(did):
        rows = conn.execute(
            f'SELECT s.keyword_id, MIN(s.position) AS pos FROM domain_keyword_stats s '
            f'JOIN keywords k ON k.id = s.keyword_id '
            f'WHERE s.snapshot_date = ? AND s.domain_id = ? AND s.region = ? AND s.position IS NOT NULL '
            f'      AND k.intent != \'nav\'{eng_filter.replace("engine", "s.engine")} '
            f'GROUP BY s.keyword_id', (latest, did, region, *eng_args)).fetchall()
        return {r['keyword_id']: r['pos'] for r in rows}

    sa, sb = kw_map(da['id']), kw_map(db_['id'])
    shared_ids = set(sa) & set(sb)
    only_a, only_b = len(sa) - len(shared_ids), len(sb) - len(shared_ids)
    better_a = sum(1 for k in shared_ids if sa[k] < sb[k])
    better_b = len(shared_ids) - better_a

    shared_top = []
    if shared_ids:
        q = f'''SELECT k.id, k.phrase, k.wordstat_count, k.cpc, k.intent
                FROM keywords k WHERE k.id IN ({','.join(str(int(i)) for i in shared_ids)})
                ORDER BY k.wordstat_count DESC LIMIT 12'''
        for k in conn.execute(q):
            shared_top.append({'phrase': k['phrase'], 'wordstat': k['wordstat_count'],
                               'cpc': k['cpc'], 'intent': k['intent'],
                               'pos_a': sa[k['id']], 'pos_b': sb[k['id']]})

    def exclusive_top(did, other_did):
        f2 = eng_filter.replace('engine', 's.engine')
        return conn.execute(f'''
            SELECT k.phrase, k.wordstat_count, MIN(s.position) AS position
            FROM domain_keyword_stats s JOIN keywords k ON k.id = s.keyword_id
            WHERE s.snapshot_date = ? AND s.domain_id = ? AND s.region = ? AND k.intent != 'nav'{f2}
              AND NOT EXISTS (SELECT 1 FROM domain_keyword_stats o
                              WHERE o.snapshot_date = ? AND o.domain_id = ? AND o.region = ?
                                    AND o.keyword_id = s.keyword_id AND o.position IS NOT NULL
                                    {eng_filter.replace('engine', 'o.engine')})
            GROUP BY k.id ORDER BY k.wordstat_count DESC LIMIT 8''',
            (latest, did, region, *eng_args, latest, other_did, region, *eng_args)).fetchall()

    only_a_top = exclusive_top(da['id'], db_['id'])
    only_b_top = exclusive_top(db_['id'], da['id'])

    roll = conn.execute('''
        SELECT d.domain, d.title,
               SUM(dd.keywords_in_top10) AS top10, SUM(dd.keywords_in_top50) AS top50,
               SUM(dd.keywords_in_top100) AS top100, ROUND(SUM(dd.visibility),2) AS visibility,
               SUM(dd.est_organic_traffic) AS traffic
        FROM domain_daily dd JOIN domains d ON d.id = dd.domain_id
        WHERE dd.snapshot_date = ? AND dd.region = ? AND d.domain IN (?,?)
        GROUP BY d.id''', (latest, region, a, b)).fetchall()
    roll_map = {r['domain']: dict(r) for r in roll}
    conn.close()
    return jsonify({
        'a': da['domain'], 'b': db_['domain'], 'engine': engine, 'latest': latest, 'region': region,
        'keywords': {'a_total': len(sa), 'b_total': len(sb), 'shared': len(shared_ids),
                     'only_a': only_a, 'only_b': only_b},
        'better': {'a': better_a, 'b': better_b},
        'roll': roll_map,
        'shared_top': shared_top,
        'only_a_top': [dict(r) for r in only_a_top],
        'only_b_top': [dict(r) for r in only_b_top],
    })


# ---------- Gap-анализ (упущенные услуги/товары конкурента) ----------
def gap_rows(conn, my_domain, comp_domain, limit=None, engine='all', region='spb'):
    latest = latest_date(conn)
    eng_filter, eng_args = '', []
    if engine in ('yandex', 'google'):
        eng_filter, eng_args = ' AND engine = ?', [engine]
    sql = f'''
        SELECT k.phrase, k.wordstat_count, k.cpc, k.intent,
               cs.best_pos  AS competitor_pos,
               ROUND(k.wordstat_count * exp(-0.35 * (cs.best_pos - 1)) / 30.0 * 0.35, 2) AS est_clicks_day
        FROM keywords k
        JOIN (
            SELECT keyword_id, MIN(position) AS best_pos
            FROM domain_keyword_stats
            WHERE snapshot_date = ? AND domain_id = (SELECT id FROM domains WHERE domain = ?)
                  AND region = ? AND position IS NOT NULL{eng_filter}
            GROUP BY keyword_id
        ) cs ON cs.keyword_id = k.id AND cs.best_pos <= 50
        WHERE k.intent != 'nav'
          AND NOT EXISTS (
            SELECT 1 FROM domain_keyword_stats s
            WHERE s.snapshot_date = ? AND s.keyword_id = k.id AND s.region = ?
                  AND s.domain_id = (SELECT id FROM domains WHERE domain = ?)
                  AND s.position IS NOT NULL{eng_filter}
        )
        ORDER BY k.wordstat_count DESC
    '''
    if limit:
        sql += f' LIMIT {int(limit)}'
    args = [latest, comp_domain, region, *eng_args, latest, region, my_domain, *eng_args]
    return latest, conn.execute(sql, args).fetchall()


@app.get('/api/gap')
def gap():
    region = region_param()
    my = request.args.get('my', 'fire-prom.ru')
    comp = request.args.get('competitor', 'kmd-doors.ru')
    engine = request.args.get('engine', 'all')
    if my == comp:
        return jsonify({'error': 'Выберите два разных домена'}), 400
    conn = db()
    if not domain_or_none(conn, my) or not domain_or_none(conn, comp):
        conn.close()
        return jsonify({'error': 'Домен не найден'}), 404
    latest, rows = gap_rows(conn, my, comp, limit=100, engine=engine, region=region)
    eng_filter_t, eng_args_t = '', []
    if engine in ('yandex', 'google'):
        eng_filter_t, eng_args_t = ' AND engine = ?', [engine]
    totals = conn.execute(f'''
        SELECT COUNT(*) AS phrases, COALESCE(SUM(wordstat_count), 0) AS ws_sum
        FROM (
            SELECT k.wordstat_count FROM keywords k
            JOIN (SELECT keyword_id, MIN(position) best_pos FROM domain_keyword_stats
                  WHERE snapshot_date = ? AND domain_id = (SELECT id FROM domains WHERE domain = ?)
                        AND region = ? AND position IS NOT NULL{eng_filter_t} GROUP BY keyword_id) cs
              ON cs.keyword_id = k.id AND cs.best_pos <= 50
            WHERE k.intent != 'nav'
              AND NOT EXISTS (SELECT 1 FROM domain_keyword_stats s
                              WHERE s.snapshot_date = ? AND s.keyword_id = k.id AND s.region = ?
                                    AND s.domain_id = (SELECT id FROM domains WHERE domain = ?)
                                    AND s.position IS NOT NULL{eng_filter_t})
        )''', (latest, comp, region, *eng_args_t, latest, region, my, *eng_args_t)).fetchone()
    conn.close()
    return jsonify({'my': my, 'competitor': comp, 'engine': engine, 'latest': latest, 'region': region,
                    'missing_phrases': totals['phrases'], 'missing_wordstat': totals['ws_sum'],
                    'rows': [dict(r) for r in rows]})


@app.get('/api/gap.csv')
def gap_csv():
    region = region_param()
    my = request.args.get('my', 'fire-prom.ru')
    comp = request.args.get('competitor', 'kmd-doors.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest, rows = gap_rows(conn, my, comp, limit=None, engine=engine, region=region)
    conn.close()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(['Фраза', 'Wordstat СПб (показов/мес)', 'CPC, ₽', 'Интент',
                f'Позиция конкурента {comp}', 'Оценка кликов/день'])
    for r in rows:
        w.writerow([r['phrase'], r['wordstat_count'], r['cpc'], r['intent'],
                    r['competitor_pos'], r['est_clicks_day']])
    return Response('﻿' + buf.getvalue(),
                    mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename=gap_{my}_vs_{comp}_{region}.csv'})


# ---------- Рекламная разведка ----------
@app.get('/api/ads')
def ads():
    region = region_param()
    domain = request.args.get('domain', 'kmd-doors.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest = latest_date(conn)
    d = domain_or_none(conn, domain)
    if not d:
        conn.close()
        return jsonify({'error': 'Домен не найден'}), 404
    eng_filter, eng_args = '', []
    if engine in ('yandex', 'google'):
        eng_filter, eng_args = ' AND a.engine = ?', [engine]
    summary = conn.execute(f'''
        SELECT COUNT(*) AS keywords_bought,
               ROUND(SUM(a.est_daily_budget), 0) AS daily_budget,
               ROUND(SUM(a.est_daily_budget) * 30, 0) AS monthly_budget,
               ROUND(AVG(a.est_cpc), 2) AS avg_cpc,
               ROUND(SUM(a.est_clicks_day), 1) AS clicks_day
        FROM ads a WHERE a.snapshot_date = ? AND a.domain_id = ? AND a.region = ?{eng_filter}''',
        (latest, d['id'], region, *eng_args)).fetchone()
    rows = conn.execute(f'''
        SELECT k.phrase, k.wordstat_count, k.intent, a.engine, a.ad_title, a.ad_text,
               a.display_url, a.ad_position, a.est_cpc, a.est_clicks_day, a.est_daily_budget
        FROM ads a JOIN keywords k ON k.id = a.keyword_id
        WHERE a.snapshot_date = ? AND a.domain_id = ? AND a.region = ?{eng_filter}
        ORDER BY a.est_daily_budget DESC LIMIT 50''', (latest, d['id'], region, *eng_args)).fetchall()
    by_engine = {r['engine']: r['n'] for r in conn.execute(f'''
        SELECT a.engine, COUNT(*) AS n FROM ads a
        WHERE a.snapshot_date = ? AND a.domain_id = ? AND a.region = ?{eng_filter} GROUP BY a.engine''',
        (latest, d['id'], region, *eng_args))}
    conn.close()
    return jsonify({'domain': domain, 'latest': latest, 'engine': engine, 'region': region,
                    'summary': dict(summary), 'by_engine': by_engine,
                    'rows': [dict(r) for r in rows]})


@app.get('/api/ads.csv')
def ads_csv():
    region = region_param()
    domain = request.args.get('domain', 'kmd-doors.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest = latest_date(conn)
    d = domain_or_none(conn, domain)
    eng_filter, eng_args = '', []
    if engine in ('yandex', 'google'):
        eng_filter, eng_args = ' AND a.engine = ?', [engine]
    rows = conn.execute(f'''
        SELECT k.phrase, k.wordstat_count, a.engine, a.display_url, a.ad_title, a.ad_text, a.ad_position,
               a.est_cpc, a.est_clicks_day, a.est_daily_budget
        FROM ads a JOIN keywords k ON k.id = a.keyword_id
        WHERE a.snapshot_date = ? AND a.domain_id = ? AND a.region = ?{eng_filter}
        ORDER BY a.est_daily_budget DESC''', (latest, d['id'], region, *eng_args)).fetchall()
    conn.close()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(['Ключ', 'Wordstat СПб', 'Площадка', 'Посадочная страница', 'Заголовок объявления', 'Текст',
                'Позиция', 'CPC, ₽', 'Кликов/день', 'Бюджет/день, ₽'])
    for r in rows:
        w.writerow(list(dict(r).values()))
    return Response('﻿' + buf.getvalue(),
                    mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename=ads_{domain}_{region}.csv'})


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8001, debug=False)
