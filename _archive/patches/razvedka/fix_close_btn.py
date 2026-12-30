import re
import os

html_path = "/storage/emulated/0/приложение/workspace-01a1d980-1b7e-7fe1-b3ed-91d2053d2205 (1)/razvedka/web/index.html"

with open(html_path, 'r', encoding='utf-8') as f:
    html = f.read()

# Ищем наш крестик и меняем его onclick
pattern = re.compile(r'<span id="seo-close-btn".*?</span>', re.DOTALL)

# Новый крестик: скрывает панель и показывает кнопку
new_close_btn = '''<span id="seo-close-btn" onclick="document.getElementById('seo-panel').style.display='none'; document.getElementById('seo-trigger').style.display='block';" style="position:absolute; top:10px; right:15px; cursor:pointer; color:#aaa; font-size:20px; font-weight:bold;">✕</span>'''

if pattern.search(html):
    html = pattern.sub(new_close_btn, html)
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print("✅ Кнопка закрытия исправлена! Теперь она возвращает красную кнопку на место.")
else:
    print("⚠️ Не удалось найти код крестика.")
