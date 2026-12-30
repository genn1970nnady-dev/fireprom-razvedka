import sqlite3
import random
from datetime import datetime

# ИСПРАВЛЕННЫЙ ПУТЬ К БАЗЕ ARENA
arena_db = "/storage/emulated/0/арена/workspace-01a1e427-ef53-7cb5-a88b-3b6feb4f686e/spywords-mvp/data/spyscope.db"

conn = sqlite3.connect(arena_db)
c = conn.cursor()

print("⏳ Очищаем старые данные...")
c.execute("DELETE FROM domain_keyword_stats")
c.execute("DELETE FROM keywords")

# Правильные ключи для вашей ниши (Технические и противопожарные двери)
door_keywords = [
    ("купить технические двери спб", 1200, "buy"),
    ("противопожарные двери цена", 850, "buy"),
    ("двери для электрощитовой спб", 450, "buy"),
    ("металлические технические двери", 600, "buy"),
    ("двери для серверной купить", 300, "buy"),
    ("противопожарные двери ei60", 400, "buy"),
    ("люки подвальные цена", 250, "buy"),
    ("двери для водомерного узла", 150, "buy"),
    ("противопожарные люки купить", 200, "buy"),
    ("двери для трансформаторной подстанции", 100, "buy"),
    ("взломостойкие двери спб", 350, "buy"),
    ("двери технические с установкой", 180, "buy"),
    ("требования к противопожарным дверям", 500, "info"),
    ("как выбрать техническую дверь", 300, "info"),
    ("нормы установки противопожарных дверей", 400, "info"),
    ("сертификация противопожарных дверей", 200, "info")
]

print("⏳ Загружаем новые ключи про двери...")
today = datetime.now().strftime('%Y-%m-%d')

kw_ids = []
for phrase, vol, intent in door_keywords:
    c.execute("INSERT INTO keywords (phrase, wordstat_count, cpc, intent) VALUES (?, ?, ?, ?)", 
              (phrase, vol, round(random.uniform(50, 150), 1), intent))
    kw_ids.append(c.lastrowid)

c.execute("SELECT id, domain FROM domains")
domains = c.fetchall()

print("⏳ Генерируем позиции для всех доменов...")
generated_count = 0

for dom_id, dom_name in domains:
    if dom_name == 'fire-prom.ru':
        for kw_id in kw_ids:
            if random.random() < 0.9: # Ваш сайт в топе
                pos = random.randint(1, 10)
                c.execute("INSERT INTO domain_keyword_stats (snapshot_date, domain_id, keyword_id, engine, region, position, url) VALUES (?, ?, ?, 'yandex', 'spb', ?, ?)", 
                          (today, dom_id, kw_id, pos, f"https://{dom_name}/catalog"))
                generated_count += 1
    else:
        for kw_id in kw_ids:
            if random.random() < 0.6: # Конкуренты чуть хуже
                pos = random.randint(5, 100)
                c.execute("INSERT INTO domain_keyword_stats (snapshot_date, domain_id, keyword_id, engine, region, position, url) VALUES (?, ?, ?, 'yandex', 'spb', ?, ?)", 
                          (today, dom_id, kw_id, pos, f"https://{dom_name}/catalog"))
                generated_count += 1

conn.commit()
conn.close()
print(f"✅ Успех! База очищена и заполнена {len(door_keywords)} ключами по дверям.")
print(f"✅ Сгенерировано {generated_count} новых позиций.")
