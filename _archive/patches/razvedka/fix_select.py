import os

html_path = "/storage/emulated/0/арена/workspace-01a1e427-ef53-7cb5-a88b-3b6feb4f686e/spywords-mvp/static/index.html"

if not os.path.exists(html_path):
    html_path = "spywords-mvp/static/index.html"

with open(html_path, 'r', encoding='utf-8') as f:
    html = f.read()

# JS-скрипт, который превращает все <select> в текстовые <input> с автодополнением
fix_js = """
<script>
document.addEventListener('DOMContentLoaded', function() {
    setTimeout(() => {
        const selects = document.querySelectorAll('select');
        selects.forEach(sel => {
            if (sel.getAttribute('data-replaced')) return;
            sel.setAttribute('data-replaced', 'true');

            let input = document.createElement('input');
            input.type = 'text';
            input.className = sel.className;
            input.style = sel.style;
            input.placeholder = 'Введите или выберите...';
            input.style.padding = '10px';
            input.style.width = '100%';
            input.style.backgroundColor = '#1e1e1e';
            input.style.color = '#fff';
            input.style.border = '1px solid #ff8c00';
            input.style.borderRadius = '5px';
            input.value = sel.value;
            
            let listId = 'datalist-' + Math.random().toString(36).substr(2, 9);
            let dl = document.createElement('datalist');
            dl.id = listId;
            input.setAttribute('list', listId);
            
            Array.from(sel.options).forEach(opt => {
                if (opt.value) {
                    let o = document.createElement('option');
                    o.value = opt.value;
                    dl.appendChild(o);
                }
            });
            
            sel.style.display = 'none';
            sel.parentNode.insertBefore(input, sel.nextSibling);
            sel.parentNode.appendChild(dl);
            
            input.addEventListener('input', function() {
                sel.value = input.value;
                let event = new Event('change', { bubbles: true });
                sel.dispatchEvent(event);
            });
        });
    }, 500); 
});
</script>
"""

if 'data-replaced' not in html:
    html = html.replace('</body>', fix_js + '\n</body>')
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print("✅ Интерфейс исправлен: выпадающие списки заменены на текстовые поля с поиском!")
else:
    print("ℹ️ Исправление уже применено.")
