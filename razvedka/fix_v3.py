import sqlite3
import re

print("🔧 Финальная адаптация схемы БД...")
conn = sqlite3.connect('data/seo.db')
c = conn.cursor()

# 1. Ищем, как называется колонка с доменом в таблице domains
d_cols = [r[1] for r in c.execute("PRAGMA table_info(domains)").fetchall()]
dom_col = next((col for col in ['domain', 'host', 'url', 'name'] if col in d_cols), d_cols[1])
print(f"✅ Домен находится в колонке: {dom_col}")

# 2. Ищем колонку со словом и частотой в таблице keywords
k_cols = [r[1] for r in c.execute("PRAGMA table_info(keywords)").fetchall()]
kw_col = next((col for col in ['keyword', 'phrase', 'word', 'query'] if col in k_cols), k_cols[1])

vol_col = 'id' 
for possible in ['volume', 'freq', 'frequency', 'shows', 'count', 'search_volume', 'ws']:
    if possible in k_cols:
        vol_col = possible
        break
print(f"✅ Слово в колонке: {kw_col}, Частота в колонке: {vol_col}")

# 3. Ищем позицию в domain_keyword_stats
s_cols = [r[1] for r in c.execute("PRAGMA table_info(domain_keyword_stats)").fetchall()]
pos_col = next((col for col in ['position', 'pos', 'rank'] if col in s_cols), 'position')

# 4. Проверяем, есть ли фильтр по типу (seo/ads)
typ_filter = "AND s2.type = 'seo'" if 'type' in s_cols else ""
sub_typ_filter = "AND s1.type = 'seo'" if 'type' in s_cols else ""

conn.close()

sql = f"""
    SELECT DISTINCT k.{kw_col} as keyword, s2.{pos_col} as comp_position, k.{vol_col} as volume
    FROM domain_keyword_stats s2
    JOIN keywords k ON s2.keyword_id = k.id
    JOIN domains d2 ON s2.domain_id = d2.id
    WHERE d2.{dom_col} LIKE ? {typ_filter}
    AND NOT EXISTS (
        SELECT 1 FROM domain_keyword_stats s1
        JOIN domains d1 ON s1.domain_id = d1.id
        WHERE s1.keyword_id = s2.keyword_id
        AND d1.{dom_col} LIKE ? {sub_typ_filter}
    )
    ORDER BY k.{vol_col} DESC LIMIT 50
"""

# Обновляем auto_gap.py
with open('auto_gap.py', 'r', encoding='utf-8') as f:
    gap_code = f.read()
gap_code = re.sub(r'sql = """.*?"""', f'sql = """{sql}"""', gap_code, flags=re.DOTALL)
with open('auto_gap.py', 'w', encoding='utf-8') as f:
    f.write(gap_code)

# Обновляем server.py
with open('server.py', 'r', encoding='utf-8') as f:
    srv_code = f.read()
pattern = re.compile(r'sql = """.*?"""', re.DOTALL)
if pattern.search(srv_code):
    srv_code = pattern.sub(f'sql = """{sql}"""', srv_code)
    with open('server.py', 'w', encoding='utf-8') as f:
        f.write(srv_code)
    print("✅ server.py обновлен!")

print("✅ Все скрипты готовы!")
