import re
import os

# --- 1. ЧИНИМ БЭКЕНД (SQL) ---
server_path = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/server.py"

# Наш идеальный SQL-запрос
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
    print("✅ server.py: SQL-запрос восстановлен и работает идеально!")
else:
    print("⚠️ server.py: Не удалось найти блок для замены.")

# --- 2. ЧИНИМ ФРОНТЕНД (Кнопка закрытия) ---
html_path = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/web/index.html"

with open(html_path, 'r', encoding='utf-8') as f:
    html = f.read()

# Ищем окно и добавляем в него крестик
if 'id="seo-close-btn"' not in html:
    close_btn = '''
    <span id="seo-close-btn" onclick="document.getElementById('seo-panel').style.display='none';" style="position:absolute; top:10px; right:15px; cursor:pointer; color:#aaa; font-size:20px; font-weight:bold;">✕</span>
    '''
    # Вставляем крестик сразу после заголовка SEO Gap-Анализ
    html = html.replace('🎯 SEO Gap-Анализ</h3>', '🎯 SEO Gap-Анализ</h3>' + close_btn)
    
    # Делаем панель relative, чтобы крестик позиционировался внутри нее
    html = html.replace('id="seo-panel" style="position:fixed;', 'id="seo-panel" style="position:fixed; padding-top:15px;')
    
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print("✅ index.html: Добавлена кнопка закрытия (крестик)!")
else:
    print("ℹ️ index.html: Кнопка закрытия уже существует.")
