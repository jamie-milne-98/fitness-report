"""Write a single self-contained HTML snapshot of the report (no server needed to view it).
Run: python -m backend.export [out.html]"""
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from . import db, metrics  # noqa: E402


def build_html(days: int = 365, cloud: bool = False) -> str:
    db.init()
    fe = ROOT / "frontend"
    html = (fe / "index.html").read_text()
    data = json.dumps(metrics.build(days)).replace("</", "<\\/")
    html = html.replace('<link rel="stylesheet" href="/static/styles.css">', f"<style>\n{(fe / 'styles.css').read_text()}\n</style>")
    html = html.replace('<script src="/static/bodymap.js"></script>',
                        f"<script>window.__REPORT__ = {data};{' window.__CLOUD__ = true;' if cloud else ''}</script>\n<script>\n{(fe / 'bodymap.js').read_text()}\n</script>")
    html = html.replace('<script src="/static/vendor/chart.umd.min.js"></script>',
                        f"<script>\n{(fe / 'vendor' / 'chart.umd.min.js').read_text()}\n</script>")
    html = html.replace('<script src="/static/app.js"></script>', f"<script>\n{(fe / 'app.js').read_text()}\n</script>")
    return html


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "report.html")
    out.write_text(build_html())
    print(f"wrote {out}")
