import sqlite3

conn = sqlite3.connect('data/seo.db')
c = conn.cursor()

my_dom = 'fire-prom.ru'
comp_dom = 'pojkom.spb.ru'

print(f"Анализ: {comp_dom} (ТОП-50) vs {my_dom} (вне ТОП-100)\n")

# 1. Сколько фраз у конкурента в ТОП-50?
q1 = """
    SELECT COUNT(DISTINCT keyword_id) 
    FROM domain_keyword_stats s
    JOIN domains d ON s.domain_id = d.id
    WHERE d.domain = ? AND s.position <= 50
"""
c.execute(q1, (comp_dom,))
print(f"Фраз конкурента в ТОП-50: {c.fetchone()[0]}")

# 2. Сколько из них мы упускаем?
q2 = """
    SELECT COUNT(DISTINCT s2.keyword_id)
    FROM domain_keyword_stats s2
    JOIN domains d2 ON s2.domain_id = d2.id
    WHERE d2.domain = ? AND s2.position <= 50
    AND NOT EXISTS (
        SELECT 1 FROM domain_keyword_stats s1
        JOIN domains d1 ON s1.domain_id = d1.id
        WHERE s1.keyword_id = s2.keyword_id
        AND d1.domain = ?
        AND s1.position <= 100
    )
"""
c.execute(q2, (comp_dom, my_dom))
print(f"Упущено нами фраз: {c.fetchone()[0]}")

conn.close()
