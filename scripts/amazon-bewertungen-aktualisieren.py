"""Holt die öffentlichen Amazon-Sterne (Durchschnitt + Anzahl) für alle Bücher und speichert sie
in src/data/books.json (Felder amazonRating / amazonRatingCount), danach wird books.ts neu erzeugt.

Aufruf:  python scripts/amazon-bewertungen-aktualisieren.py
Hinweis: Amazon zeigt Besuchern erst Sterne, wenn die Bewertungen öffentlich freigeschaltet sind.
Bücher ohne öffentliche Bewertung bleiben unverändert.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "admin"))
import admin_server  # noqa: E402

path = ROOT / "src" / "data" / "books.json"
state = admin_server.load_state()
changed = 0
for book in state["books"]:
    asin = admin_server.rating_asin(book)
    if not asin:
        continue
    try:
        info = admin_server.parse_amazon(admin_server.fetch_amazon_html(asin))
    except Exception as error:  # noqa: BLE001
        print(f"{book['id']}: Amazon nicht erreichbar ({error})")
        continue
    rating, count = info.get("amazonRating"), info.get("amazonRatingCount")
    updated = admin_server.update_rating(book, rating, count)
    if updated is not None:
        changed += int(updated)
        print(f"{book['id']}: {rating} Sterne, {count} Bewertungen")
    else:
        print(f"{book['id']}: keine vollständigen Daten, bisheriger Stand bleibt erhalten")
path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
admin_server.render_books_ts(state)
print(f"{changed} Bücher aktualisiert.")
