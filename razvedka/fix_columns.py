import sqlite3
import os
import re

print("🔧 Автоматическая адаптация колонок...")

conn = sqlite3.connect('data/seo.db')
cursor = conn.cursor()

# Получаем колонки таблицы keywords
cursor.execute("PRAGMA table_info(keywords)")
cols = [r[1] for r in cursor.fetchall()]
print(f"Колонки в таблице keywords: {cols}")

# Ищем колонку с названием слова
kw_col = None
for c in ['keyword', 'phrase', 'word', 'query', 'text', 'name']:
    if c in cols:
        kw_col = c
        break
if not kw_col: kw_col = cols[1] # Берем вторую колонку, если не нашли по имени

# Ищем колонку с частотностью
vol_col = None
for c in ['volume', 'freq', 'frequency', 'search_volume', 'count']:
    if c in cols:
        vol_col = c
        break
if not vol_col: vol_col = cols[-1]

print(f"✅ Используем: '{kw_col}' вместо 'keyword' и '{vol_col}' вместо 'volume'")
conn.close()

with open('server.py', 'r', encoding='utf-8') as f:
    content = f.read()

pattern = re.compile(r'if path == "seo/gap":.*?return self\.json\(\{.*?\}\)', re.DOTALL)

new_block = f'''if path == "seo/gap":
                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                if not my_dom or not comp_dom:
                    return self.error("Укажите оба домена")
                
                import sqlite3
                seo_db_path = os.path.join(BASE_DIR, "data", "seo.db")
                seo_conn = sqlite3.connect(seo_db_path)
                seo_conn.row_factory = sqlite3.Row
                seo_cursor = seo_conn.cursor()
                
                sql = """
                    SELECT DISTINCT k.{kw_col} as keyword, s2.position as comp_position, k.{vol_col} as volume
                    FROM domain_keyword_stats s2
                    JOIN keywords k ON s2.keyword_id = k.id
                    JOIN domains d2 ON s2.domain_id = d2.id
                    WHERE d2.host LIKE ?
                    AND NOT EXISTS (
                        SELECT 1 FROM domain_keyword_stats s1
                        JOIN domains d1 ON s1.domain_id = d1.id
                        WHERE s1.keyword_id = s2.keyword_id
                        AND d1.host LIKE ?
                    )
                    ORDER BY k.{vol_col} DESC LIMIT 50
                """
                
                try:
                    seo_cursor.execute("PRAGMA table_info(domain_keyword_stats)")
                    dcols = [r[1] for r in seo_cursor.fetchall()]
                    if 'type' in dcols:
                        sql = sql.replace("WHERE d2.host LIKE ?", "WHERE d2.host LIKE ? AND s2.type = 'seo'")
                        sql = sql.replace("AND d1.host LIKE ?", "AND d1.host LIKE ? AND s1.type = 'seo'")
                    
                    seo_cursor.execute(sql, (f'%{{comp_dom}}%', f'%{{my_dom}}%'))
                    rows = seo_cursor.fetchall()
                except Exception as e:
                    return self.error(f"Ошибка SQL: {{e}}")

                seo_conn.close()
                
                return self.json({{
                    "my": my_dom,
                    "comp": comp_dom,
                    "data": [dict(r) for r in rows]
                }})'''

new_content, count = pattern.subn(new_block, content)

if count > 0:
    with open('server.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("✅ server.py успешно обновлен с реальными колонками БД!")
else:
    print("⚠️ Не удалось найти блок для замены.")
