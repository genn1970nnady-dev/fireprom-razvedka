import sqlite3
conn = sqlite3.connect('data/seo.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()

# ВАШИ ДОМЕНЫ
MY_DOM = 'fire-prom.ru'
COMP_DOM = 'dns-shop.ru'

print(f"🔍 Анализ упущенной семантики: {COMP_DOM} (конкурент) vs {MY_DOM} (вы)\n")

# Запрос адаптирован под базу SpyScope
sql = """
    SELECT DISTINCT k.phrase as keyword, s2.position as comp_position, k.id as volume
    FROM domain_keyword_stats s2
    JOIN keywords k ON s2.keyword_id = k.id
    JOIN domains d2 ON s2.domain_id = d2.id
    WHERE d2.domain LIKE ? 
    AND NOT EXISTS (
        SELECT 1 FROM domain_keyword_stats s1
        JOIN domains d1 ON s1.domain_id = d1.id
        WHERE s1.keyword_id = s2.keyword_id
        AND d1.domain LIKE ? 
    )
    ORDER BY k.id DESC LIMIT 50
"""

try:
    rows = c.execute(sql, (f'%{COMP_DOM}%', f'%{MY_DOM}%')).fetchall()
    if not rows:
        print("❌ Упущенных фраз не найдено (или этих доменов нет в базе).")
    else:
        print(f"✅ Найдено {len(rows)} упущенных фраз:\n")
        for r in rows:
            print(f"  [{r['vol']:>6}] {r['kw']} (позиция у конкурента: {r['pos']})")
except Exception as e:
    print(f"Ошибка SQL: {e}")

conn.close()
