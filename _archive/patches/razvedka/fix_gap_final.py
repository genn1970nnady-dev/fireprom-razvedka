import os
import re

# Путь к серверу Разведки (Порт 8000)
server_path = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/server.py"

if not os.path.exists(server_path):
    server_path = 'server.py'

with open(server_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Ищем блок с Gap-анализом и полностью заменяем SQL-запрос
pattern = re.compile(r'if path == "seo/gap":.*?return self\.json\(\{.*?\}\)', re.DOTALL)

new_block = '''if path == "seo/gap":
                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                
                my_dom = my_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/')
                comp_dom = comp_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/')
                
                if not my_dom or not comp_dom:
                    return self.error("Укажите оба домена")
                
                import sqlite3
                seo_db_path = os.path.join(BASE_DIR, "data", "seo.db")
                seo_conn = sqlite3.connect(seo_db_path)
                seo_conn.row_factory = sqlite3.Row
                seo_cursor = seo_conn.cursor()
                
                # ПРАВИЛЬНЫЙ SQL ДЛЯ БАЗЫ ARENA (domain_daily)
                sql = """
                    SELECT DISTINCT k.keyword as keyword, d2.position as comp_position, k.volume as volume
                    FROM domain_daily d2
                    JOIN keywords k ON d2.keyword_id = k.id
                    JOIN domains dom2 ON d2.domain_id = dom2.id
                    WHERE dom2.domain LIKE ? 
                    AND NOT EXISTS (
                        SELECT 1 FROM domain_daily d1
                        JOIN domains dom1 ON d1.domain_id = dom1.id
                        WHERE d1.keyword_id = d2.keyword_id
                        AND dom1.domain LIKE ?
                    )
                    ORDER BY k.volume DESC LIMIT 50
                """
                
                try:
                    seo_cursor.execute(sql, (f'%{comp_dom}%', f'%{my_dom}%'))
                    rows = seo_cursor.fetchall()
                except Exception as e:
                    return self.error(f"Ошибка SQL: {e}")
                finally:
                    seo_conn.close()
                
                return self.json({
                    "my": my_dom,
                    "comp": comp_dom,
                    "data": [dict(r) for r in rows]
                })'''

new_content, count = pattern.subn(new_block, content)

if count > 0:
    with open(server_path, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("✅ server.py обновлен под схему Arena (таблица domain_daily)!")
else:
    print("⚠️ Не удалось найти блок для замены.")
