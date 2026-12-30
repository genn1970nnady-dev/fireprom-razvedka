import os

path = "/storage/emulated/0/арена/workspace-01a1e427-ef53-7cb5-a88b-3b6feb4f686e/spywords-mvp/app.py"

with open(path, 'r', encoding='utf-8') as f:
    code = f.read()

if '@app.route(\'/api/battle\')' not in code:
    new_routes = '''
@app.route('/api/gap')
def api_gap():
    my_dom = request.args.get('my', '').strip()
    comp_dom = request.args.get('competitor', '').strip()
    if not my_dom or not comp_dom: return jsonify({"data": []})
    
    conn = db()
    try:
        my_row = conn.execute("SELECT id FROM domains WHERE domain LIKE ?", (f'%{my_dom}%',)).fetchone()
        comp_row = conn.execute("SELECT id FROM domains WHERE domain LIKE ?", (f'%{comp_dom}%',)).fetchone()
        if not my_row or not comp_row: return jsonify({"data": []})
            
        query = """
            SELECT k.phrase as keyword, s2.position as comp_position, k.wordstat_count as volume
            FROM domain_keyword_stats s2
            JOIN keywords k ON s2.keyword_id = k.id
            WHERE s2.domain_id = ? AND s2.position <= 50
            AND NOT EXISTS (
                SELECT 1 FROM domain_keyword_stats s1
                WHERE s1.keyword_id = s2.keyword_id AND s1.domain_id = ? AND s1.position <= 100
            ) ORDER BY k.wordstat_count DESC LIMIT 50
        """
        rows = conn.execute(query, (comp_row['id'], my_row['id'])).fetchall()
        return jsonify({"data": [dict(r) for r in rows]})
    finally:
        conn.close()

@app.route('/api/battle')
def api_battle():
    a_dom = request.args.get('a', '').strip()
    b_dom = request.args.get('b', '').strip()
    if not a_dom or not b_dom: return jsonify({"data": {"common": []}})

    conn = db()
    try:
        a_row = conn.execute("SELECT id FROM domains WHERE domain LIKE ?", (f'%{a_dom}%',)).fetchone()
        b_row = conn.execute("SELECT id FROM domains WHERE domain LIKE ?", (f'%{b_dom}%',)).fetchone()
        if not a_row or not b_row: return jsonify({"data": {"common": []}})
            
        query = """
            SELECT k.phrase as keyword, sa.position as pos_a, sb.position as pos_b, k.wordstat_count as volume
            FROM domain_keyword_stats sa
            JOIN domain_keyword_stats sb ON sa.keyword_id = sb.keyword_id
            JOIN keywords k ON sa.keyword_id = k.id
            WHERE sa.domain_id = ? AND sb.domain_id = ?
            ORDER BY k.wordstat_count DESC LIMIT 50
        """
        common = [dict(r) for r in conn.execute(query, (a_row['id'], b_row['id'])).fetchall()]
        return jsonify({"data": {"common": common}})
    finally:
        conn.close()
'''
    code = code.replace("if __name__ == '__main__':", new_routes + "\nif __name__ == '__main__':")
    with open(path, 'w', encoding='utf-8') as f:
        f.write(code)
    print("✅ API восстановлено в app.py")
else:
    print("ℹ️ API уже на месте.")
