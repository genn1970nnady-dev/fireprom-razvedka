import os
import re

html_path = 'web/index.html'
if not os.path.exists(html_path):
    print("❌ Файл index.html не найден!")
    exit(1)

with open(html_path, 'r', encoding='utf-8') as f:
    html = f.read()

# 1. Меняем дефолтное значение в поле ввода
html = html.replace('id="seo-my" value="fire-prom.ru"', 'id="seo-my" value="https://www.fire-prom.ru/"')

# 2. Обновляем функцию runGap, чтобы она очищала URL перед отправкой
old_js = """    const my = document.getElementById('seo-my').value;
    const comp = document.getElementById('seo-comp').value;"""

new_js = """    let my = document.getElementById('seo-my').value;
    let comp = document.getElementById('seo-comp').value;
    
    // Очищаем URL от https://, http://, www. и слешей на конце
    my = my.replace(/^https?:\\/\\//, '').replace(/^www\\./, '').replace(/\\/$/, '');
    comp = comp.replace(/^https?:\\/\\//, '').replace(/^www\\./, '').replace(/\\/$/, '');"""

if old_js in html:
    html = html.replace(old_js, new_js)
    print("✅ JS-функция обновлена (автоочистка URL).")
else:
    print("⚠️ Не удалось найти JS-код для обновления.")

with open(html_path, 'w', encoding='utf-8') as f:
    f.write(html)

print("✅ Интерфейс обновлен! Ваш домен теперь вписан по умолчанию.")
