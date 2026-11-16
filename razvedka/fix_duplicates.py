import re

server_path = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/server.py"

# Используем GROUP BY для склейки дублей и берем минимальную позицию конкурента
sql = """
    SELECT k.phrase as keyword, MIN(s2.position) as comp_position, MAX(k.wordstat_count) as volume
    FROM domain_keyword_stats s2
    JOIN keywords k ON s2.keyword_id = k.id
    JOIN domains d2 ON s2.domain_id = d2.id
    WHERE d2.domain LIKE ? 
    AND s2.position <= 10
    AND s2.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
    AND NOT EXISTS (
        SELECT 1 FROM domain_keyword_stats s1
        JOIN domains d1 ON s1.domain_id = d1.id
        WHERE s1.keyword_id = s2.keyword_id
        AND d1.domain LIKE ?
        AND s1.position <= 50
        AND s1.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
    )
    GROUP BY k.phrase
    ORDER BY volume DESC LIMIT 50
"""

with open(server_path, 'r', encoding='utf-8') as f:
    content = f.read()

pattern = re.compile(r'if path == "seo/gap":.*?return self\.json\(\{.*?\}\)', re.DOTALL)
new_block = f'''if path == "seo/gap":
                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                my_dom = my_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/').strip('.')
                comp_dom = comp_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/').strip('.')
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
    print("✅ SQL обновлен: добавлена группировка GROUP BY для удаления дублей!")
else:
    print("⚠️ Не удалось найти блок.")
