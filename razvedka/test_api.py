import urllib.request
import json

def check_endpoint(port, path, description):
    url = f"http://127.0.0.1:{port}{path}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=5) as response:
            status = response.status
            # Пытаемся прочитать JSON, если это API
            if "api" in path:
                data = json.loads(response.read().decode('utf-8'))
                print(f"✅ [OK] {description} (Порт {port}) — Статус: {status}, JSON получен.")
            else:
                print(f"✅ [OK] {description} (Порт {port}) — Статус: {status}.")
            return True
    except urllib.error.HTTPError as e:
        print(f"❌ [FAIL] {description} (Порт {port}) — Ошибка HTTP: {e.code}")
        return False
    except Exception as e:
        print(f"❌ [FAIL] {description} (Порт {port}) — Ошибка сети: {e}")
        return False

print("========================================")
print("🧪 ТЕСТИРОВАНИЕ API И ИНТЕРФЕЙСА")
print("========================================\n")

print("--- 🛑 Модуль Ценовой разведки (Порт 8000) ---")
check_endpoint(8000, "/", "Загрузка главной страницы")
check_endpoint(8000, "/api/overview", "Загрузка данных дашборда")
check_endpoint(8000, "/api/export/products.csv", "Выгрузка CSV")
check_endpoint(8000, "/api/sources", "Список источников (84 конкурента)")

print("\n--- 🛑 Модуль SEO-Аналитики (Порт 8001) ---")
check_endpoint(8001, "/", "Загрузка интерфейса Arena")
check_endpoint(8001, "/api/meta?region=spb", "Метаданные (СПб)")
check_endpoint(8001, "/api/domains?region=spb", "Список доменов для сравнения")

print("\n--- 🛑 Проверка проблемных кнопок (Ожидаем ошибку 404) ---")
# Именно эти кнопки мы хотели починить
check_endpoint(8001, "/api/gap?my=fire-prom.ru&competitor=ogne-centre.ru", "Gap-Анализ (внутри Arena)")
check_endpoint(8001, "/api/battle?a=fire-prom.ru&b=pojkom.spb.ru", "Битва доменов (внутри Arena)")
print("\n========================================")
