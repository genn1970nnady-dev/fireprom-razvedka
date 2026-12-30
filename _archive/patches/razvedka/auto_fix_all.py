import sqlite3
import re

print("🔧 Анализ таблиц базы данных seo.db...")
conn = sqlite3.connect('data/seo.db')
c = conn.cursor()

# 1. Смотрим колонки в таблице keywords
k_cols = [r[1] for r in c.execute("PRAGMA table_info(keywords)").fetchall()]
kw = 'keyword' if 'keyword' in k_cols else ('phrase' if 'phrase' in k_cols else ('word' if 'word' in k_cols else k_cols[1]))
vol = 'volume' if 'volume' in k_cols else ('freq' if 'freq' in k_cols else ('frequency' if 'frequency' in k_cols else k_cols[-1]))

# 2. Смотрим колонки в таблице domain_keyword_stats
s_cols = [r[1] for r in c.execute("PRAGMA table_info(domain_keyword_stats)").fetchall()]
pos = 'position' if 'position' in s_cols else ('pos' if 'pos' in s_cols else ('rank' if 'rank' in s_cols else 'position'))
typ = 'type' if 'type' in s_cols else ('intent' if 'intent' in s_cols else '')

print(f"✅ Найдены колонки: Слово='{kw}', Частота='{vol}', Позиция='{pos}', Тип='{typ}'")
conn.close()

# 3. Формируем правильный SQL-запрос
where_type = f"AND s2.{typ} = 'seo'" if typ else ""
sub_type = f"AND s1.{typ} = 'seo'" if typ else ""

sql = f"""
    SELECT DISTINCT k.{kw} as keyword, s2.{pos} as comp_position, k.{vol} as volume
    FROM domain_keyword_stats s2
    JOIN keywords k ON s2.keyword_id = k.id
    JOIN domains d2 ON s2.domain_id = d2.id
    WHERE d2.host LIKE ? {where_type}
    AND NOT EXISTS (
        SELECT 1 FROM domain_keyword_stats s1
        JOIN domains d1 ON s1.domain_id = d1.id
        WHERE s1.keyword_id = s2.keyword_id
        AND d1.host LIKE ? {sub_type}
    )
    ORDER BY k.{vol} DESC LIMIT 50
"""

# 4. Обновляем auto_gap.py
with open('auto_gap.py', 'r', encoding='utf-8') as f:
    gap_code = f.read()
gap_code = re.sub(r'sql = """.*?"""', f'sql = """{sql}"""', gap_code, flags=re.DOTALL)
with open('auto_gap.py', 'w', encoding='utf-8') as f:
    f.write(gap_code)

# 5. Обновляем server.py
with open('server.py', 'r', encoding='utf-8') as f:
    srv_code = f.read()
pattern = re.compile(r'sql = """.*?"""', re.DOTALL)
if pattern.search(srv_code):
    srv_code = pattern.sub(f'sql = """{sql}"""', srv_code)
    with open('server.py', 'w', encoding='utf-8') as f:
        f.write(srv_code)
    print("✅ server.py тоже обновлен!")

print("✅ Скрипты готовы к работе!")
