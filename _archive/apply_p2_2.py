#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "razvedka").exists():
    sys.exit("Run from ~/fireprom_combine")

def patch(rel, old, new, name, count=1):
    p = ROOT / rel
    src = p.read_text(encoding="utf-8")
    if new in src and old not in src:
        print(f"[skip] {name}"); return True
    n = src.count(old)
    if n != count:
        print(f"[FAIL] {name}: expected {count}, found {n}")
        return False
    p.write_text(src.replace(old, new, count), encoding="utf-8")
    print(f"[ok]   {name}")
    return True

OK = True

# 1) make_icon.py — путь от __file__
OK &= patch("razvedka/tools/make_icon.py",
r'''base.resize((512, 512), Image.LANCZOS).save("/home/user/razvedka/mobile/icon-preview.png")''',
r'''from pathlib import Path as _P
_HERE = _P(__file__).resolve().parent
_OUT = _HERE.parent / "mobile" / "icon-preview.png"
_OUT.parent.mkdir(parents=True, exist_ok=True)
base.resize((512, 512), Image.LANCZOS).save(str(_OUT))''',
  "make_icon.py: путь от __file__")

# 2) index.html — убрать «Лимит: 12 источников»
OK &= patch("razvedka/web/index.html",
r'''<div class="ml"><span>Лимит: 12 источников</span><span>Задержка 1,5 с</span></div>''',
r'''<div class="ml"><span>Задержка 1,5 с · robots.txt соблюдается</span></div>''',
  "index.html: убран «Лимит: 12 источников»")

# 3) index.html — дефолт SEO-панели на рабочий домен (есть данные)
OK &= patch("razvedka/web/index.html",
r'''id="seo-comp" value="kmd-doors.ru"''',
r'''id="seo-comp" value="01tb.ru"''',
  "index.html: seo-comp дефолт → 01tb.ru")

# 4) server.py — тихий handle_error для BrokenPipeError/ConnectionResetError
OK &= patch("razvedka/server.py",
r'''def main():
    port = int(os.environ.get("PORT") or (sys.argv[sys.argv.index("--port") + 1] if "--port" in sys.argv else 8000))''',
r'''class _QuietHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self, request, client_address):
        import sys
        et = sys.exc_info()[1]
        if isinstance(et, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def main():
    port = int(os.environ.get("PORT") or (sys.argv[sys.argv.index("--port") + 1] if "--port" in sys.argv else 8000))''',
  "server.py: _QuietHTTPServer (handle_error)")

OK &= patch("razvedka/server.py",
r'''    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    httpd.daemon_threads = True''',
r'''    httpd = _QuietHTTPServer(("0.0.0.0", port), Handler)''',
  "server.py: использовать _QuietHTTPServer")

print()
print("RESULT:", "OK" if OK else "FAILURES")
