import os
import re

html_path = 'web/index.html'
with open(html_path, 'r', encoding='utf-8') as f:
    html = f.read()

# 1. Вырезаем старые скрипты и кнопки (любые вариации)
html = re.sub(r'<script>\s*function addSeoButton\(\)[\s\S]*?</script>', '', html)
html = re.sub(r'<script>\s*async function showSeoGap\(\)[\s\S]*?</script>', '', html)
html = re.sub(r'<div id="seo-panel"[\s\S]*?</div>', '', html)
html = re.sub(r'<button[^>]*id="seo-trigger"[^>]*>[\s\S]*?</button>', '', html)
html = re.sub(r'<button[^>]*onclick="document\.getElementById\(\'seo-panel\'\)[\s\S]*?</button>', '', html)

# 2. Вставляем чистый интерфейс
new_ui = """
<div id="seo-panel" style="position:fixed; bottom:20px; right:20px; width:340px; background:#1e1e1e; color:white; padding:15px; border-radius:10px; box-shadow:0 5px 15px rgba(0,0,0,0.5); z-index:9999; font-family:sans-serif; display:none;">
    <h3 style="margin:0 0 10px 0; font-size:16px; color:#ff3333;">🎯 SEO Gap-Анализ</h3>
    <label style="font-size:12px; color:#aaa;">Ваш домен:</label>
    <input type="text" id="seo-my" value="https://www.fire-prom.ru/" style="width:100%; padding:8px; margin-bottom:8px; border-radius:5px; border:none; box-sizing:border-box; color:black;">
    
    <label style="font-size:12px; color:#aaa;">Домен конкурента:</label>
    <input type="text" id="seo-comp" value="kmd-doors.ru" style="width:100%; padding:8px; margin-bottom:8px; border-radius:5px; border:none; box-sizing:border-box; color:black;">
    
    <button onclick="runGap()" style="width:100%; padding:10px; background:#ff3333; color:white; border:none; border-radius:5px; cursor:pointer; font-weight:bold;">Сравнить</button>
    <div id="seo-results" style="margin-top:10px; max-height:200px; overflow-y:auto; font-size:12px; line-height:1.4;"></div>
</div>

<button id="seo-trigger" style="position:fixed; bottom:20px; right:20px; z-index:9998; background:#ff3333; color:white; padding:12px 20px; border-radius:30px; border:none; font-weight:bold; box-shadow:0 4px 10px rgba(0,0,0,0.5);">🎯 SEO Gap-Анализ</button>

<script>
document.getElementById('seo-trigger').onclick = function() {
    document.getElementById('seo-panel').style.display='block';
    this.style.display='none';
};

async function runGap() {
    let my = document.getElementById('seo-my').value;
    let comp = document.getElementById('seo-comp').value;
    const resDiv = document.getElementById('seo-results');
    
    my = my.replace(/^https?:\\/\\//, '').replace(/^www\\./, '').replace(/\\/$/, '');
    comp = comp.replace(/^https?:\\/\\//, '').replace(/^www\\./, '').replace(/\\/$/, '');
    
    resDiv.innerHTML = 'Ищем пересечения в базе...';
    
    try {
        const res = await fetch(`/api/seo/gap?my=${my}&comp=${comp}`);
        const data = await res.json();
        
        if (data.error) {
            resDiv.innerHTML = `<span style="color:red">${data.error}</span>`;
            return;
        }
        if (!data.data || data.data.length === 0) {
            resDiv.innerHTML = 'Упущенных фраз не найдено.';
            return;
        }
        
        let out = `<b>Упущено фраз (${data.data.length}):</b><ul style="padding-left:15px; margin:5px 0;">`;
        data.data.forEach(item => {
            out += `<li style="margin-bottom:3px;"><b>${item.keyword}</b> <span style="color:#888;">(Частота: ${item.volume})</span></li>`;
        });
        out += '</ul>';
        resDiv.innerHTML = out;
    } catch(e) {
        resDiv.innerHTML = `<span style="color:red">Ошибка сети</span>`;
    }
}
</script>
"""

html = html.replace('</body>', new_ui + '\n</body>')

with open(html_path, 'w', encoding='utf-8') as f:
    f.write(html)
print("✅ Файл index.html полностью очищен и обновлен!")
