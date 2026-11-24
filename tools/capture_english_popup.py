"""Render the English panel offscreen with sample text by default.

Run: python tools/capture_english_popup.py <out_dir> [--from-db DB ID]
With --from-db, reads the selected transcription and corrections read-only.
Writes english-popup.png and english-popup-8.png (to show the scroll).
"""
import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("out_dir")
parser.add_argument("--from-db", nargs=2, metavar=("DB", "ID"),
                    help="Use a saved dictation instead of the synthetic sample.")
args = parser.parse_args()
if args.from_db:
    db, tid = args.from_db
    try:
        tid = int(tid)
    except ValueError:
        parser.error("ID must be an integer")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import QRect, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.english_popup import EnglishPopup  # noqa: E402

app = QApplication.instance() or QApplication([])


def load(db, tid):
    uri = Path(db).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        con.row_factory = sqlite3.Row
        rows = [dict(r) for r in con.execute(
            "select * from english_corrections where transcription_id=? order by id", (tid,))]
        corrected = con.execute("select text from transcriptions where id=?", (tid,)).fetchone()
    return rows, (corrected[0] if corrected else "")


def shot(panel, path, w=760, h=900):
    """Panel over a busy backdrop so the translucency is judged, not assumed."""
    panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    panel.show()
    panel.move(0, 0)
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#E8E2D0"))
    g.setColorAt(1, QColor("#3B6EA5"))
    p.fillRect(QRect(0, 0, w, h), g)
    p.setPen(QColor(30, 30, 30))
    for y in range(20, h, 26):
        p.drawText(24, y, "Lorem ipsum dolor sit amet, the user keeps typing in the app behind " * 2)
    p.drawImage(w - panel.width() - 16, (h - panel.height()) // 2, panel.grab().toImage())
    p.end()
    img.save(path)
    print(path, panel.width(), panel.height(), "scroll_max=", panel.scroll.verticalScrollBar().maximum())


out = args.out_dir
os.makedirs(out, exist_ok=True)
if args.from_db:
    rows, corrected = load(db, tid)
    upgrade = next((r["upgrade"] for r in rows if r.get("upgrade")), "")
else:
    rows = [
        {"original": "Yesterday I go", "better": "Yesterday I went",
         "why": "La acción ocurrió en el pasado.", "type": "grammar"},
        {"original": "to the library for study", "better": "to the library to study",
         "why": "El infinitivo indica el propósito.", "type": "grammar"},
        {"original": "I made a break", "better": "I took a break",
         "why": "La expresión habitual es «take a break».", "type": "vocabulary"},
        {"original": "before to go home", "better": "before going home",
         "why": "Después de «before» se usa la forma en -ing.", "type": "grammar"},
    ]
    corrected = "Yesterday I went to the library to study. I took a break before going home."
    upgrade = "I studied at the library yesterday and took a short break before heading home."
panel = EnglishPopup()
panel.show_result(rows, corrected, upgrade)
shot(panel, os.path.join(out, "english-popup.png"))
more = (rows * 2)[:8]
panel.show_result(more, corrected, upgrade)
shot(panel, os.path.join(out, "english-popup-8.png"))
