# -*- coding: utf-8 -*-
"""
SpyScope MVP — API + раздача фронтенда.

Данные: data/spyscope.db (SQLite), наполняется seed.py.
Замена на боевые данные: ETL-задание (DataForSEO/Wordstat) пишет в те же
таблицы — код ниже не меняется.

Запуск:  python3 app.py   →  http://0.0.0.0:8000
"""
import csv
import io
import sqlite3
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

BASE = Path(__file__).parent
DB_PATH = BASE / 'data' / 'spyscope.db'

app = Flask(__name__, static_folder=str(BASE / 'static'), static_url_path='')


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def latest_date(conn):
    return conn.execute('SELECT MAX(snapshot_date) AS d FROM domain_daily').fetchone()['d']


def domain_or_404(conn, name):
    row = conn.execute('SELECT * FROM domains WHERE domain = ?', (name,)).fetchone()
    return row


CTR_SQL = '0.35 * exp(-0.35 * (s.position - 1))'  # та же кривая, что в seed.py


# ---------- Фронтенд ----------
@app.get('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


# ---------- Справочники / мета ----------
@app.get('/api/meta')
def meta():
    conn = db()
    latest = latest_date(conn)
    first = conn.execute('SELECT MIN(snapshot_date) AS d FROM domain_daily').fetchone()['d']
    kw = conn.execute('SELECT COUNT(*) AS n, SUM(wordstat_count) AS ws FROM keywords').fetchone()
    dks = conn.execute('SELECT COUNT(*) AS n FROM domain_keyword_stats').fetchone()
    engines = conn.execute('SELECT DISTINCT engine FROM domain_keyword_stats').fetchall()
    conn.close()
    return jsonify({
        'product': 'SpyScope', 'tagline': 'Конкурентная разведка в поисковом маркетинге',
        'latest_snapshot': latest, 'window_start': first,
        'keywords_in_base': kw['n'], 'keywords_wordstat_sum': kw['ws'],
        'position_rows': dks['n'], 'engines': [e['engine'] for e in engines],
        'data_source': 'demo-generator (детерминированный синтетический корпус)',
        'region': 'Россия (Москва)',
    })


@app.get('/api/domains')
def domains():
    conn = db()
    latest = latest_date(conn)
    rows = conn.execute('''
        SELECT d.domain, d.title,
               COALESCE(SUM(dd.keywords_in_top10), 0)  AS top10,
               COALESCE(SUM(dd.keywords_in_top50), 0)  AS top50,
               COALESCE(SUM(dd.keywords_in_top100), 0) AS top100,
               ROUND(COALESCE(SUM(dd.visibility), 0), 2)        AS visibility,
               COALESCE(SUM(dd.est_organic_traffic), 0)        AS est_traffic,
               ROUND(COALESCE(SUM(dd.est_ad_spend), 0), 0)     AS est_ad_spend_day
        FROM domains d
        LEFT JOIN domain_daily dd ON dd.domain_id = d.id AND dd.snapshot_date = ?
        GROUP BY d.id
        ORDER BY visibility DESC
    ''', (latest,)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ---------- «Взлёт» домена: первая половина окна vs вторая ----------
@app.get('/api/movers')
def movers():
    conn = db()
    latest = latest_date(conn)
    rows = conn.execute('''
        WITH dates AS (SELECT DISTINCT snapshot_date FROM domain_daily),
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
        JOIN domain_daily dd ON dd.domain_id = d.id
        JOIN win w ON w.snapshot_date = dd.snapshot_date
        GROUP BY d.id
    ''', (latest, latest)).fetchall()
    conn.close()
    out = []
    for r in rows:
        delta = (r['vis_last'] - r['vis_first'])
        delta_pct = (delta / r['vis_first'] * 100) if r['vis_first'] else 0.0
        out.append({**dict(r), 'vis_delta': round(delta, 2), 'vis_delta_pct': round(delta_pct, 1)})
    out.sort(key=lambda r: r['vis_delta'], reverse=True)
    return jsonify(out)


# ---------- Ряд видимости (для линейного графика) ----------
@app.get('/api/visibility-series')
def visibility_series():
    names = [x for x in (request.args.get('domains') or '').split(',') if x][:6]
    engine = request.args.get('engine', 'all')
    conn = db()
    q = '''
        SELECT dd.snapshot_date AS d, d.domain, SUM(dd.visibility) AS visibility
        FROM domain_daily dd JOIN domains d ON d.id = dd.domain_id
        WHERE d.domain IN (%s)
    ''' % ','.join('?' * len(names))
    args = list(names)
    if engine in ('yandex', 'google'):
        q += ' AND dd.engine = ?'
        args.append(engine)
    q += ' GROUP BY dd.snapshot_date, d.id ORDER BY dd.snapshot_date'
    rows = conn.execute(q, args).fetchall()
    conn.close()
    series = {n: [] for n in names}
    for r in rows:
        series[r['domain']].append({'d': r['d'], 'v': round(r['visibility'], 2)})
    return jsonify({'series': series})


# ---------- Битва доменов ----------
@app.get('/api/battle')
def battle():
    a = request.args.get('a', 'dns-shop.ru')
    b = request.args.get('b', 'mvideo.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest = latest_date(conn)
    da, db_ = domain_or_404(conn, a), domain_or_404(conn, b)
    if not da or not db_:
        conn.close()
        return jsonify({'error': 'Домен не найден'}), 404

    eng_filter, eng_args = '', []
    if engine in ('yandex', 'google'):
        eng_filter, eng_args = ' AND engine = ?', [engine]

    def in_top100(did):
        return conn.execute(
            f'SELECT keyword_id, MIN(position) AS pos FROM domain_keyword_stats '
            f'WHERE snapshot_date = ? AND domain_id = ? AND position IS NOT NULL{eng_filter} '
            f'GROUP BY keyword_id', (latest, did, *eng_args)).fetchall()

    pa, pb = in_top100(da['id']), in_top100(db_['id'])
    sa = {r['keyword_id']: r['pos'] for r in pa}
    sb = {r['keyword_id']: r['pos'] for r in pb}
    shared_ids = set(sa) & set(sb)
    only_a, only_b = len(sa) - len(shared_ids), len(sb) - len(shared_ids)
    better_a = sum(1 for k in shared_ids if sa[k] < sb[k])
    better_b = len(shared_ids) - better_a

    # Топ общих фраз по частотности
    shared_top = []
    if shared_ids:
        q = f'''SELECT k.id, k.phrase, k.wordstat_count, k.cpc, k.intent
                FROM keywords k WHERE k.id IN ({','.join(str(int(i)) for i in shared_ids)})
                ORDER BY k.wordstat_count DESC LIMIT 12'''
        for k in conn.execute(q):
            shared_top.append({'phrase': k['phrase'], 'wordstat': k['wordstat_count'],
                               'cpc': k['cpc'], 'intent': k['intent'],
                               'pos_a': sa[k['id']], 'pos_b': sb[k['id']]})
    only_a_top = conn.execute(f'''
        SELECT k.phrase, k.wordstat_count, MIN(s.position) AS position FROM domain_keyword_stats s
        JOIN keywords k ON k.id = s.keyword_id
        WHERE s.snapshot_date = ? AND s.domain_id = ?{eng_filter.replace('engine', 's.engine')}
          AND NOT EXISTS (
              SELECT 1 FROM domain_keyword_stats o
              WHERE o.snapshot_date = ? AND o.domain_id = ?
                    AND o.keyword_id = s.keyword_id AND o.position IS NOT NULL
                    {eng_filter.replace('engine', 'o.engine')})
        GROUP BY k.id ORDER BY k.wordstat_count DESC LIMIT 8''',
        (latest, da['id'], *eng_args, latest, db_['id'], *eng_args)).fetchall()
    only_b_top = conn.execute(f'''
        SELECT k.phrase, k.wordstat_count, MIN(s.position) AS position FROM domain_keyword_stats s
        JOIN keywords k ON k.id = s.keyword_id
        WHERE s.snapshot_date = ? AND s.domain_id = ?{eng_filter.replace('engine', 's.engine')}
          AND NOT EXISTS (
              SELECT 1 FROM domain_keyword_stats o
              WHERE o.snapshot_date = ? AND o.domain_id = ?
                    AND o.keyword_id = s.keyword_id AND o.position IS NOT NULL
                    {eng_filter.replace('engine', 'o.engine')})
        GROUP BY k.id ORDER BY k.wordstat_count DESC LIMIT 8''',
        (latest, db_['id'], *eng_args, latest, da['id'], *eng_args)).fetchall()

    roll = conn.execute('''
        SELECT d.domain, d.title, SUM(dd.keywords_in_top10) top10, SUM(dd.keywords_in_top50) top50,
               SUM(dd.keywords_in_top100) top100, ROUND(SUM(dd.visibility),2) visibility,
               SUM(dd.est_organic_traffic) traffic
        FROM domain_daily dd JOIN domains d ON d.id = dd.domain_id
        WHERE dd.snapshot_date = ? AND d.domain IN (?,?)
        GROUP BY d.id''', (latest, a, b)).fetchall()
    roll_map = {r['domain']: dict(r) for r in roll}
    conn.close()
    return jsonify({
        'a': da['domain'], 'b': db_['domain'], 'engine': engine, 'latest': latest,
        'keywords': {'a_total': len(sa), 'b_total': len(sb), 'shared': len(shared_ids),
                     'only_a': only_a, 'only_b': only_b},
        'better': {'a': better_a, 'b': better_b},
        'roll': roll_map,
        'shared_top': shared_top,
        'only_a_top': [dict(r) for r in only_a_top],
        'only_b_top': [dict(r) for r in only_b_top],
    })


# ---------- Gap-анализ: чего нет у меня, но есть у конкурента ----------
def gap_rows(conn, my_domain, comp_domain, limit=None, engine='all'):
    latest = latest_date(conn)
    eng_filter, eng_args = '', []
    if engine in ('yandex', 'google'):
        eng_filter, eng_args = ' AND engine = ?', [engine]
    sql = f'''
        SELECT k.phrase, k.wordstat_count, k.cpc, k.intent,
               cs.best_pos  AS competitor_pos,
               ROUND(k.wordstat_count * exp(-0.35 * (cs.best_pos - 1)) / 30.0 * 0.35, 1) AS est_clicks_day
        FROM keywords k
        JOIN (
            SELECT keyword_id, MIN(position) AS best_pos
            FROM domain_keyword_stats
            WHERE snapshot_date = ? AND domain_id = (SELECT id FROM domains WHERE domain = ?)
                  AND position IS NOT NULL{eng_filter}
            GROUP BY keyword_id
        ) cs ON cs.keyword_id = k.id AND cs.best_pos <= 50
        WHERE k.intent != 'nav'
          AND NOT EXISTS (
            SELECT 1 FROM domain_keyword_stats s
            WHERE s.snapshot_date = ? AND s.keyword_id = k.id
                  AND s.domain_id = (SELECT id FROM domains WHERE domain = ?)
                  AND s.position IS NOT NULL{eng_filter}
        )
        ORDER BY k.wordstat_count DESC
    '''
    if limit:
        sql += f' LIMIT {int(limit)}'
    args = [latest, comp_domain, *eng_args, latest, my_domain, *eng_args]
    return latest, conn.execute(sql, args).fetchall()


@app.get('/api/gap')
def gap():
    my = request.args.get('my', 'dns-shop.ru')
    comp = request.args.get('competitor', 'mvideo.ru')
    engine = request.args.get('engine', 'all')
    if my == comp:
        return jsonify({'error': 'Выберите два разных домена'}), 400
    conn = db()
    if not domain_or_404(conn, my) or not domain_or_404(conn, comp):
        conn.close()
        return jsonify({'error': 'Домен не найден'}), 404
    latest, rows = gap_rows(conn, my, comp, limit=100, engine=engine)
    eng_filter_t, eng_args_t = '', []
    if engine in ('yandex', 'google'):
        eng_filter_t, eng_args_t = ' AND engine = ?', [engine]
    totals = conn.execute(f'''
        SELECT COUNT(*) AS phrases, COALESCE(SUM(wordstat_count), 0) AS ws_sum
        FROM (
            SELECT k.wordstat_count FROM keywords k
            JOIN (SELECT keyword_id, MIN(position) best_pos FROM domain_keyword_stats
                  WHERE snapshot_date = ? AND domain_id = (SELECT id FROM domains WHERE domain = ?)
                        AND position IS NOT NULL{eng_filter_t} GROUP BY keyword_id) cs
              ON cs.keyword_id = k.id AND cs.best_pos <= 50
            WHERE k.intent != 'nav'
              AND NOT EXISTS (SELECT 1 FROM domain_keyword_stats s
                              WHERE s.snapshot_date = ? AND s.keyword_id = k.id
                                    AND s.domain_id = (SELECT id FROM domains WHERE domain = ?)
                                    AND s.position IS NOT NULL{eng_filter_t})
        )''', (latest, comp, *eng_args_t, latest, my, *eng_args_t)).fetchone()
    conn.close()
    return jsonify({'my': my, 'competitor': comp, 'engine': engine, 'latest': latest,
                    'missing_phrases': totals['phrases'], 'missing_wordstat': totals['ws_sum'],
                    'rows': [dict(r) for r in rows]})


@app.get('/api/gap.csv')
def gap_csv():
    my = request.args.get('my', 'dns-shop.ru')
    comp = request.args.get('competitor', 'mvideo.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest, rows = gap_rows(conn, my, comp, limit=None, engine=engine)
    conn.close()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(['Фраза', 'Wordstat (показов/мес)', 'CPC, ₽', 'Интент',
                f'Позиция конкурента {comp}', 'Оценка кликов/день'])
    for r in rows:
        w.writerow([r['phrase'], r['wordstat_count'], r['cpc'], r['intent'],
                    r['competitor_pos'], r['est_clicks_day']])
    return Response('﻿' + buf.getvalue(),
                    mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename=gap_{my}_vs_{comp}.csv'})


# ---------- Рекламная разведка ----------
@app.get('/api/ads')
def ads():
    domain = request.args.get('domain', 'dns-shop.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest = latest_date(conn)
    d = domain_or_404(conn, domain)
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
               ROUND(SUM(a.est_clicks_day), 0) AS clicks_day
        FROM ads a WHERE a.snapshot_date = ? AND a.domain_id = ?{eng_filter}''',
        (latest, d['id'], *eng_args)).fetchone()
    rows = conn.execute(f'''
        SELECT k.phrase, k.wordstat_count, k.intent, a.engine, a.ad_title, a.ad_text,
               a.display_url, a.ad_position, a.est_cpc, a.est_clicks_day, a.est_daily_budget
        FROM ads a JOIN keywords k ON k.id = a.keyword_id
        WHERE a.snapshot_date = ? AND a.domain_id = ?{eng_filter}
        ORDER BY a.est_daily_budget DESC LIMIT 50''', (latest, d['id'], *eng_args)).fetchall()
    by_engine = {r['engine']: r['n'] for r in conn.execute(f'''
        SELECT a.engine, COUNT(*) AS n FROM ads a
        WHERE a.snapshot_date = ? AND a.domain_id = ?{eng_filter} GROUP BY a.engine''',
        (latest, d['id'], *eng_args))}
    conn.close()
    return jsonify({'domain': domain, 'latest': latest, 'engine': engine,
                    'summary': dict(summary), 'by_engine': by_engine,
                    'rows': [dict(r) for r in rows]})


@app.get('/api/ads.csv')
def ads_csv():
    domain = request.args.get('domain', 'dns-shop.ru')
    engine = request.args.get('engine', 'all')
    conn = db()
    latest = latest_date(conn)
    d = domain_or_404(conn, domain)
    eng_filter, eng_args = '', []
    if engine in ('yandex', 'google'):
        eng_filter, eng_args = ' AND a.engine = ?', [engine]
    rows = conn.execute(f'''
        SELECT k.phrase, k.wordstat_count, a.engine, a.ad_title, a.ad_text, a.ad_position,
               a.est_cpc, a.est_clicks_day, a.est_daily_budget
        FROM ads a JOIN keywords k ON k.id = a.keyword_id
        WHERE a.snapshot_date = ? AND a.domain_id = ?{eng_filter}
        ORDER BY a.est_daily_budget DESC''', (latest, d['id'], *eng_args)).fetchall()
    conn.close()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(['Ключ', 'Wordstat', 'Движок', 'Заголовок объявления', 'Текст',
                'Позиция', 'CPC, ₽', 'Кликов/день', 'Бюджет/день, ₽'])
    for r in rows:
        w.writerow(list(dict(r).values()))
    return Response('﻿' + buf.getvalue(),
                    mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename=ads_{domain}.csv'})


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000, debug=False)
