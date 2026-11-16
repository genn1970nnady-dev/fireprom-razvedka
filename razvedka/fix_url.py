import os
server_path = 'server.py'
with open(server_path, 'r', encoding='utf-8') as f:
    content = f.read()

old_code = """                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]"""

new_code = """                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                my_dom = my_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/')
                comp_dom = comp_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/')"""

if old_code in content:
    content = content.replace(old_code, new_code)
    with open(server_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("✅ server.py успешно обновлен!")
else:
    print("⚠️ Код уже обновлен или не найден.")
