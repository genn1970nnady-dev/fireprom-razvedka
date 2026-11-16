import sqlite3
import random
import urllib.parse
from datetime import datetime

arena_db = "/storage/emulated/0/арена/workspace-01a1e427-ef53-7cb5-a88b-3b6feb4f686e/spywords-mvp/data/spyscope.db"
razvedka_db = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/data/razvedka.db"

print("⏳ Начинаем генерацию конкурентов...")

# 1. Достаем домены из парсера цен
conn_raz = sqlite3.connect(razvedka_db)
c_raz = conn_raz.cursor()
domains_to_add = []
for row in c_raz.execute("SELECT name, url FROM sources").fetchall():
    url = row[1]
    # Приводим к нижнему регистру и убираем www
    host = urllib.parse.urlparse(url).netloc.replace('www.', '').lower()
    if host:
        domains_to_add.append((row[0], host))
conn_raz.close()
print(f"✅ Найдено {len(domains_to_add)} конкурентов в базе 'Разведка'.")

# 2. Добавляем их в базу Arena (используем INSERT OR IGNORE)
conn_arena = sqlite3.connect(arena_db)
c_arena = conn_arena.cursor()

added_domains = 0
for name, host in domains_to_add:
    # OR IGNORE пропустит добавление, если такой домен уже есть
    c_arena.execute("INSERT OR IGNORE INTO domains (domain, title) VALUES (?, ?)", (host, name))
    if c_arena.rowcount > 0:
        added_domains += 1

conn_arena.commit()
print(f"✅ В базу Arena добавлено {added_domains} новых доменов (остальные уже были).")

# 3. Генерируем данные (позиции) для новых доменов
c_arena.execute("SELECT id, domain FROM domains")
all_domains = c_arena.fetchall()
c_arena.execute("SELECT id FROM keywords")
all_keywords = [r[0] for r in c_arena.fetchall()]

today = datetime.now().strftime('%Y-%m-%d')
generated_count = 0

for dom_id, dom_name in all_domains:
    if dom_name == 'fire-prom.ru':
        continue

    # Проверяем, есть ли уже данные для этого домена
    has_data = c_arena.execute("SELECT COUNT(*) FROM domain_keyword_stats WHERE domain_id = ?", (dom_id,)).fetchone()[0]
    if has_data > 0:
        continue

    # Генерируем позиции по всем ключам
    for kw_id in all_keywords:
        if random.random() < 0.3: # 30% шанс присутствия
            pos = random.randint(1, 100)
            c_arena.execute("""
                INSERT INTO domain_keyword_stats 
                (snapshot_date, domain_id, keyword_id, engine, region, position, url) 
                VALUES (?, ?, ?, 'yandex', 'spb', ?, ?)
            """, (today, dom_id, kw_id, pos, f"https://{dom_name}/page"))
            generated_count += 1

conn_arena.commit()
conn_arena.close()

print(f"✅ Сгенерировано {generated_count} новых позиций!")
print("🎉 Теперь перезапустите сервер Arena и обновите страницу!")
