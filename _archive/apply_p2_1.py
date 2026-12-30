#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import subprocess, shutil, sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "razvedka").exists():
    sys.exit("Run from ~/fireprom_combine")

PATCHES = [
    # root
    "final_upgrade.py",
    # razvedka root
    "razvedka/THE_END.py", "razvedka/add_back_button.py", "razvedka/add_menu_link.py",
    "razvedka/auto_fix_all.py", "razvedka/auto_gap.py", "razvedka/check_gap.py",
    "razvedka/check_raw.py", "razvedka/create_door_db.py",
    "razvedka/fix_arena_final.py", "razvedka/fix_blank.py", "razvedka/fix_close_btn.py",
    "razvedka/fix_columns.py", "razvedka/fix_door_keywords.py",
    "razvedka/fix_door_keywords_final.py", "razvedka/fix_door_keywords_v2.py",
    "razvedka/fix_duplicates.py", "razvedka/fix_final.py", "razvedka/fix_final_table.py",
    "razvedka/fix_gap_final.py", "razvedka/fix_latest.py", "razvedka/fix_logic.py",
    "razvedka/fix_magic.py", "razvedka/fix_positions.py", "razvedka/fix_select.py",
    "razvedka/fix_seo.py", "razvedka/fix_ui_v2.py", "razvedka/fix_url.py",
    "razvedka/fix_v3.py", "razvedka/fix_wordstat.py",
    "razvedka/generate_all_competitors.py", "razvedka/generate_all_competitors_fix.py",
    "razvedka/import_sources.py", "razvedka/inject_seo.py",
    "razvedka/replace_ui.py", "razvedka/run_tests.py", "razvedka/set_my_domain.py",
]

dst_root = ROOT / "_archive" / "patches"
dst_root.mkdir(parents=True, exist_ok=True)

moved = []
for rel in PATCHES:
    src = ROOT / rel
    if not src.exists():
        print(f"[skip] {rel} (нет файла)")
        continue
    dst = dst_root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    moved.append(rel)
    print(f"[mv]   {rel} -> _archive/patches/{rel}")

# README
readme = dst_root / "README.md"
readme.write_text("""# Архив одноразовых патч-скриптов

Эти файлы — следы сессий 2026-11-16 (`f2290be`) и более ранних правок `razvedka/web`.
**Не запускать**: они содержат захардкоженные пути `/storage/emulated/0/арена/...` и
`/storage/emulated/0/приложение/...`, которых на телефоне уже нет, и перезаписывают
`index.html` / `server.py` / `seo.db` несовместимым образом.

Актуальные правки P0/P1 внесены скриптами:
- `_archive/apply_p0_v2.py`
- `_archive/apply_p0_v3.py`
- `_archive/apply_p0_v4.py`

Они идемпотентны и работают из `~/fireprom_combine/razvedka`.
""", encoding="utf-8")
print("[doc]  _archive/patches/README.md")

# electronics demo dupes
el_dst = ROOT / "_archive" / "demo_electronics"
el_dst.mkdir(parents=True, exist_ok=True)
for name in ("app_electronics.py", "seed_electronics.py", "schema_electronics.sql"):
    src = ROOT / "spywords-mvp" / name
    if src.exists():
        shutil.move(str(src), str(el_dst / name))
        print(f"[mv]   spywords-mvp/{name} -> _archive/demo_electronics/{name}")
    else:
        print(f"[skip] spywords-mvp/{name}")

# что осталось для P2-2
print("\n--- P2-2 prerequisites ---")
for rel, pat in [("razvedka/tools/make_icon.py", "home/user"),
                 ("razvedka/web/app.js", "Лимит"),
                 ("razvedka/web/index.html", "Лимит"),
                 ("razvedka/web/index.html", "kmd-doors.ru")]:
    p = ROOT / rel
    if not p.exists():
        print(f"[missing] {rel}"); continue
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    hits = [(i+1, ln) for i, ln in enumerate(lines) if pat in ln]
    if not hits:
        print(f"[no hit] {rel} :: {pat}")
    else:
        for i, ln in hits[:5]:
            print(f"{rel}:{i}: {ln.strip()[:160]}")
