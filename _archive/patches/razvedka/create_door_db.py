import sqlite3
import os
import random

db_path = 'data/seo.db'
if os.path.exists(db_path):
    os.remove(db_path)

conn = sqlite3.connect(db_path)
c = conn.cursor()

c.execute("CREATE TABLE domains (id INTEGER PRIMARY KEY, domain TEXT UNIQUE)")
c.execute("CREATE TABLE keywords (id INTEGER PRIMARY KEY, phrase TEXT UNIQUE, volume INTEGER)")
c.execute("CREATE TABLE domain_keyword_stats (id INTEGER PRIMARY KEY, domain_id INTEGER, keyword_id INTEGER, position INTEGER)")

domains = ['fire-prom.ru', 'kmd-doors.ru', 'zmdognebor.ru', 'spb.stall-doors.ru', 'proem.spb.ru', 'dveri-spb.ru']
for d in domains:
    c.execute("INSERT INTO domains (domain) VALUES (?)", (d,))

keywords = [
    ("технические двери спб", 500), ("противопожарные двери купить", 1200), 
    ("двери для электрощитовой", 300), ("люки подвальные цена", 150), 
    ("двери ei60 спб", 400), ("противопожарные люки", 250), 
    ("металлические двери для серверной", 80), ("двери для водомерного узла", 50),
    ("двери для трансформаторной подстанции", 40), ("взломостойкие двери спб", 110)
]
for kw, vol in keywords:
    c.execute("INSERT INTO keywords (phrase, volume) VALUES (?, ?)", (kw, vol))

dom_ids = {d: c.execute("SELECT id FROM domains WHERE domain=?", (d,)).fetchone()[0] for d in domains}
kw_ids = {kw[0]: c.execute("SELECT id FROM keywords WHERE phrase=?", (kw[0],)).fetchone()[0] for kw in keywords}

for kw in keywords:
    phrase = kw[0]
    if phrase in ["технические двери спб", "противопожарные двери купить"]:
        c.execute("INSERT INTO domain_keyword_stats (domain_id, keyword_id, position) VALUES (?, ?, ?)", (dom_ids['fire-prom.ru'], kw_ids[phrase], 5))
    
    for comp in domains[1:]:
        pos = random.randint(1, 30)
        c.execute("INSERT INTO domain_keyword_stats (domain_id, keyword_id, position) VALUES (?, ?, ?)", (dom_ids[comp], kw_ids[phrase], pos))

conn.commit()
conn.close()
print("✅ Новая база seo.db с техническими дверями создана!")
