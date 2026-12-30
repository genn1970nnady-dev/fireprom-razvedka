import sqlite3
import os
import re

db_path = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/data/seo.db"
server_path = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/server.py"

conn = sqlite3.connect(db_path)
c = conn.cursor()

# Получаем все колонки
k_cols = [r[1] for r in c.execute("PRAGMA table_info(keywords)").fetchall()]

# Точно задаем названия (слово и частота)
kw_col = 'phrase' if 'phrase' in k_cols else 'keyword'
# Ищем колонку wordstat, если нет — volume, если нет — freq
vol_col = 'wordstat' if 'wordstat' in k_cols else ('volume' if 'volume' in k_cols else 'freq')

s_cols = [r[1] for r in c.execute("PRAGMA table_info(domain_keyword_stats)").fetchall()]
pos_col = 'position' if 'position' in s_cols else 'pos'

print(f"✅ Жестко заданы колонки: слово='{kw_col}', частота='{vol_col}', позиция='{pos_col}'")
conn.close()

# Формируем правильный SQL
sql = f"""
    SELECT DISTINCT k.{kw_col} as keyword, s2.{pos_col} as comp_position, k.{vol_col} as volume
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
    ORDER BY k.{vol_col} DESC LIMIT 50
"""

# Обновляем сервер
with open(server_path, 'r', encoding='utf-8') as f:
    content = f.read()

pattern = re.compile(r'if path == "seo/gap":.*?return self\.json\(\{.*?\}\)', re.DOTALL)
new_block = f'''if path == "seo/gap":
                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                my_dom = my_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/')
                comp_dom = comp_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/')
                if not my_dom or not comp_dom:
                    return self.error("Укажите оба домена")
                
                import sqlite3
                seo_conn = sqlite3.connect(os.path.join(BASE_DIR, "data", "seo.db"))
                seo_conn.row_factory = sqlite3.Row
                seo_cursor = seo_conn.cursor()
                
                sql = """{sql}"""
                
                try:
                    seo_cursor.execute(sql, (f'%{{comp_dom}}%', f'%{{my_dom}}%'))
                    rows = seo_cursor.fetchall()
                except Exception as e:
                    return self.error(f"Ошибка SQL: {{e}}")
                finally:
                    seo_conn.close()
                
                return self.json({{"my": my_dom, "comp": comp_dom, "data": [dict(r) for r in rows]}})'''

new_content, count = pattern.subn(new_block, content)
if count > 0:
    with open(server_path, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("✅ server.py обновлен с колонкой wordstat!")
else:
    print("⚠️ Не удалось найти блок для замены.")
