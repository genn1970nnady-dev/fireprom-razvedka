import sqlite3
import os

DB_PATH = 'data/razvedka.db'

# Список ваших конкурентов из CSV
competitors = [
    ("Эконом Двери", "econom-doors.ru"),
    ("Двери Металл В", "dverimetallv.ru"),
    ("Лабрадор Строй", "labrador-spb.ru"),
    ("NW Prime", "nw-prime.com"),
    ("СПб Двери", "spbdveri.ru"),
    ("Контур Опт", "konturopt.ru"),
    ("СМК 24", "smk24.ru"),
    ("Двери Невада", "dverinevada.ru"),
    ("Тайфун", "taifun.ru"),
    ("АМКО", "amk.com.ru"),
    ("ZA Doors", "za-door.ru"),
    ("Тоун", "toun.spb.ru"),
    ("Двери Кондор", "dverikondor.ru"),
    ("Двери Гранит", "dverigranit.ru"),
    ("Грант СПб", "grant-spb.ru"),
    ("Двери Монолит", "dverimonolit.ru"),
    ("Двери СПб", "dveri-spb.ru"),
    ("Строймонтаж СПб", "stroymontazh-spb.ru"),
    ("VinDoor", "vindoor.ru"),
    ("Yes Doors", "yesdoors.ru"),
    ("Завод Стальнов", "zavodstalnov.ru"),
    ("Двери Север", "dverisever.ru"),
    ("Арт-Сталь", "art-stal.ru"),
    ("Имгранд", "imgrand.ru"),
    ("Противопожарные двери СПб", "protivopozharnye-spb.ru"),
    ("АДК", "adk-dveri.ru"),
    ("Сталия", "stalia.ru"),
    ("Завод Двери", "zavoddveri.ru"),
    ("Сварник", "svarnik.ru"),
    ("Застава", "zastava-dveri.ru"),
    ("Пульсар Дорс", "pulsardoors.ru"),
    ("Двери Лава", "dverilava.ru"),
    ("Альфа Трейдс", "alfatrades.ru"),
    ("Галан", "galan.ru"),
    ("KSB Doors", "ksbdoors.ru"),
    ("Двери ДПМ", "dveri-dpm.ru"),
    ("DL Groups", "dlgroups.ru"),
    ("Гарант Двери", "garantdveri.spb.ru"),
    ("Стоп Файер", "stopfire.ru"),
    ("Миркон", "mirkon.ru"),
    ("Forssan", "forssan.ru"),
    ("Юпитер Строй", "jupiter-stroy.ru"),
    ("Safe Doors", "safedoors.ru"),
    ("БЛТ Берег", "blt-bereg.ru"),
    ("Engineer", "engineer.ru"),
    ("Стальная линия", "steelline-spb.ru"),
    ("Промет", "fabrika-promet.ru"),
    ("РосБроня", "dveri-rosbronya.ru"),
    ("SE-DOORS", "spb-se-doors.ru"),
    ("Двери Вектор", "dverimetalb.ru"),
    ("ОптСтрой", "optstroi.spb.ru"),
    ("Стальной Стандарт", "stalnoy-standart.com"),
    ("ДВТ", "dvt.sph.ru"),
    ("Двери Броня", "bronya-dveri.ru"),
    ("ГК Грантъ", "dverjegnit.ru"),
    ("Стальная дверь (ДТР)", "sph.dveri-straj.ru"),
    ("Гардиан", "guardian.ru"),
    ("Торэкс", "torex.ru"),
    ("Бульдорс", "buldoors.ru"),
    ("Argus", "argushop.ru"),
    ("Эльбор", "elbor.ru"),
    ("Сударь", "sudar-door.com"),
    ("ВДК", "dveri-vdk.ru"),
    ("Урал-Термо", "uraltermo.ru"),
    ("Novakey", "novakey.ru"),
    ("Двекрон", "dvekron.ru"),
    ("Дверной Континент", "dvernoykontinent.ru"),
    ("ЛВН", "lvn47.ru"),
    ("ПОРТАЛ СПБ", "guardian.spb.ru"),
    ("vdomdveri.ru", "vdomdveri.ru"),
    ("Двери Опт 24", "dveriopt24.ru"),
    ("Двери СПб (dveri-gpb.ru)", "dveri-gpb.ru"),
    ("DVERI TERMO", "dveritermo.com"),
    ("КМД", "kmd-doors.ru"),
    ("Огнебор", "zmdognebor.ru"),
    ("Сталл-Doors", "spb.stall-doors.ru"),
    ("Проем", "proem.spb.ru"),
    ("Альбатрос", "albatrosdveri.ru")
]

def import_sources():
    if not os.path.exists(DB_PATH):
        print(f"Ошибка: База данных {DB_PATH} не найдена. Запустите сервер (python3 server.py) один раз, чтобы она создалась.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    added = 0
    skipped = 0

    print("Начинаю импорт конкурентов в базу данных...")
    for name, domain in competitors:
        url = f"https://{domain}"
        
        # Используем INSERT OR IGNORE, чтобы не было дублей
        cursor.execute('''
            INSERT OR IGNORE INTO sources 
            (name, url, region, freq, status, created_at) 
            VALUES (?, ?, 'Санкт-Петербург', 'Каждый день', 'pending', datetime('now'))
        ''', (name, url))
        
        if cursor.rowcount > 0:
            added += 1
        else:
            skipped += 1

    conn.commit()
    conn.close()
    print(f"✅ Успешно добавлено {added} новых источников. Пропущено (уже были): {skipped}.")

if __name__ == "__main__":
    import_sources()
