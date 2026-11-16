import sqlite3
conn = sqlite3.connect('data/seo.db')
c = conn.cursor()

print("Смотрим 5 случайных фраз, где pojkom.spb.ru в ТОП-10:\n")

q = """
    SELECT k.phrase, s2.position as comp_pos, s1.position as my_pos
    FROM domain_keyword_stats s2
    JOIN keywords k ON s2.keyword_id = k.id
    JOIN domains d2 ON s2.domain_id = d2.id
    LEFT JOIN domain_keyword_stats s1 ON s2.keyword_id = s1.keyword_id
    LEFT JOIN domains d1 ON s1.domain_id = d1.id AND d1.domain = 'fire-prom.ru'
    WHERE d2.domain = 'pojkom.spb.ru' AND s2.position <= 10
    LIMIT 5
"""

for row in c.execute(q):
    my_pos = row[2] if row[2] else "НЕТ В БАЗЕ"
    print(f"Фраза: {row[0]}")
    print(f"  Конкурент: {row[1]} место | Вы: {my_pos}")
conn.close()
