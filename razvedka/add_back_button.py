import os

# Путь к файлу index.html проекта Arena (порт 8001)
html_path = "/storage/emulated/0/арена/workspace-01a1e427-ef53-7cb5-a88b-3b6feb4f686e/spywords-mvp/static/index.html"

if not os.path.exists(html_path):
    print(f"❌ Файл не найден по пути: {html_path}")
    exit(1)

with open(html_path, 'r', encoding='utf-8') as f:
    html = f.read()

# Проверяем, нет ли уже такой кнопки
if 'http://127.0.0.1:8000' not in html:
    back_btn = '''
<a href="http://127.0.0.1:8000" style="position:fixed; bottom:20px; left:20px; z-index:9999; background:#ff8c00; color:white; padding:10px 20px; border-radius:30px; text-decoration:none; font-weight:bold; box-shadow:0 4px 10px rgba(0,0,0,0.5); font-family:sans-serif; font-size:14px;">
    ⬅️ Вернуться к парсеру цен
</a>
'''
    # Вставляем перед закрывающим тегом body
    html = html.replace('</body>', back_btn + '\n</body>')
    
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print("✅ Кнопка возврата успешно добавлена в интерфейс Arena!")
else:
    print("ℹ️ Кнопка возврата уже существует.")
