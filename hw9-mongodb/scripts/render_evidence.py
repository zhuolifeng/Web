"""把 mongosh 的原始输出排版为本地页面，供 Chrome 截图。"""
from html import escape
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory

evidence = Path(__file__).resolve().parents[1] / "evidence"
chrome = which("google-chrome") or which("chromium") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
for name in ("01_seed", "02_aggregate"):
    lines = (evidence / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    with TemporaryDirectory() as folder:
        page = Path(folder) / "output.html"
        body = "\n".join(escape(line) for line in lines[1:])
        page.write_text(f"""<!doctype html><meta charset="utf-8">
<style>
body {{margin:32px;background:#101d25;color:#e2eef3;font:18px/26px Menlo,monospace}}
header {{color:#79e6bd;margin-bottom:16px}}
pre {{margin:0;font:inherit}}
</style><header>{escape(lines[0])} &nbsp; · &nbsp; mongosh</header><pre>{body}</pre>""", encoding="utf-8")
        run([chrome, "--headless", "--hide-scrollbars", "--disable-gpu",
             f"--user-data-dir={folder}/profile", f"--window-size=1000,{100 + len(lines)*26}",
             f"--screenshot={evidence / (name + '.png')}", page.as_uri()],
            check=True, capture_output=True, timeout=45)
