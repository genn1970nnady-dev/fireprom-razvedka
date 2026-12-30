import os

# 1. Патчим server.py
server_path = 'server.py'
if os.path.exists(server_path):
    with open(server_path, 'r', encoding='utf-8') as f:
        content = f.read()

    anchor = '            return self.error("Неизвестный метод API: /" + path, 404)'
    seo_api = '''
            # --- ИНТЕГРАЦИЯ SEO (GAP-АНАЛИЗ) ---
            if path == "seo/gap":
                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                if not my_dom or not comp_dom:
                    return self.error("Укажите оба домена")
                
                import sqlite3
                seo_db_path = os.path.join(BASE_DIR, "data", "seo.db")
                seo_conn = sqlite3.connect(seo_db_path)
                seo_conn.row_factory = sqlite3.Row
                seo_cursor = seo_conn.cursor()
                
                seo_cursor.execute(\'\'\'
                    SELECT DISTINCT k.keyword, p2.position as comp_position, k.volume
                    FROM positions p2
                    JOIN keywords k ON p2.keyword_id = k.id
                    WHERE p2.domain LIKE ? AND p2.type = 'seo'
                    AND NOT EXISTS (
                        SELECT 1 FROM positions p1
                        WHERE p1.keyword_id = p2.keyword_id
                        AND p1.domain LIKE ? AND p1.type = 'seo'
                    )
                    ORDER BY k.volume DESC LIMIT 50
                \'\'\', (f'%{comp_dom}%', f'%{my_dom}%'))
                
                rows = seo_cursor.fetchall()
                seo_conn.close()
                
                return self.json({
                    "my": my_dom,
                    "comp": comp_dom,
                    "data": [dict(r) for r in rows]
                })
            # -----------------------------------

'''
    if 'path == "seo/gap"' not in content:
        content = content.replace(anchor, seo_api + anchor)
        with open(server_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print("✅ server.py успешно обновлен (API добавлено).")
    else:
        print("ℹ️ server.py уже содержит API.")

# 2. Патчим index.html (добавляем плавающую кнопку)
html_path = 'web/index.html'
if os.path.exists(html_path):
    with open(html_path, 'r', encoding='utf-8') as f:
        html_content = f.read()

    js_code = '''
    <script>
    function addSeoButton() {
        if(document.getElementById('seo-gap-btn')) return;
        let btn = document.createElement('button');
        btn.id = 'seo-gap-btn';
        btn.innerHTML = '🎯 SEO Gap-анализ';
        btn.style.cssText = 'position:fixed; bottom:20px; right:20px; z-index:9999; background:#ff3333; color:white; padding:15px 25px; border-radius:50px; font-weight:bold; border:none; box-shadow:0 4px 10px rgba(0,0,0,0.5); cursor:pointer; font-size:16px;';
        btn.onclick = showSeoGap;
        document.body.appendChild(btn);
    }

    async function showSeoGap() {
        const myDom = prompt("Введите ВАШ домен (например, fire-prom.ru):");
        if (!myDom) return;
        const compDom = prompt("Введите домен КОНКУРЕНТА:");
        if (!compDom) return;

        const res = await fetch(`/api/seo/gap?my=${myDom}&comp=${compDom}`);
        const data = await res.json();
        
        if(data.error) return alert(data.error);
        if(!data.data || data.data.length === 0) return alert("Упущенных фраз не найдено.");

        let msg = `Упущенная семантика (${data.comp}):\\n\\n`;
        data.data.forEach(item => {
            msg += `- ${item.keyword} (Трафик: ${item.volume})\\n`;
        });
        alert(msg);
    }
    
    window.addEventListener('load', addSeoButton);
    </script>
    '''

    if 'showSeoGap' not in html_content:
        html_content += js_code
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        print("✅ index.html успешно обновлен (кнопка добавлена).")
    else:
        print("ℹ️ index.html уже содержит кнопку.")
