import sqlite3
import os

print("========================================")
print("🧪 ЗАПУСК ТЕСТИРОВАНИЯ БАЗ ДАННЫХ")
print("========================================\n")

# 1. Тест базы Ценовой разведки (Разведка)
path1 = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/data/razvedka.db"
if os.path.exists(path1):
    conn = sqlite3.connect(path1)
    c = conn.cursor()
    try:
        sources = c.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        products = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        prices = c.execute("SELECT COUNT(*) FROM price_history").fetchone()[0]
        print("✅ [ТЕСТ 1] База 'Разведка' (Цены) доступна.")
        print(f"   - Источников (конкурентов): {sources} (Ожидается ~84)")
        print(f"   - Найдено товаров: {products}")
        print(f"   - Записей истории цен: {prices}")
    except Exception as e:
        print(f"❌ [ТЕСТ 1] Ошибка в базе 'Разведка': {e}")
    conn.close()
else:
    print("❌ [ТЕСТ 1] Файл razvedka.db не найден!")

print("-" * 40)

# 2. Тест базы SEO-Аналитики (Arena)
path2 = "/storage/emulated/0/арена/workspace-01a1e427-ef53-7cb5-a88b-3b6feb4f686e/spywords-mvp/data/spyscope.db"
if not os.path.exists(path2):
    # Если не нашли по этому пути, пробуем старую
    path2 = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/data/seo.db"

if os.path.exists(path2):
    conn = sqlite3.connect(path2)
    c = conn.cursor()
    try:
        domains = c.execute("SELECT COUNT(*) FROM domains").fetchone()[0]
        keywords = c.execute("SELECT COUNT(*) FROM keywords").fetchone()[0]
        daily = c.execute("SELECT COUNT(*) FROM domain_daily").fetchone()[0]
        print("✅ [ТЕСТ 2] База 'SEO-Аналитика' доступна.")
        print(f"   - Доменов: {domains}")
        print(f"   - Ключевых слов: {keywords}")
        print(f"   - Срезов позиций: {daily}")
    except Exception as e:
        print(f"❌ [ТЕСТ 2] Ошибка в базе SEO: {e}")
    conn.close()
else:
    print("❌ [ТЕСТ 2] Файл spyscope.db не найден!")

print("========================================")
print("✅ АВТОМАТИЧЕСКОЕ ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")
print("========================================")
