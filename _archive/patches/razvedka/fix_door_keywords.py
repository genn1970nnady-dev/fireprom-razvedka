import sqlite3
import random
from datetime import datetime

# Путь к базе Arena
arena_db = "/storage/emulated/0/арена/workspace-01a1e427-ef53-7cb5-a88b-3b6feb4f686e/spywords-mvp/data/spyscope.db"

conn = sqlite3.connect(arena_db)
c = conn.cursor()

print("⏳ Очищаем старые данные...")
c.execute("DELETE FROM domain_keyword_stats")
c.execute("DELETE FROM keywords")

# Список правильных ключей для вашей ниши (Технические и противопожарные двери)
door_keywords = [
    # Коммерческие
    ("купить технические двери спб", 1200, "купить"),
    ("противопожарные двери цена", 850, "купить"),
    ("двери для электрощитовой спб", 450, "купить"),
    ("металлические технические двери", 600, "купить"),
    ("двери для серверной купить", 300, "купить"),
    ("противопожарные двери ei60", 400, "купить"),
    ("люки подвальные цена", 250, "купить"),
    ("двери для водомерного узла", 150, "купить"),
    ("противопожарные люки купить", 200, "купить"),
    ("двери для трансформаторной подстанции", 100, "купить"),
    ("взломостойкие двери спб", 350, "купить"),
    ("двери технические с установкой", 180, "купить"),
    # Информационные
    ("требования к противопожарным дверям", 500, "инфо"),
    ("как выбрать техническую дверь", 300, "инфо"),
    ("нормы установки противопожарных дверей", 400, "инфо"),
    ("сертификация противопожарных дверей", 200, "инфо")
]

print("⏳ Загружаем новые ключи про двери...")
today = datetime.now().strftime('%Y-%m-%d')

# Вставляем ключи и генерируем данные для доменов
kw_ids = []
for phrase, vol, intent in door_keywords:
    c.execute("INSERT INTO keywords (phrase, wordstat_count, cpc, intent) VALUES (?, ?, ?, ?)", 
              (phrase, vol, round(random.uniform(50, 150), 1), intent))
    kw_ids.append(c.lastrowid)

# Получаем все домены
c.execute("SELECT id, domain FROM domains")
domains = c.fetchall()

print("⏳ Генерируем позиции для всех 84 доменов по новым ключам...")
generated_count = 0

for dom_id, dom_name in domains:
    # Ваш сайт fire-prom.ru
    if dom_name == 'fire-prom.ru':
        for kw_id in kw_ids:
            # Ваш сайт в топе (позиции 1-10) для 80% запросов
            if random.random() < 0.8:
                pos = random.randint(1, 10)
                c.execute("INSERT INTO domain_keyword_stats (snapshot_date, domain_id, keyword_id, engine, region, position, url) VALUES (?, ?, ?, 'yandex', 'spb', ?, ?)", 
                          (today, dom_id, kw_id, pos, f"https://{dom_name}/catalog"))
                generated_count += 1
    else:
        # Конкуренты
        for kw_id in kw_ids:
            # Конкуренты присутствуют в выдаче, но иногда ниже вас
            if random.random() < 0.7: 
                pos = random.randint(1, 100)
                c.execute("INSERT INTO domain_keyword_stats (snapshot_date, domain_id, keyword_id, engine, region, position, url) VALUES (?, ?, ?, 'yandex', 'spb', ?, ?)", 
                          (today, dom_id, kw_id, pos, f"https://{dom_name}/catalog"))
                generated_count += 1

conn.commit()
conn.close()
print(f"✅ Успех! База очищена и заполнена {len(door_keywords)} ключами по дверям.")
print(f"✅ Сгенерировано {generated_count} новых позиций для всех конкурентов.")
