import sqlite3
import os
import re

print("🔧 Запуск авто-починки интеграции SEO...")

db_path = 'data/seo.db'
if not os.path.exists(db_path):
    print("❌ Ошибка: файл data/seo.db не найден.")
    exit(1)

conn = sqlite3.connect(db_path)
c = conn.cursor()
tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print(f"ℹ️ Найдены таблицы: {tables}")

if 'positions' not in tables:
    print("❌ В базе НЕТ таблицы 'positions'. Ищу альтернативы...")
    # Пытаемся найти таблицу с позициями
    pos_table = None
    for t in tables:
        if 'pos' in t.lower() or 'result' in t.lower() or 'rank' in t.lower():
            pos_table = t
            break
    if not pos_table:
        print("❌ Не удалось найти таблицу с позициями автоматически. Пришлите список таблиц разработчику.")
        exit(1)
    print(f"✅ Найдена альтернативная таблица: {pos_table}")
else:
    pos_table = 'positions'

cols = [r[1] for r in c.execute(f"PRAGMA table_info({pos_table})").fetchall()]
print(f"ℹ️ Колонки таблицы {pos_table}: {cols}")

# Проверяем, как хранится домен (строкой или через ID)
if 'domain_id' in cols:
    print("ℹ️ Используется нормализованная схема (domain_id). Добавляем JOIN с таблицей domains.")
    sql = f'''
        SELECT DISTINCT k.keyword, p2.position as comp_position, k.volume
        FROM {pos_table} p2
        JOIN keywords k ON p2.keyword_id = k.id
        JOIN domains d2 ON p2.domain_id = d2.id
        WHERE d2.host LIKE ? AND p2.type = 'seo'
        AND NOT EXISTS (
            SELECT 1 FROM {pos_table} p1
            JOIN domains d1 ON p1.domain_id = d1.id
            WHERE p1.keyword_id = p2.keyword_id
            AND d1.host LIKE ? AND p1.type = 'seo'
        )
        ORDER BY k.volume DESC LIMIT 50
    '''
else:
    print("ℹ️ Используется прямая колонка domain. Оставляем простой запрос.")
    sql = f'''
        SELECT DISTINCT k.keyword, p2.position as comp_position, k.volume
        FROM {pos_table} p2
        JOIN keywords k ON p2.keyword_id = k.id
        WHERE p2.domain LIKE ? AND p2.type = 'seo'
        AND NOT EXISTS (
            SELECT 1 FROM {pos_table} p1
            WHERE p1.keyword_id = p2.keyword_id
            AND p1.domain LIKE ? AND p1.type = 'seo'
        )
        ORDER BY k.volume DESC LIMIT 50
    '''

conn.close()

with open('server.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Ищем старый SQL-запрос внутри блока seo/gap и заменяем его на правильный
pattern = re.compile(r"seo_cursor\.execute\('''.*?'''\s*,\s*\(f'%\{comp_dom\}%',\s*f'%\{my_dom\}%'\)\)", re.DOTALL)
replacement = f"seo_cursor.execute('''{sql}''', (f'%{{comp_dom}}%', f'%{{my_dom}}%'))"

new_content, count = pattern.subn(replacement, content)

if count > 0:
    with open('server.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("✅ server.py успешно обновлен! SQL-запрос адаптирован под вашу БД.")
else:
    print("⚠️ Не удалось найти старый SQL-запрос в server.py. Возможно, код уже был изменен.")
