import re

path = 'web/index.html'
with open(path, 'r', encoding='utf-8') as f:
    html = f.read()

# Удаляем сломанный кусок, который вставил прошлый скрипт
html = re.sub(r'<a href="http://127\.0\.0\.1:8001".*?</a>', '', html, flags=re.DOTALL)
html = re.sub(r'<a href="#" style="display:none;">Отчёты<', '>Отчёты<', html)

# Добавляем аккуратную кнопку в правый нижний угол, над Gap-анализом
btn = '''
<a href="http://127.0.0.1:8001" target="_blank" style="position:fixed; bottom:80px; right:20px; z-index:9997; background:#007bff; color:white; padding:10px 20px; border-radius:30px; text-decoration:none; font-weight:bold; box-shadow:0 4px 10px rgba(0,0,0,0.5); font-family:sans-serif;">🔍 Открыть SEO-Анализ</a>
'''
if 'http://127.0.0.1:8001' not in html:
    html = html.replace('</body>', btn + '\n</body>')

with open(path, 'w', encoding='utf-8') as f:
    f.write(html)
print("✅ Верстка Разведки восстановлена!")
