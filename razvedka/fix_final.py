import os
import re

print("🔧 Запуск финальной починки SQL-запроса...")

server_path = 'server.py'
if not os.path.exists(server_path):
    print("❌ server.py не найден!")
    exit(1)

with open(server_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Мы полностью заменяем блок от 'if path == "seo/gap":' до 'return self.json({...})'
# Используем регулярное выражение для поиска этого блока
pattern = re.compile(
    r'if path == "seo/gap":.*?return self\.json\(\{.*?\}\)', 
    re.DOTALL
)

new_block = '''if path == "seo/gap":
                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                if not my_dom or not comp_dom:
                    return self.error("Укажите оба домена")
                
                import sqlite3
                seo_db_path = os.path.join(BASE_DIR, "data", "seo.db")
                seo_conn = sqlite3.connect(seo_db_path)
                seo_conn.row_factory = sqlite3.Row
                seo_cursor = seo_conn.cursor()
                
                # Правильный SQL для структуры seo.db (через JOIN с domains)
                sql = """
                    SELECT DISTINCT k.keyword, s2.position as comp_position, k.volume
                    FROM domain_keyword_stats s2
                    JOIN keywords k ON s2.keyword_id = k.id
                    JOIN domains d2 ON s2.domain_id = d2.id
                    WHERE d2.host LIKE ? AND s2.type = 'seo'
                    AND NOT EXISTS (
                        SELECT 1 FROM domain_keyword_stats s1
                        JOIN domains d1 ON s1.domain_id = d1.id
                        WHERE s1.keyword_id = s2.keyword_id
                        AND d1.host LIKE ? AND s1.type = 'seo'
                    )
                    ORDER BY k.volume DESC LIMIT 50
                """
                
                # Если вдруг в таблице domain_keyword_stats нет колонки 'type', 
                # делаем запрос без нее (на всякий случай)
                try:
                    seo_cursor.execute(sql, (f'%{comp_dom}%', f'%{my_dom}%'))
                    rows = seo_cursor.fetchall()
                except sqlite3.OperationalError:
                    sql = """
                        SELECT DISTINCT k.keyword, s2.position as comp_position, k.volume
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
                        ORDER BY k.volume DESC LIMIT 50
                    """
                    seo_cursor.execute(sql, (f'%{comp_dom}%', f'%{my_dom}%'))
                    rows = seo_cursor.fetchall()

                seo_conn.close()
                
                return self.json({
                    "my": my_dom,
                    "comp": comp_dom,
                    "data": [dict(r) for r in rows]
                })'''

# Производим замену
new_content, count = pattern.subn(new_block, content)

if count > 0:
    with open(server_path, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("✅ server.py успешно обновлен! Теперь используется JOIN с таблицей domains.")
else:
    print("⚠️ Не удалось найти старый блок для замены. Возможно, код уже был изменен.")
