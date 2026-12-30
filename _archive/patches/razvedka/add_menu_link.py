import os
path = 'web/index.html'
with open(path, 'r', encoding='utf-8') as f:
    html = f.read()

if 'http://127.0.0.1:8001' not in html:
    link_html = '''
    <a href="http://127.0.0.1:8001" target="_blank" style="display:block; padding: 10px 15px; color: #fff; text-decoration: none; background: #2a2a2a; margin: 5px 10px; border-radius: 5px; border-left: 3px solid #ff3333;">
        🔍 SEO-Анализ (SpyScope)
    </a>
    '''
    if 'Отчёты' in html:
        html = html.replace('>Отчёты<', f'></a>{link_html}<a href="#" style="display:none;">Отчёты<', 1)
    else:
        html = html.replace('</body>', link_html + '</body>')

    with open(path, 'w', encoding='utf-8') as f:
        f.write(html)
    print("✅ Ссылка на SEO-анализ добавлена в меню Разведки.")
else:
    print("ℹ️ Ссылка уже есть в меню.")
