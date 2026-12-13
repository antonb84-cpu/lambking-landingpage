#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LambKing Admin – lokales Verwaltungsprogramm für die Landingpage.

Start: Doppelklick auf ADMIN-STARTEN.bat (im Projektordner)
oder:  python admin/admin_server.py

Alles läuft nur lokal auf diesem Computer (127.0.0.1) – es werden
keine Daten an Dritte gesendet. „Veröffentlichen" schiebt die
Änderungen per Git zu GitHub; GitHub Actions baut und veröffentlicht
die Website automatisch.
"""

import datetime
import html as html_lib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
import urllib.error
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import extras  # normaler Start: python admin/admin_server.py
    import media
except ImportError:  # Import als Paket (Tests)
    from admin import extras, media

# Alle Pfade werden relativ zum Speicherort dieses Skripts bestimmt –
# das Projekt funktioniert dadurch in jedem Ordner / auf jedem Laufwerk.
ROOT = Path(__file__).resolve().parent.parent        # Projektordner
ADMIN = Path(__file__).resolve().parent              # admin/
IMAGES = ROOT / "public" / "images"
VIDEOS = ROOT / "public" / "videos"
FLYERS = ROOT / "public" / "flyers"
DATA_JSON = ROOT / "src" / "data" / "books.json"
BOOKS_TS = ROOT / "src" / "data" / "books.ts"
TEXT_DEFAULTS_JSON = ROOT / "src" / "data" / "texts.defaults.json"
ANALYTICS_LOCAL_JSON = ADMIN / "analytics.local.json"

ADMIN_VERSION = "2026-10-08-1"  # muss mit ADMIN_VERSION in index.html übereinstimmen (Test prüft das)
PORT = int(os.environ.get("LAMBKING_ADMIN_PORT", "8123"))  # nur für Tests anders
MAX_IMAGE_BYTES = 15 * 1024 * 1024    # 15 MB für Cover/Fotos
MAX_VIDEO_BYTES = 30 * 1024 * 1024    # kurze, portable MP4-Vorschau
MAX_PDF_BYTES = 60 * 1024 * 1024      # 60 MB für Buch-PDFs
MAX_IMAGE_PIXELS = 40_000_000         # Schutz vor riesigen Bildern
MAX_SAMPLE_IMAGES = 10                 # einzelne Vorschauseiten/Screenshots
MAX_FLYER_BYTES = 25 * 1024 * 1024    # 25 MB je Organisations-Flyer
MAX_SUPPORTED_ORGANIZATIONS = 20       # ausreichend erweiterbar, trotzdem begrenzt
MAX_SITE_UPLOAD_BYTES = 200 * 1024 * 1024
MAX_FLIPBOOK_PDF_BYTES = 150 * 1024 * 1024  # komplette Innen-PDF für das Blätterbuch
MAX_ANALYTICS_CONFIG_BYTES = 8 * 1024

PREVIEW_BUILD_LOCK = threading.Lock()

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

CATEGORIES = ("geschichten", "malbuecher", "komics")

IMPRESSUM_PLATZHALTER = ("[", "REPLACE_ME", "Straße und Hausnummer",
                         "PLZ und Ort", "deine@email.de")


# ─────────────────────────── Daten laden/speichern ───────────────────────────

def load_state() -> dict:
    state = json.loads(DATA_JSON.read_text(encoding="utf-8"))
    # Ergänzende Verlagsdaten sind von Kontakt- und Rechtstexten getrennt.
    ratings = json.loads(DATA_JSON.with_name("amazonRatings.json").read_text(encoding="utf-8"))
    for book in state["books"]:
        if not book.get("amazonRating") and not book.get("amazonRatingChecked"):
            book.update(ratings.get(book.get("amazon"), {}))
    copy = json.loads(DATA_JSON.with_name("shopCopy.json").read_text(encoding="utf-8"))
    for lang, saved in state["site"].get("frontendTexts", {}).items():
        replacements = copy.get(lang, {})
        for group in [saved.get("nav", {}), saved.get("app", {}), *saved.get("faq", {}).get("items", [])]:
            for key, value in group.items():
                if isinstance(value, str) and value in replacements:
                    group[key] = replacements[value]
    return state


def save_state(state: dict):
    try:
        extras.ensure_front_covers(state)  # kleine Vorderseiten der Cover (Ladezeit)
    except Exception:
        pass
    try:
        extras.backup_state_file(DATA_JSON)  # Sicherung des bisherigen Stands (rotierend)
    except Exception:
        pass  # eine fehlgeschlagene Sicherung darf das Speichern nie verhindern
    DATA_JSON.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    render_books_ts(state)


def load_analytics_config() -> dict:
    """Lädt nur lokale Zugangsdaten; das Token gelangt nie in die Seitendaten."""
    if not ANALYTICS_LOCAL_JSON.is_file():
        return {"url": "", "token": ""}
    try:
        value = json.loads(ANALYTICS_LOCAL_JSON.read_text(encoding="utf-8"))
        return {
            "url": str(value.get("url", "")).strip().rstrip("/"),
            "token": str(value.get("token", "")).strip(),
        }
    except Exception:
        return {"url": "", "token": ""}


def save_analytics_config(url: str, token: str):
    ANALYTICS_LOCAL_JSON.write_text(
        json.dumps({"url": url.rstrip("/"), "token": token}, indent=2),
        encoding="utf-8",
    )


def ts_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def sanitize_text_tree(value, depth=0):
    """Erlaubt nur die für Frontend-Texte nötigen JSON-Typen und Größen."""
    if depth > 8:
        raise ValueError("TEXTS_INVALID")
    if isinstance(value, str):
        return value[:5000]
    if isinstance(value, list):
        return [sanitize_text_tree(item, depth + 1) for item in value[:30]]
    if isinstance(value, dict):
        cleaned = {}
        for key, item in list(value.items())[:200]:
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
                raise ValueError("TEXTS_INVALID")
            cleaned[key] = sanitize_text_tree(item, depth + 1)
        return cleaned
    raise ValueError("TEXTS_INVALID")


def render_books_ts(state: dict):
    """Erzeugt src/data/books.ts komplett neu aus books.json."""
    s = state["site"]
    out = []
    out.append("// ─────────────────────────────────────────────────────────────")
    out.append("// Zentrale Konfiguration der Landingpage")
    out.append("// Diese Datei wird vom Admin-Programm automatisch erzeugt.")
    out.append("// Änderungen bitte im Admin-Programm vornehmen (ADMIN-STARTEN.bat).")
    out.append("// ─────────────────────────────────────────────────────────────")
    out.append("")
    out.append("export const SITE = {")
    out.append(f"  brand: {ts_str(s['brand'])},")
    out.append(f"  appUrl: {ts_str(s['appUrl'])},")
    out.append("  // Google-Play-Link – im Admin eintragen, sobald die App im Store ist.")
    out.append(f"  playStoreUrl: {ts_str(s.get('playStoreUrl', ''))},")
    out.append("  // App-Store-Link – der Badge bleibt grau, solange dieses Feld leer ist.")
    out.append(f"  iosStoreUrl: {ts_str(s.get('iosStoreUrl', ''))},")
    out.append(f"  paypalUrl: {ts_str(s.get('paypalUrl', ''))},")
    out.append(f"  kofiUrl: {ts_str(s.get('kofiUrl', ''))},")
    out.append(f"  contactEmail: {ts_str(s.get('contactEmail', 'hello@lambking.store'))},")
    out.append(f"  creatorPartnerEnabled: {'true' if s.get('creatorPartnerEnabled', True) else 'false'},")
    out.append(f"  showRatings: {'true' if s.get('showRatings', True) else 'false'},")
    out.append("  // Öffentliche Adresse des anonymen Zähldienstes; niemals ein geheimes Token.")
    out.append(f"  analyticsUrl: {ts_str(s.get('analyticsUrl', ''))},")
    out.append("  // Öffentliche Adresse des Kontaktformular-Dienstes (contact-worker); leer = Formular ausgeblendet.")
    out.append(f"  contactFormUrl: {ts_str(s.get('contactFormUrl', ''))},")
    out.append(f"  frontendTexts: {json.dumps(s.get('frontendTexts', {}), ensure_ascii=False)},")
    organizations = s.get('supportedOrganizations', [])[:MAX_SUPPORTED_ORGANIZATIONS]
    out.append(f"  supportedOrganizations: {json.dumps(organizations, ensure_ascii=False)},")
    out.append(f"  publicUrl: {ts_str(s.get('publicUrl', ''))},")
    out.append(f"  authorPhoto: {ts_str(s.get('authorPhoto', 'images/autor.jpg'))},")
    out.append(f"  authorName: {ts_str(s.get('authorName', ''))},")
    out.append("  // Foto-Darstellung – im Admin-Programm einstellbar.")
    out.append(f"  authorPhotoShape: '{s.get('authorPhotoShape', 'rund')}' as const,")
    out.append(f"  authorPhotoSize: '{s.get('authorPhotoSize', 'klein')}' as const,")
    out.append("  // Impressum & Datenschutz – im Admin-Programm bearbeitbar.")
    out.append(f"  impressum: {ts_str(s.get('impressum', ''))},")
    out.append(f"  datenschutz: {ts_str(s.get('datenschutz', ''))},")
    site_media = media.site_media(s)
    out.append("  // Bereiche, die auf der Seite ausgeblendet sind (im Admin: Reiter „Seitenbereiche“).")
    out.append(f"  hiddenSections: {json.dumps(site_media['hiddenSections'])} as string[],")
    out.append(f"  hero: {json.dumps(site_media['hero'])} as HeroSettings,")
    out.append(f"  kidsVideos: {json.dumps(site_media['kidsVideos'], ensure_ascii=False)} as { '{' } src: string; poster: string { '}' }[],")
    out.append(f"  freebie: {json.dumps(site_media['freebie'], ensure_ascii=False)},")
    out.append(f"  appScreens: {json.dumps(site_media['appScreens'], ensure_ascii=False)} as AppScreenDef[],")
    out.append("}")
    out.append("")
    out.append("export interface HeroSettings {")
    out.append("  textTone: 'dark' | 'light'")
    out.append("  scrim: number")
    out.append("  focusDesktop: { x: number; y: number }")
    out.append("  focusMobile: { x: number; y: number }")
    out.append("}")
    out.append("")
    out.append("export interface AppScreenDef {")
    out.append("  src: string")
    out.append("  de: { title: string; text: string }")
    out.append("  en: { title: string; text: string }")
    out.append("}")
    out.append("")
    out.append("export type Category = string")
    out.append("")
    out.append("// Kategorien – im Admin-Programm verwaltbar (Label + Farbe)")
    out.append("export interface CategoryDef {")
    out.append("  id: string")
    out.append("  labelDe: string")
    out.append("  labelEn: string")
    out.append("  typeDe: string")
    out.append("  typeEn: string")
    out.append("  color: string")
    out.append("}")
    out.append("")
    out.append("export const CATEGORIES: CategoryDef[] = [")

    default_cats = [
        {"id": "geschichten", "labelDe": "Geschichten", "labelEn": "Stories",
         "typeDe": "Kinderbuch", "typeEn": "Children's Book", "color": "#2E7D4F"},
        {"id": "malbuecher", "labelDe": "Malbücher", "labelEn": "Coloring Books",
         "typeDe": "Malbuch", "typeEn": "Coloring Book", "color": "#1B3A5C"},
        {"id": "komics", "labelDe": "Comics", "labelEn": "Comics",
         "typeDe": "Comic", "typeEn": "Comic", "color": "#B3402E"},
    ]
    for c in state.get("categories", default_cats):
        out.append("  {")
        out.append(f"    id: '{c['id']}',")
        out.append(f"    labelDe: {ts_str(c.get('labelDe', c['id']))},")
        out.append(f"    labelEn: {ts_str(c.get('labelEn', c.get('labelDe', c['id'])))},")
        out.append(f"    typeDe: {ts_str(c.get('typeDe', ''))},")
        out.append(f"    typeEn: {ts_str(c.get('typeEn', c.get('typeDe', '')))},")
        out.append(f"    color: '{c.get('color', '#1B3A5C')}',")
        out.append("  },")
    out.append("]")
    out.append("")
    out.append("export interface BookEdition {")
    out.append("  /** ISO-639-1-Sprachcode der Ausgabe, z. B. de, en, es. */")
    out.append("  language: string")
    out.append("  amazon: string")
    out.append("  title?: string")
    out.append("  series?: string")
    out.append("  age?: string")
    out.append("  detail?: string")
    out.append("  description?: string")
    out.append("  highlights?: string[]")
    out.append("  lifestyleImages?: string[]")
    out.append("  previewVideo?: string")
    out.append("  /** Optionales Cover nur für diese Sprach-Ausgabe. */")
    out.append("  cover?: string")
    out.append("  /** Kleine Vorderseite (WebP) – wird automatisch aus dem Cover erzeugt. */")
    out.append("  coverFront?: string")
    out.append("  /** true, wenn die Datei ein kompletter KDP-Umschlag ist; die Vorderseite liegt rechts. */")
    out.append("  coverSpread?: boolean")
    out.append("  /** Vorschauseiten dieser Ausgabe in festgelegter Reihenfolge. */")
    out.append("  samples?: string[]")
    out.append("}")
    out.append("")
    out.append("export interface Book {")
    out.append("  id: string")
    out.append("  /** Sprache der Buchausgabe */")
    out.append("  lang: 'de' | 'en'")
    out.append("  title: string")
    out.append("  series?: string")
    out.append("  category: Category")
    out.append("  age: string")
    out.append("  /** Altersgruppe für die Trennung im Bücherbereich: '3+', '5-8' oder '9-12' */")
    out.append("  ageGroup?: string")
    out.append("  detail: string")
    out.append("  cover: string")
    out.append("  coverFront?: string")
    out.append("  coverSpread?: boolean")
    out.append("  description: string")
    out.append("  highlights: string[]")
    out.append("  lifestyleImages?: string[]")
    out.append("  previewVideo?: string")
    out.append("  samples: string[]")
    out.append("  amazon: string")
    out.append("  /** Verfügbare Sprach-Ausgaben mit jeweils eigenem Amazon-Link. */")
    out.append("  editions: BookEdition[]")
    out.append("  /** Beim letzten Amazon-Import übernommene Kundenbewertung. */")
    out.append("  amazonRating?: number")
    out.append("  amazonRatingCount?: number")
    out.append("  amazonRatingChecked?: string")
    out.append("  /** Dieses Buch wird im Startbereich als bewegbares Vorschaubuch gezeigt. */")
    out.append("  showInHero?: boolean")
    out.append("  /** Angekündigtes Buch: „Bald erhältlich“ statt Kaufknopf, mit Vorschauseiten (Blick ins Buch). */")
    out.append("  comingSoon?: boolean")
    out.append("  /** ISO-Datum 'YYYY-MM-DD' – das „Neu\"-Badge erscheint 30 Tage. */")
    out.append("  releaseDate?: string")
    out.append("}")
    out.append("")
    out.append("const THIRTY_DAYS = 30 * 24 * 60 * 60 * 1000")
    out.append("")
    out.append("/** true, wenn das Buch vor weniger als 30 Tagen veröffentlicht wurde */")
    out.append("export function isNew(book: Book): boolean {")
    out.append("  if (!book.releaseDate) return false")
    out.append("  const released = new Date(`${book.releaseDate}T00:00:00`).getTime()")
    out.append("  const diff = Date.now() - released")
    out.append("  return diff >= 0 && diff < THIRTY_DAYS")
    out.append("}")
    out.append("")
    out.append("export const BOOKS: Book[] = [")
    # Ausgeblendete Bücher bleiben im Admin (books.json), erscheinen aber nicht auf der Seite
    for b in [x for x in state["books"] if not x.get("hidden")]:
        out.append("  {")
        out.append(f"    id: '{b['id']}',")
        out.append(f"    lang: '{b.get('lang', 'de')}',")
        out.append(f"    title: {ts_str(b['title'])},")
        if b.get("series"):
            out.append(f"    series: {ts_str(b['series'])},")
        out.append(f"    category: '{b['category']}',")
        out.append(f"    age: {ts_str(b.get('age', ''))},")
        if b.get("ageGroup") in ("3+", "5-8", "9-12"):
            out.append(f"    ageGroup: '{b['ageGroup']}',")
        out.append(f"    detail: {ts_str(b.get('detail', ''))},")
        out.append(f"    cover: '{b['cover']}',")
        if b.get("coverFront"):
            out.append(f"    coverFront: '{b['coverFront']}',")
        if b.get("coverSpread"):
            out.append("    coverSpread: true,")
        out.append(f"    description: {ts_str(b.get('description', ''))},")
        hl = b.get("highlights", [])
        if hl:
            out.append("    highlights: [" + ", ".join(ts_str(h) for h in hl) + "],")
        else:
            out.append("    highlights: [],")
        if b.get("lifestyleImages"):
            out.append("    lifestyleImages: " + json.dumps(b["lifestyleImages"], ensure_ascii=False) + ",")
        if b.get("previewVideo"):
            out.append(f"    previewVideo: {ts_str(b['previewVideo'])},")
        samples = b.get("samples", [])
        if samples:
            out.append("    samples: [" + "".join(f"\n      '{x}'," for x in samples) + "\n    ],")
        else:
            out.append("    samples: [],")
        out.append(f"    amazon: {ts_str(b.get('amazon', ''))},")
        editions = b.get("editions", [])
        if not editions and b.get("amazon"):
            editions = [{"language": b.get("lang", "de"), "amazon": b["amazon"]}]
        out.append(f"    editions: {json.dumps(editions, ensure_ascii=False)},")
        rating = b.get("amazonRating")
        if isinstance(rating, (int, float)) and not isinstance(rating, bool):
            out.append(f"    amazonRating: {float(rating):.1f},")
        if b.get("amazonRatingChecked"):
            out.append(f"    amazonRatingChecked: {json.dumps(b['amazonRatingChecked'])},")
        rating_count = b.get("amazonRatingCount")
        if isinstance(rating_count, int) and not isinstance(rating_count, bool) and rating_count >= 0:
            out.append(f"    amazonRatingCount: {rating_count},")
        if b.get("showInHero"):
            out.append("    showInHero: true,")
        if b.get("comingSoon"):
            out.append("    comingSoon: true,")
        if b.get("releaseDate"):
            out.append(f"    releaseDate: '{b['releaseDate']}',")
        out.append("  },")
    out.append("]")
    out.append("")
    out.append("export const COMING_SOON = [")
    for c in state.get("comingSoon", []):
        out.append(f"  {ts_str(c)},")
    out.append("]")
    out.append("")
    BOOKS_TS.write_text("\n".join(out), encoding="utf-8")


# ─────────────────────────── Helfer ───────────────────────────

def slugify(text: str) -> str:
    text = text.lower()
    for a, b in [("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")]:
        text = text.replace(a, b)
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:40] or "buch"


def unique_id(state: dict, base: str) -> str:
    ids = {b["id"] for b in state["books"]}
    if base not in ids:
        return base
    i = 2
    while f"{base}-{i}" in ids:
        i += 1
    return f"{base}-{i}"


def decode_html(data: bytes, charset: str = "") -> str:
    """Dekodiert Shop-Seiten ohne kaputte Umlaute.

    Amazon liefert deutsche Produkttexte je nach Antwort als UTF-8 oder
    ISO-8859-1. Ein stilles ``replace`` würde daraus Fragezeichen machen.
    """
    candidates = [charset, "utf-8", "iso-8859-1"]
    for encoding in candidates:
        if not encoding:
            continue
        try:
            return data.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", "replace")


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "de-DE,de;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Cookie": "i18n-prefs=EUR; lc-main=de_DE",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return decode_html(r.read(), r.headers.get_content_charset() or "")


def rating_asin(book):
    # Der vorhandene Import arbeitet nur mit Amazon.de. Niemals eine andere
    # Ausgabe als Ersatz verwenden oder ausgeblendete Titel aktualisieren.
    if book.get("hidden") or book.get("comingSoon"):
        return None
    match = re.fullmatch(r"https://(?:www\.)?amazon\.de/dp/([A-Z0-9]{10})/?", book.get("amazon") or "")
    return match.group(1) if match else None


def update_rating(book, rating, count):
    if not (isinstance(rating, (int, float)) and 0 < rating <= 5 and isinstance(count, int) and count > 0):
        return None
    fields = {"amazonRating": rating, "amazonRatingCount": count,
              "amazonRatingChecked": datetime.date.today().isoformat()}
    changed = any(book.get(key) != value for key, value in fields.items())
    book.update(fields)
    return changed


def fetch_amazon_html(asin: str) -> str:
    """Lädt eine Amazon-Produktseite.

    Amazon liefert einfachen Python-Anfragen gelegentlich nur eine
    "Weiter shoppen"-Zwischenseite. In diesem Fall wird das auf Windows
    ohnehin vorhandene curl als zweiter, normaler HTTP-Client verwendet.
    """
    url = f"https://www.amazon.de/dp/{asin}?th=1&psc=1"
    page = ""
    try:
        page = fetch(url)
    except Exception:
        pass
    if len(page) > 20_000 and re.search(r'id=["\']productTitle["\']', page):
        return page

    curl = shutil.which("curl") or shutil.which("curl.exe")
    if curl:
        result = subprocess.run([
            curl, "--silent", "--show-error", "--location", "--compressed",
            "--max-time", "45", url,
            "--user-agent", UA,
            "--header", "Accept-Language: de-DE,de;q=0.9",
            "--header", "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "--header", "Cookie: i18n-prefs=EUR; lc-main=de_DE",
        ], capture_output=True, timeout=50)
        if result.returncode == 0:
            page = decode_html(result.stdout)
            if len(page) > 20_000 and re.search(r'id=["\']productTitle["\']', page):
                return page
    raise RuntimeError("Amazon-Produktseite nicht verfügbar")


def clean_amazon_text(value: str, multiline: bool = False) -> str:
    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    if multiline:
        value = re.sub(r"</?(?:p|li|h[1-6])\b[^>]*>", "\n", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    value = html_lib.unescape(value).replace("\xa0", " ")
    if not multiline:
        return re.sub(r"\s+([.,;:!?])", r"\1", re.sub(r"\s+", " ", value)).strip()
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in value.splitlines()]
    result = "\n\n".join(line for line in lines if line)
    return re.sub(r"\s+([.,;:!?])", r"\1", result)


def split_amazon_description(value: str) -> tuple[str, list[str]]:
    """Trennt eine Produktbeschreibung vorsichtig in Handlung und Buchangaben.

    Amazon-Texte sind uneinheitlich. Deshalb wird ein zweifelhafter Text nicht
    als erfundene Inhaltsangabe umgedeutet; im Admin ist Nachprüfung nötig.
    """
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ0-9])|\n+", value)
    fact_re = re.compile(
        r"\b(?:\d+\s*(?:seiten|pages|páginas|pagini|ausmalbilder|bilder|illustrations?)|"
        r"din\s*a4|format|großformat|spiele|games|juegos|fragen|questions|rätsel|puzzles|"
        r"geeignet|ideal für|ages?\s*\d|ab\s*\d+\s*jahren|bibelstelle|bible passage)\b",
        re.I,
    )
    story, facts = [], []
    for sentence in sentences:
        sentence = sentence.strip(" \t\r\n•-–")
        if not sentence:
            continue
        if fact_re.search(sentence):
            if len(sentence) <= 220 and sentence not in facts:
                facts.append(sentence)
        else:
            story.append(sentence)
    return " ".join(story[:5]).strip(), facts[:5]


def first_match(source: str, patterns: list[str], flags=re.S) -> str:
    for pattern in patterns:
        match = re.search(pattern, source, flags)
        if match:
            return match.group(1)
    return ""


def parse_amazon(html: str) -> dict:
    """Buchinhalte und die aktuell auf Amazon sichtbare Kundenbewertung holen."""
    d = {}
    title = first_match(html, [
        r'<(?:span|h1)[^>]*\bid=["\']productTitle["\'][^>]*>(.*?)</(?:span|h1)>',
        r'<title[^>]*>(.*?)</title>',
    ])
    if title:
        title = clean_amazon_text(title)
        d["title"] = re.sub(r"\s*:\s*Amazon\.de.*$", "", title).strip()

    description = first_match(html, [
        r'id=["\']bookDescription_feature_div["\'][\s\S]*?<div[^>]*class=["\'][^"\']*a-expander-content[^"\']*["\'][^>]*>([\s\S]*?)<div[^>]*class=["\'][^"\']*a-expander-header',
        r'<div[^>]*\bid=["\']bookDescription_feature_div["\'][^>]*>([\s\S]*?)<div[^>]+\bid=["\']globalStoreInfoBullets_feature_div["\']',
        r'<div[^>]*\bid=["\']productDescription["\'][^>]*>(.*?)</div>',
        r'<meta[^>]*(?:name|property)=["\']description["\'][^>]*content=["\'](.*?)["\']',
        r'<meta[^>]*content=["\'](.*?)["\'][^>]*(?:name|property)=["\']description["\']',
    ])
    if description:
        description = re.sub(r"\s*Mehr lesen\s*$", "", clean_amazon_text(description, multiline=True))
        if description:
            story, facts = split_amazon_description(description)
            if story:
                d["description"] = story
            if facts:
                d["bookFacts"] = facts
            d["amazonDescription"] = description

    age = first_match(html, [
        r'book_details-customer_recommended_age[\s\S]{0,1200}?rpi-attribute-value[^>]*>[\s\S]*?<span[^>]*>(.*?)</span>',
        r'Lesealter[\s\S]{0,1200}?<span[^>]*>\s*([\d–\-+\s\xa0]+Jahre[^<]*)</span>',
    ])
    if age:
        age = clean_amazon_text(age)
        if age.lower().startswith("ab ") or re.search(r"\d\s*[–-]\s*\d", age):
            d["age"] = age
        else:
            d["age"] = "Ab " + re.sub(r"\bJahre\b", "Jahren", age)

    pages = first_match(html, [
        r'Seitenzahl der Print-Ausgabe[\s\S]{0,1200}?<span[^>]*>\s*(\d+)\s*Seiten',
        r'book_details-fiona_pages[\s\S]{0,1200}?rpi-attribute-value[^>]*>[\s\S]*?<span[^>]*>\s*(\d+)',
    ])
    if pages:
        d["detail"] = f"{pages} Seiten"

    series = first_match(html, [
        r'book_details-series[\s\S]{0,1200}?rpi-attribute-value[^>]*>[\s\S]*?<span[^>]*>(.*?)</span>',
    ])
    if series:
        d["series"] = clean_amazon_text(series)

    rating_raw = first_match(html, [
        r'id=["\']acrPopover["\'][^>]*\btitle=["\']\s*([\d,.]+)\s+von\s+5',
        r'\btitle=["\']\s*([\d,.]+)\s+von\s+5\s+Sternen',
        r'"ratingValue"\s*:\s*"?([\d,.]+)"?',
    ], flags=re.I | re.S)
    if rating_raw:
        try:
            rating = float(rating_raw.replace(",", "."))
            if 0 < rating <= 5:
                d["amazonRating"] = round(rating, 1)
        except ValueError:
            pass

    rating_count_raw = first_match(html, [
        r'id=["\']acrCustomerReviewText["\'][^>]*>(.*?)</span>',
        r'"reviewCount"\s*:\s*"?([\d.,]+)"?',
        r'"ratingCount"\s*:\s*"?([\d.,]+)"?',
    ], flags=re.I | re.S)
    if rating_count_raw:
        digits = re.sub(r"\D", "", clean_amazon_text(rating_count_raw))
        if digits:
            d["amazonRatingCount"] = int(digits)

    image_urls = []
    landing = re.search(r'<img[^>]*\bid=["\']landingImage["\'][^>]*>', html, re.I)
    if landing:
        high = first_match(landing.group(0), [r'data-old-hires=["\'](https://m\.media-amazon\.com/images/I/.*?)["\']'])
        if high:
            image_urls.append(high)
    for match in re.finditer(r'"(?:hiRes|large)":"(https://m\.media-amazon\.com/images/I/[^"]+)"', html):
        image_urls.append(match.group(1))
    cleaned_urls = []
    for url in image_urls:
        url = html_lib.unescape(url.replace("\\u0026", "&").replace("\\/", "/"))
        if url not in cleaned_urls:
            cleaned_urls.append(url)
    if cleaned_urls:
        d["cover_url"] = cleaned_urls[0]
        d["image_urls"] = cleaned_urls[1:MAX_SAMPLE_IMAGES + 1]

    haystack = f"{d.get('title', '')} {d.get('amazonDescription', '')}".lower()
    if any(term in haystack for term in ("malbuch", "ausmal", "buntstift", "coloring book", "to color", "libro para colorear", "colorear")):
        d["category"] = "malbuecher"
    elif "comic" in haystack:
        d["category"] = "komics"
    else:
        d["category"] = "geschichten"
    if d["category"] == "malbuecher" and d.get("bookFacts"):
        # Diese Angaben zeigt die Landingpage bereits einmal über der Buchliste.
        generic = re.compile(r"\b(?:70\s*(?:seiten|pages|páginas|pagini)|5\s*(?:seiten|pages|páginas|pagini)|din\s*a4|format|großformat)\b", re.I)
        d["bookFacts"] = [fact for fact in d["bookFacts"] if not generic.search(fact)]
    return d


def download_image(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"})
    with urllib.request.urlopen(req, timeout=30) as response:
        data = response.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("LIMIT")
    return data


def save_image(data: bytes, dest: Path, width: int = 760):
    """Bild wirklich validieren (PIL), Größenlimits prüfen, verkleinern."""
    from PIL import Image as PILImage
    PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    im = PILImage.open(io.BytesIO(data))
    im.verify()  # wirft bei beschädigten/gefälschten Bildern
    im = PILImage.open(io.BytesIO(data))
    if "A" in im.getbands():
        rgba = im.convert("RGBA")
        background = PILImage.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        im = background
    else:
        im = im.convert("RGB")
    if im.width > width:
        r = width / im.width
        im = im.resize((width, round(im.height * r)), PILImage.LANCZOS)
    im.save(dest, quality=90)


def extract_samples(pdf_bytes: bytes, book_id: str) -> list:
    """Rendert 4 echte PDF-Seiten (Anfang/Mitte/Ende) als Web-Bilder.
    Nutzt PyMuPDF; ohne PyMuPDF Fallback auf eingebettete Bilder (pypdf)."""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        n = doc.page_count
        picks = [max(1, int(n * f)) for f in (0.12, 0.37, 0.62, 0.87)]
        out = []
        num = 0
        for pidx in picks:
            # leere Seiten überspringen (kein Text und kein Bild)
            page = doc[min(pidx, n - 1)]
            if not page.get_text().strip() and not page.get_images():
                continue
            num += 1
            zoom = 820 / page.rect.width
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
            name = f"{book_id}-seite-{num}.jpg"
            pix.save(str(IMAGES / name), jpg_quality=86)
            out.append(f"images/{name}")
        doc.close()
        return out
    except ImportError:
        # Fallback: erste eingebettete Bilder (älteres Verhalten)
        from pypdf import PdfReader
        from PIL import Image as PILImage
        reader = PdfReader(io.BytesIO(pdf_bytes))
        n = len(reader.pages)
        picks = [max(2, int(n * f)) for f in (0.12, 0.37, 0.62, 0.87)]
        out = []
        for num, pidx in enumerate(picks, 1):
            page = reader.pages[min(pidx, n - 1)]
            if not page.images:
                continue
            img = page.images[0]
            im = PILImage.open(io.BytesIO(img.data)).convert("RGB")
            r = 820 / im.width
            im = im.resize((820, round(im.height * r)), PILImage.LANCZOS)
            name = f"{book_id}-seite-{num}.jpg"
            im.save(IMAGES / name, quality=86)
            out.append(f"images/{name}")
        return out


def git(*args, timeout=180):
    """Git im Projektordner ausführen – Authentifizierung über die
    normale GitHub-Anmeldung dieses PCs (keine Tokens im Code)."""
    return subprocess.run(["git", "-C", str(ROOT), *args],
                          capture_output=True, text=True, timeout=timeout)


def git_connection() -> tuple[bool, str]:
    """Prüft nicht nur Git, sondern die echte Verbindung dieses Projekts."""
    if not shutil.which("git"):
        return False, "Git ist auf diesem Computer nicht verfügbar."
    inside = git("rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return False, "Dieser Projektordner ist noch nicht mit GitHub verbunden."
    remote = git("remote", "get-url", "origin")
    if remote.returncode != 0 or not remote.stdout.strip():
        return False, "Für dieses Projekt ist kein GitHub-Ziel eingerichtet."
    return True, "Projekt ist mit GitHub verbunden"


def repo_slug() -> str:
    """Besitzer/Repo aus der Git-Remote ermitteln (nicht fest einprogrammiert)."""
    try:
        url = git("remote", "get-url", "origin").stdout.strip()
        m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", url)
        if m:
            return f"{m.group(1)}/{m.group(2)}"
    except Exception:
        pass
    return ""


def build_site(command="build", timeout=600):
    """Baut die lokale Website und gibt (ok, log) zurück."""
    with PREVIEW_BUILD_LOCK:
        proc = subprocess.run(
            ["cmd", "/c", "npm", "run", command],
            cwd=str(ROOT), capture_output=True, text=True, timeout=timeout,
        )
    return proc.returncode == 0, (proc.stdout + "\n" + proc.stderr).strip()[-4000:]


def precheck_media(state: dict) -> list:
    """Alle Dateien der Startseiten-Medien (Videos, Gratis-Ausmalbild, App-Screenshots) müssen vorhanden sein."""
    site_media = media.site_media(state.get("site", {}))
    missing = []
    for item in site_media["kidsVideos"]:
        missing += [x for x in (item["src"], item["poster"]) if not (ROOT / "public" / x).is_file()]
    missing += [x for x in site_media["freebie"].values() if not (ROOT / "public" / x).is_file()]
    missing += [item["src"] for item in site_media["appScreens"] if not (ROOT / "public" / item["src"]).is_file()]
    if missing:
        return [("rot", "Dateien der Startseite fehlen: " + ", ".join(sorted(set(missing))))]
    hidden = site_media["hiddenSections"]
    if hidden:
        names = [media.SECTION_LABELS[h].split(" (")[0] for h in hidden]
        return [("gelb", "Auf der Seite ausgeblendet: " + ", ".join(names))]
    return [("gruen", "Alle Bereiche der Startseite sind sichtbar")]


def precheck_flipbook(state: dict, visible: list) -> list:
    """Prüfungen rund um „Blick ins Buch" und große Bilder (Hinweise; nur fehlende Dateien blockieren)."""
    checks = []
    flipbooks = extras.load_flipbooks()
    broken = []
    whole = []
    for book_id, langs in flipbooks.items():
        if book_id.startswith("_") or not isinstance(langs, dict):
            continue  # z. B. der Hinweistext „_hinweis“ in flipbooks.json
        for lang, entry in langs.items():
            if not isinstance(entry, dict):
                continue
            d = ROOT / "public" / entry.get("dir", "")
            ext = entry.get("ext") or "jpg"
            if not (d / f"p01.{ext}").is_file() or not (d / f"p{int(entry.get('count', 0)):02d}.{ext}").is_file():
                broken.append(f"{book_id} ({lang.upper()})")
            elif int(entry.get("total") or 0) <= int(entry.get("count", 0)) and int(entry.get("count", 0)) > 8:
                whole.append(f"{book_id} ({lang.upper()})")
            if entry.get("back") and not (ROOT / "public" / entry["back"]).is_file():
                broken.append(f"{book_id} ({lang.upper()}) Rückseite")
    if broken:
        checks.append(("rot", "Blätterbuch-Dateien fehlen: " + ", ".join(broken)))
    if whole:
        checks.append(("gelb", "Die Leseprobe zeigt das ganze Buch (nicht nur einen Teil): " + ", ".join(whole)))
    featured = next((b for b in state["books"] if b.get("showInHero")), None)
    if featured is not None and featured.get("hidden"):
        checks.append(("gelb", "Das Buch für „Blick ins Buch“ ist ausgeblendet – es wird ein anderes gezeigt"))
    elif featured is not None:
        editions = [e.get("language") for e in featured.get("editions", []) if e.get("language")] or [featured.get("lang", "de")]
        have = flipbooks.get(featured["id"], {})
        missing = [l.upper() for l in editions if l not in have]
        if len(missing) == len(editions):
            checks.append(("gelb", "Blick ins Buch zeigt nur Beispielseiten – die komplette PDF fehlt noch"))
        elif missing:
            checks.append(("gelb", "Blick ins Buch: Blätterbuch fehlt in " + ", ".join(missing)))
        else:
            checks.append(("gruen", "Blick ins Buch: alle Sprachen vollständig"))
    heavy = []
    for b in visible:
        for rel in {b.get("cover", "")} | {e.get("cover", "") for e in b.get("editions", [])}:
            f = ROOT / "public" / rel if rel else None
            if f is not None and f.is_file() and f.stat().st_size > 4 * 1024 * 1024:
                heavy.append(Path(rel).name)
    if heavy:
        checks.append(("gelb", "Sehr große Bilder (langsame Seite): " + ", ".join(sorted(set(heavy)))))
    return checks


def precheck(state: dict) -> list:
    """Pre-Publish-Checkliste: (status, text) mit status = gruen/gelb/rot."""
    s = state["site"]
    checks = []
    imp = s.get("impressum", "")
    if any(p in imp for p in IMPRESSUM_PLATZHALTER) or not imp.strip():
        checks.append(("rot", "Impressum enthält noch Platzhalter"))
    else:
        checks.append(("gruen", "Impressum vollständig"))
    checks.append(("gruen" if s.get("datenschutz", "").strip() else "rot",
                   "Datenschutzerklärung vorhanden"))
    visible = [b for b in state["books"] if not b.get("hidden")]
    hidden_count = len(state["books"]) - len(visible)
    checks.append(("gruen" if visible else "gelb", "Mindestens ein Buch sichtbar" + (f" ({hidden_count} ausgeblendet)" if hidden_count else "")))
    no_cover = [b["title"] for b in visible if not (IMAGES / Path(b["cover"]).name).is_file()]
    checks.append(("rot" if no_cover else "gruen",
                   "Alle Cover vorhanden" if not no_cover else f"Cover fehlt: {', '.join(no_cover)}"))
    # „Bald erhältlich“-Bücher haben bewusst noch keinen Kauflink
    no_amazon = [b["title"] for b in visible if not b.get("comingSoon") and not (
        b.get("amazon", "").startswith("https://") or
        any(e.get("amazon", "").startswith("https://") for e in b.get("editions", []))
    )]
    checks.append(("rot" if no_amazon else "gruen",
                   "Alle Amazon-Links gültig" if not no_amazon else f"Amazon-Link fehlt: {', '.join(no_amazon)}"))
    checks.extend(precheck_flipbook(state, visible))
    checks.extend(precheck_media(state))
    git_ok, git_text = git_connection()
    checks.append(("gruen" if git_ok else "rot", git_text))
    try:
        urllib.request.urlopen("https://api.github.com", timeout=5)
        gh = True
    except Exception:
        gh = False
    checks.append(("gruen" if gh else "gelb",
                   "GitHub erreichbar" if gh else "GitHub nicht erreichbar – nur lokal speichern möglich"))
    return checks


# ─────────────────────────── Multipart-Parsing ───────────────────────────

def parse_multipart(body: bytes, boundary: str):
    """Gibt (fields: dict, files: dict[name] -> (filename, bytes)) zurück."""
    fields, files = {}, {}
    delim = ("--" + boundary).encode()
    for part in body.split(delim):
        part = part.strip(b"\r\n")
        if not part or part == b"--":
            continue
        if b"\r\n\r\n" not in part:
            continue
        head, _, data = part.partition(b"\r\n\r\n")
        head = head.decode("utf-8", "replace")
        m = re.search(r'name="([^"]+)"', head)
        if not m:
            continue
        name = m.group(1)
        mf = re.search(r'filename="([^"]*)"', head)
        if mf and mf.group(1):
            files[name] = (Path(mf.group(1)).name, data)
        else:
            fields[name] = data.decode("utf-8", "replace")
    return fields, files


# ─────────────────────────── HTTP-Server ───────────────────────────

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # Konsole ruhig halten
        pass

    # ---------- Antworten ----------
    def send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, path: Path, ctype: str, no_cache=False):
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if no_cache:
            self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        self.wfile.write(data)

    def read_body(self, limit: int) -> bytes:
        length = int(self.headers.get("Content-Length", 0))
        if length > limit:
            raise ValueError("LIMIT")
        return self.rfile.read(length)

    def local_only(self) -> bool:
        """Schreibende Anfragen nur von diesem Computer zulassen."""
        host = self.headers.get("Host", "")
        return host.startswith("localhost") or host.startswith("127.0.0.1")

    # ---------- GET ----------
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/" or path == "/index.html":
            self.send_file(ADMIN / "index.html", "text/html; charset=utf-8")
        elif path == "/api/state":
            state = load_state()
            try:
                state["textDefaults"] = json.loads(TEXT_DEFAULTS_JSON.read_text(encoding="utf-8"))
            except Exception:
                state["textDefaults"] = {"de": {}, "en": {}}
            state["adminVersion"] = ADMIN_VERSION
            state["flipbooks"] = extras.load_flipbooks()
            state["media"] = media.site_media(state.get("site", {}))
            state["heroInfo"] = media.hero_info()
            state["sectionLabels"] = media.SECTION_LABELS
            analytics_config = load_analytics_config()
            state["analyticsConfig"] = {
                "url": analytics_config.get("url", "") or state.get("site", {}).get("analyticsUrl", ""),
                "hasToken": bool(analytics_config.get("token", "")),
            }
            self.send_json(state)
        elif path == "/api/git-status":
            self.api_git_status()
        elif path == "/api/action-status":
            self.api_action_status()
        elif path == "/api/precheck":
            self.send_json({"ok": True, "checks": precheck(load_state())})
        elif path == "/api/analytics":
            self.api_analytics()
        elif path == "/api/backups":
            self.send_json({"ok": True, "backups": extras.list_backups()})
        elif path.startswith("/media/"):
            rel = path[len("/media/"):]
            f = (ROOT / "public" / rel).resolve() if re.fullmatch(r"(?:images|videos|downloads)/[A-Za-z0-9._/-]+", rel) and ".." not in rel else None
            kinds = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml", ".mp4": "video/mp4", ".pdf": "application/pdf"}
            if f is not None and f.is_file() and f.suffix.lower() in kinds and str(f).startswith(str((ROOT / "public").resolve())):
                self.send_file(f, kinds[f.suffix.lower()], no_cache=True)
            else:
                self.send_error(404)
        elif path.startswith("/flipbook-file/"):
            parts = path[len("/flipbook-file/"):].split("/")
            f = extras.flipbook_file(*parts) if len(parts) == 3 else None
            if f:
                self.send_file(f, "image/webp" if f.suffix == ".webp" else "image/jpeg", no_cache=True)
            else:
                self.send_error(404)
        elif path.startswith("/vorschau"):
            # Beim Öffnen/Neuladen der Vorschau immer frisch bauen. Dadurch
            # können gespeicherte Bücher nicht mehr in einem alten dist/ hängen.
            rel = path[len("/vorschau"):].lstrip("/") or "index.html"
            if rel.endswith("/"):
                rel += "index.html"
            dist = ROOT / "dist"
            if rel in ("index.html", "creator-partner/index.html", "datenschutz/index.html"):
                try:
                    ok, log = build_site()
                except Exception:
                    ok, log = False, "Lokale Vorschau konnte nicht gebaut werden."
                if not ok:
                    self.send_json({"ok": False, "error": "Lokale Vorschau konnte nicht aktualisiert werden.", "log": log}, 500)
                    return
            f = (dist / rel).resolve()
            if not str(f).startswith(str(dist.resolve())) or not f.is_file():
                self.send_error(404)
                return
            ct = {
                ".html": "text/html; charset=utf-8", ".js": "text/javascript",
                ".css": "text/css", ".png": "image/png", ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg", ".webp": "image/webp", ".woff2": "font/woff2",
                ".svg": "image/svg+xml",
                ".pdf": "application/pdf",
                ".txt": "text/plain; charset=utf-8", ".xml": "application/xml",
            }.get(f.suffix.lower(), "application/octet-stream")
            self.send_file(f, ct, no_cache=True)
        elif path.startswith("/images/"):
            # Nur Dateiname erlauben – kein Zugriff außerhalb von public/images
            name = Path(path[len("/images/"):]).name
            f = IMAGES / name
            if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".svg"):
                ct = {".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}.get(f.suffix.lower(), "image/jpeg")
                self.send_file(f, ct)
            else:
                self.send_error(404)
        elif path.startswith("/flyers/"):
            # Flyer liegen getrennt von Buchbildern und dürfen PDF oder Bild sein.
            name = Path(path[len("/flyers/"):]).name
            f = FLYERS / name
            content_types = {
                ".pdf": "application/pdf",
                ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".png": "image/png", ".webp": "image/webp",
            }
            if f.is_file() and f.suffix.lower() in content_types:
                self.send_file(f, content_types[f.suffix.lower()])
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    # ---------- POST ----------
    def do_POST(self):
        if not self.local_only():
            self.send_json({"ok": False, "error": "Nur lokale Anfragen erlaubt."}, 403)
            return
        path = self.path.split("?")[0]
        try:
            if path == "/api/amazon":
                self.api_amazon()
            elif path == "/api/save":
                self.api_save()
            elif path == "/api/delete":
                self.api_delete()
            elif path == "/api/move":
                self.api_move()
            elif path == "/api/visibility":
                self.api_visibility()
            elif path == "/api/reorder":
                self.api_reorder()
            elif path == "/api/flipbook":
                self.api_flipbook()
            elif path == "/api/flipbook/delete":
                self.api_flipbook_delete()
            elif path == "/api/flipbook/limit":
                self.api_flipbook_limit()
            elif path == "/api/flipbook/featured":
                self.api_flipbook_featured()
            elif path == "/api/linkcheck":
                self.api_linkcheck()
            elif path == "/api/backups/restore":
                self.api_backup_restore()
            elif path == "/api/undo-publish":
                self.api_undo_publish()
            elif path == "/api/ratings/update":
                self.api_ratings_update()
            elif path.startswith("/api/media/"):
                self.api_media(path[len("/api/media/"):])
            elif path == "/api/site":
                self.api_site()
            elif path == "/api/analytics/config":
                self.api_analytics_config()
            elif path == "/api/categories":
                self.api_categories()
            elif path == "/api/orphans":
                self.api_orphans()
            elif path == "/api/orphans/delete":
                self.api_delete_orphans()
            elif path == "/api/build":
                self.api_build()
            elif path == "/api/publish":
                self.api_publish()
            else:
                self.send_error(404)
        except ValueError as e:
            if str(e) == "LIMIT":
                self.send_json({"ok": False, "error": "Datei ist zu groß (ein Bild max. 15 MB, PDF bzw. Bildauswahl zusammen max. 60 MB)."}, 413)
            else:
                self.send_json({"ok": False, "error": "Ungültige Anfrage."}, 400)
        except Exception:
            # keine internen Dateipfade o. Ä. an den Browser geben
            self.send_json({"ok": False, "error": "Unerwarteter Fehler – bitte Konsole im schwarzen Fenster prüfen."}, 500)

    def read_json(self, limit=1 * 1024 * 1024) -> dict:
        raw = self.read_body(limit)
        try:
            return json.loads(raw.decode("utf-8"))
        except UnicodeDecodeError:
            return json.loads(raw.decode("latin-1"))

    # ---------- Anonyme Statistik ----------
    def api_analytics(self):
        config = load_analytics_config()
        url = config.get("url", "")
        token = config.get("token", "")
        if not url or not token:
            self.send_json({
                "ok": False,
                "configured": False,
                "error": "Der anonyme Zähldienst ist noch nicht eingerichtet.",
            })
            return
        try:
            request = urllib.request.Request(
                f"{url}/stats",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                    "User-Agent": "LambKing-Admin/1.0",
                },
            )
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("INVALID_STATS")
            self.send_json({"ok": True, "configured": True, **data})
        except urllib.error.HTTPError as exc:
            message = "Zugriff abgelehnt. Bitte das Statistik-Token prüfen." if exc.code in (401, 403) else "Der Zähldienst hat einen Fehler gemeldet."
            self.send_json({"ok": False, "configured": True, "error": message})
        except Exception:
            self.send_json({"ok": False, "configured": True, "error": "Der Zähldienst ist gerade nicht erreichbar."})

    def api_analytics_config(self):
        data = self.read_json(MAX_ANALYTICS_CONFIG_BYTES)
        state = load_state()
        old = load_analytics_config()
        url = str(data.get("url", "")).strip().rstrip("/")
        token = str(data.get("token", "")).strip() or old.get("token", "")
        if url and not (url.startswith("https://") or url.startswith("http://127.0.0.1:") or url.startswith("http://localhost:")):
            self.send_json({"ok": False, "error": "Die Statistik-Adresse muss mit https:// beginnen."})
            return
        if url and not token:
            self.send_json({"ok": False, "error": "Bitte das geheime Statistik-Token eingeben."})
            return
        if not url:
            token = ""
            if ANALYTICS_LOCAL_JSON.is_file():
                ANALYTICS_LOCAL_JSON.unlink()
        else:
            save_analytics_config(url, token)
        state["site"]["analyticsUrl"] = url
        save_state(state)
        self.send_json({
            "ok": True,
            "configured": bool(url and token),
            "url": url,
            "hasToken": bool(token),
        })

    # ---------- Bücher ----------
    def api_amazon(self):
        url = self.read_json().get("url", "")
        m = re.search(r"(B0[A-Z0-9]{8})", url.upper())
        if not m:
            self.send_json({"ok": False, "error": "Keine ASIN gefunden. Bitte einen Amazon-Link wie https://www.amazon.de/dp/B0XXXXXXXX einfügen."})
            return
        asin = m.group(1)
        try:
            info = parse_amazon(fetch_amazon_html(asin))
        except Exception:
            self.send_json({"ok": False, "error": "Amazon konnte die Produktseite gerade nicht freigeben. Bitte versuche es in einer Minute erneut oder fülle die Felder von Hand aus."})
            return
        image_urls = info.pop("image_urls", [])
        cover_url = info.pop("cover_url", "")
        if not info.get("title") and not info.get("description") and not cover_url:
            self.send_json({"ok": False, "error": "Auf der Amazon-Seite wurden keine Buchdaten gefunden. Bitte prüfe den Link oder versuche es später erneut."})
            return

        info["amazon"] = f"https://www.amazon.de/dp/{asin}"
        if cover_url:
            try:
                dest = IMAGES / f"cover-amazon-{asin}.jpg"
                save_image(download_image(cover_url), dest)
                info["cover"] = f"images/{dest.name}"
            except Exception:
                pass

        samples = []
        for index, image_url in enumerate(image_urls[:MAX_SAMPLE_IMAGES], 1):
            try:
                dest = IMAGES / f"sample-amazon-{asin}-{index}.jpg"
                save_image(download_image(image_url), dest, width=1200)
                samples.append(f"images/{dest.name}")
            except Exception:
                continue
        if samples:
            info["samples"] = samples

        imported = [key for key in ("title", "description", "bookFacts", "age", "detail", "series", "category", "cover", "samples", "amazonRating", "amazonRatingCount") if info.get(key) is not None]
        info["imported"] = imported
        info["missing"] = [key for key in ("title", "description", "cover") if not info.get(key)]
        info["ok"] = True
        self.send_json(info)

    def api_save(self):
        ctype = self.headers.get("Content-Type", "")
        m = re.search(r"boundary=([^;]+)", ctype)
        if not m:
            self.send_json({"ok": False, "error": "Ungültige Anfrage."}, 400)
            return
        fields, files = parse_multipart(self.read_body(MAX_SITE_UPLOAD_BYTES),
                                        m.group(1).strip('"'))

        state = load_state()
        book_id = (fields.get("id") or "").strip()
        title = (fields.get("title") or "").strip()
        if not title:
            self.send_json({"ok": False, "error": "Bitte einen Titel eingeben."})
            return

        existing = next((b for b in state["books"] if b["id"] == book_id), None)
        if existing is None:
            book_id = unique_id(state, slugify(title.split("–")[0].split(":")[0]))
            book = {"id": book_id, "samples": [], "highlights": [], "hidden": True}  # neue Bücher bleiben ausgeblendet, bis sie aktiviert werden
            state["books"].append(book)
        else:
            book = existing
        previous_rating = (book.get("amazonRating"), book.get("amazonRatingCount"))
        previous_url = book.get("amazon")
        old_cover = book.get("cover", "")
        old_samples = list(book.get("samples", []))

        category = fields.get("category", "")
        valid_ids = [c["id"] for c in state.get("categories", [])] or ["malbuecher"]
        if category not in valid_ids:
            category = valid_ids[0]
        lang = fields.get("lang", "de")
        book["lang"] = lang if lang in ("de", "en") else "de"
        if fields.get("showInHero") == "1":
            for other in state["books"]:
                if other is not book:
                    other.pop("showInHero", None)  # nur ein Buch wird in „Blick ins Buch" gezeigt
            book["showInHero"] = True
        elif fields.get("showInHero") == "0":
            book.pop("showInHero", None)
        # fehlt das Feld, bleibt die Auswahl für „Blick ins Buch" unverändert (Auswahl im Bereich „Blick ins Buch")
        visible_field = fields.get("visible")
        if visible_field == "1":
            book.pop("hidden", None)
        elif visible_field == "0":
            book["hidden"] = True
        # fehlt das Feld, bleibt der bisherige Zustand (neue Bücher: ausgeblendet)
        book["title"] = title
        book["series"] = fields.get("series", "").strip()
        book["category"] = category
        book["age"] = fields.get("age", "").strip()
        age_group = fields.get("ageGroup", "").strip()
        if age_group in ("3+", "5-8", "9-12"):
            book["ageGroup"] = age_group
        else:
            book.pop("ageGroup", None)
        book["detail"] = fields.get("detail", "").strip()
        book["description"] = fields.get("description", "").strip()
        editions_raw = fields.get("editions", "").strip()
        try:
            submitted_editions = json.loads(editions_raw) if editions_raw else []
        except json.JSONDecodeError:
            self.send_json({"ok": False, "error": "Die Sprach-Ausgaben konnten nicht gelesen werden."})
            return
        if not isinstance(submitted_editions, list):
            self.send_json({"ok": False, "error": "Die Sprach-Ausgaben sind ungültig."})
            return
        editions = []
        used_languages = set()
        for edition in submitted_editions[:30]:
            if not isinstance(edition, dict):
                continue
            language = str(edition.get("language", "")).strip().lower()
            amazon = str(edition.get("amazon", "")).strip()
            if not language and not amazon:
                continue
            if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z]{2})?", language):
                self.send_json({"ok": False, "error": f"Ungültiger Sprachcode: {language or '(leer)'}."})
                return
            if language in used_languages:
                self.send_json({"ok": False, "error": f"Die Sprache {language.upper()} wurde doppelt eingetragen."})
                return
            if amazon and not amazon.startswith("https://"):
                self.send_json({"ok": False, "error": f"Der Amazon-Link für {language.upper()} muss mit https:// beginnen."})
                return
            used_languages.add(language)
            cleaned_edition = {"language": language, "amazon": amazon}
            for key, limit in (("title", 300), ("series", 300), ("age", 100), ("detail", 150), ("description", 5000)):
                value = str(edition.get(key, "")).strip()[:limit]
                if value:
                    cleaned_edition[key] = value
            highlights = edition.get("highlights", [])
            if isinstance(highlights, str):
                highlights = highlights.splitlines()
            if isinstance(highlights, list):
                cleaned_highlights = [str(item).strip()[:300] for item in highlights[:20] if str(item).strip()]
                if cleaned_highlights:
                    cleaned_edition["highlights"] = cleaned_highlights
            samples = edition.get("samples", [])
            if isinstance(samples, str):
                samples = samples.splitlines()
            if isinstance(samples, list):
                cleaned_samples = [str(item).strip().replace("\\", "/") for item in samples[:10] if str(item).strip()]
                if any(not re.fullmatch(r"images/[A-Za-z0-9._/-]+", item) or ".." in item for item in cleaned_samples):
                    self.send_json({"ok": False, "error": f"Ein Vorschauseitenpfad für {language.upper()} ist ungültig."})
                    return
                if cleaned_samples:
                    cleaned_edition["samples"] = cleaned_samples
            cover = str(edition.get("cover", "")).strip().replace("\\", "/")
            if cover:
                if not re.fullmatch(r"images/[A-Za-z0-9._/-]+", cover) or ".." in cover:
                    self.send_json({"ok": False, "error": f"Der Coverpfad für {language.upper()} ist ungültig."})
                    return
                cleaned_edition["cover"] = cover
                if edition.get("coverSpread"):
                    cleaned_edition["coverSpread"] = True
            for media_key in ("lifestyleImages",):
                media = edition.get(media_key, [])
                if isinstance(media, list):
                    clean_media = [str(item).strip().replace("\\", "/") for item in media[:3] if str(item).strip()]
                    if any(not re.fullmatch(r"images/[A-Za-z0-9._/-]+", item) or ".." in item for item in clean_media):
                        self.send_json({"ok": False, "error": f"Ein Buchfotopfad für {language.upper()} ist ungültig."})
                        return
                    if clean_media:
                        cleaned_edition[media_key] = clean_media
            video_path = str(edition.get("previewVideo", "")).strip().replace("\\", "/")
            if video_path:
                if not re.fullmatch(r"videos/[A-Za-z0-9._/-]+\.mp4", video_path) or ".." in video_path:
                    self.send_json({"ok": False, "error": f"Der Videopfad für {language.upper()} ist ungültig."})
                    return
                cleaned_edition["previewVideo"] = video_path
            editions.append(cleaned_edition)
        legacy_amazon = fields.get("amazon", "").strip()
        if not editions and legacy_amazon:
            if not legacy_amazon.startswith("https://"):
                self.send_json({"ok": False, "error": "Der Amazon-Link muss mit https:// beginnen."})
                return
            editions = [{"language": book["lang"], "amazon": legacy_amazon}]
        book["editions"] = editions
        matching_edition = next((e for e in editions if e["language"] == book["lang"]), None)
        book["amazon"] = (matching_edition or (editions[0] if editions else {"amazon": ""}))["amazon"]
        rating_raw = fields.get("amazonRating", "").strip()
        if rating_raw:
            try:
                rating = float(rating_raw.replace(",", "."))
            except ValueError:
                self.send_json({"ok": False, "error": "Die Amazon-Bewertung ist ungültig."})
                return
            if not 0 < rating <= 5:
                self.send_json({"ok": False, "error": "Die Amazon-Bewertung muss zwischen 1 und 5 liegen."})
                return
            book["amazonRating"] = round(rating, 1)
        else:
            book.pop("amazonRating", None)
        rating_count_raw = fields.get("amazonRatingCount", "").strip()
        if rating_count_raw:
            try:
                rating_count = int(rating_count_raw)
            except ValueError:
                self.send_json({"ok": False, "error": "Die Amazon-Bewertungsanzahl ist ungültig."})
                return
            if rating_count < 0:
                self.send_json({"ok": False, "error": "Die Amazon-Bewertungsanzahl darf nicht negativ sein."})
                return
            book["amazonRatingCount"] = rating_count
        else:
            book.pop("amazonRatingCount", None)
        current_rating = (book.get("amazonRating"), book.get("amazonRatingCount"))
        if current_rating != previous_rating and all(current_rating):
            book["amazonRatingChecked"] = datetime.date.today().isoformat()
        elif not all(current_rating) or previous_url != book.get("amazon"):
            book["amazonRatingChecked"] = "removed" if previous_rating[0] or book.get("amazonRatingChecked") else ""
        book["highlights"] = [h.strip() for h in fields.get("highlights", "").split("\n") if h.strip()]
        if fields.get("isNew") == "1":
            book["releaseDate"] = datetime.date.today().isoformat()
        else:
            book["releaseDate"] = fields.get("releaseDate", "").strip()

        # Cover: hochgeladene Datei hat Vorrang, sonst Amazon-Cover, sonst
        # ausdrücklich entfernen oder altes behalten.
        if "cover" in files:
            fname, data = files["cover"]
            if len(data) > MAX_IMAGE_BYTES:
                self.send_json({"ok": False, "error": "Das Cover ist größer als 15 MB."})
                return
            try:
                dest = IMAGES / f"cover-{book_id}.jpg"
                save_image(data, dest)
            except Exception:
                self.send_json({"ok": False, "error": "Das Cover konnte nicht gelesen werden – bitte ein gültiges Bild (JPG/PNG) hochladen."})
                return
            book["cover"] = f"images/cover-{book_id}.jpg"
            book.pop("coverSpread", None)
        elif fields.get("amazonCover", "").strip():
            src = IMAGES / Path(fields["amazonCover"].strip()).name
            if src.is_file():
                dest = IMAGES / f"cover-{book_id}.jpg"
                if src.resolve() != dest.resolve():
                    dest.write_bytes(src.read_bytes())
                    src.unlink()
                book["cover"] = f"images/cover-{book_id}.jpg"
                book.pop("coverSpread", None)
        elif fields.get("removeCover") == "1":
            book["cover"] = ""
            book.pop("coverSpread", None)
        book.setdefault("cover", "")

        # Lifestyle-Fotos und optionales Durchblätter-Video gehören zum Buch.
        # Ohne neue Auswahl bleiben die vorhandenen Medien erhalten.
        lifestyle_files = sorted((name, file_data) for name, file_data in files.items() if name.startswith("lifestyle_"))
        if len(lifestyle_files) > 3:
            self.send_json({"ok": False, "error": "Bitte höchstens drei Buchfotos auswählen."})
            return
        if lifestyle_files:
            lifestyle_dir = IMAGES / "lifestyle"
            lifestyle_dir.mkdir(parents=True, exist_ok=True)
            new_photos = []
            try:
                from PIL import Image as PILImage
                for index, (_, (filename, data)) in enumerate(lifestyle_files, 1):
                    if len(data) > MAX_IMAGE_BYTES:
                        raise ValueError("Bild zu groß")
                    with PILImage.open(io.BytesIO(data)) as photo:
                        if photo.width > photo.height:
                            raise ValueError("Buchfoto muss im Hochformat sein. Bitte kein Breitbild hochladen.")
                    dest = lifestyle_dir / f"{book_id}-{index}.jpg"
                    save_image(data, dest, width=1400)
                    new_photos.append(f"images/lifestyle/{dest.name}")
            except ValueError as exc:
                self.send_json({"ok": False, "error": str(exc)})
                return
            except Exception:
                self.send_json({"ok": False, "error": "Ein Buchfoto konnte nicht gelesen werden. Bitte JPG oder PNG bis 15 MB verwenden."})
                return
            book["lifestyleImages"] = new_photos
        elif fields.get("removeLifestyle") == "1":
            book.pop("lifestyleImages", None)

        if "previewVideo" in files:
            filename, data = files["previewVideo"]
            if not filename.lower().endswith(".mp4") or len(data) > MAX_VIDEO_BYTES or len(data) < 12 or data[4:8] != b"ftyp":
                self.send_json({"ok": False, "error": "Bitte ein gültiges MP4-Video bis 30 MB hochladen."})
                return
            VIDEOS.mkdir(parents=True, exist_ok=True)
            dest = VIDEOS / f"preview-{book_id}.mp4"
            dest.write_bytes(data)
            book["previewVideo"] = f"videos/{dest.name}"
        elif fields.get("removeVideo") == "1":
            book.pop("previewVideo", None)

        # PDF oder einzelne Bilder/Screenshots → Vorschauseiten
        sample_files = sorted(
            ((name, file_data) for name, file_data in files.items() if name.startswith("sample_")),
            key=lambda item: int(item[0].split("_", 1)[1]) if item[0].split("_", 1)[1].isdigit() else 999,
        )
        try:
            requested_samples = json.loads(fields.get("keepSamples", "[]"))
        except json.JSONDecodeError:
            requested_samples = []
        allowed_old_samples = set(old_samples)
        kept_samples = [
            item for item in requested_samples
            if isinstance(item, str)
            and item in allowed_old_samples
            and (IMAGES / Path(item).name).is_file()
        ][:MAX_SAMPLE_IMAGES]

        if len(kept_samples) + len(sample_files) > MAX_SAMPLE_IMAGES:
            self.send_json({"ok": False, "error": f"Bitte insgesamt höchstens {MAX_SAMPLE_IMAGES} Vorschauseiten verwenden."})
            return
        if sum(len(file_data[1]) for _, file_data in sample_files) > MAX_PDF_BYTES:
            self.send_json({"ok": False, "error": "Die ausgewählten Bilder sind zusammen größer als 60 MB."})
            return

        sample_order = []
        if fields.get("sampleOrder", "").strip():
            try:
                sample_order = json.loads(fields["sampleOrder"])
            except json.JSONDecodeError:
                self.send_json({"ok": False, "error": "Die Reihenfolge der Vorschauseiten konnte nicht gelesen werden."})
                return
            if not isinstance(sample_order, list) or len(sample_order) > MAX_SAMPLE_IMAGES:
                self.send_json({"ok": False, "error": f"Bitte insgesamt höchstens {MAX_SAMPLE_IMAGES} Vorschauseiten verwenden."})
                return

        if sample_order:
            local_files = {
                int(name.split("_", 1)[1]): file_data
                for name, file_data in sample_files
                if name.split("_", 1)[1].isdigit()
            }
            ordered_samples = []
            used_names = set()
            try:
                for item in sample_order:
                    if not isinstance(item, dict):
                        raise ValueError("ORDER")
                    kind = item.get("kind")
                    if kind == "existing":
                        src_value = str(item.get("src", ""))
                        if src_value not in kept_samples or src_value in ordered_samples:
                            raise ValueError("ORDER")
                        ordered_samples.append(src_value)
                        used_names.add(Path(src_value).name)
                        continue

                    index = 1
                    while f"{book_id}-seite-{index}.jpg" in used_names:
                        index += 1
                    dest = IMAGES / f"{book_id}-seite-{index}.jpg"

                    if kind == "local":
                        upload_index = item.get("index")
                        if not isinstance(upload_index, int) or upload_index not in local_files:
                            raise ValueError("ORDER")
                        _, data = local_files[upload_index]
                        if len(data) > MAX_IMAGE_BYTES:
                            raise ValueError("IMAGE_LIMIT")
                        save_image(data, dest, width=1200)
                    elif kind == "amazon":
                        src = IMAGES / Path(str(item.get("src", ""))).name
                        if not src.is_file() or not src.name.startswith("sample-amazon-"):
                            raise ValueError("ORDER")
                        dest.write_bytes(src.read_bytes())
                        src.unlink()
                    else:
                        raise ValueError("ORDER")

                    ordered_samples.append(f"images/{dest.name}")
                    used_names.add(dest.name)
            except ValueError as exc:
                if str(exc) == "IMAGE_LIMIT":
                    self.send_json({"ok": False, "error": "Ein Vorschaubild ist größer als 15 MB."})
                elif str(exc) == "ORDER":
                    self.send_json({"ok": False, "error": "Die Reihenfolge der Vorschauseiten ist ungültig. Bitte die Buchbearbeitung neu öffnen."})
                else:
                    self.send_json({"ok": False, "error": "Ein Vorschaubild konnte nicht gelesen werden."})
                return
            except Exception:
                self.send_json({"ok": False, "error": "Ein Vorschaubild konnte nicht gelesen werden – bitte JPG, PNG oder WebP verwenden."})
                return
            book["samples"] = ordered_samples
        elif sample_files:
            samples = list(kept_samples)
            used_names = {Path(item).name for item in samples}
            try:
                for _, (_, data) in sample_files:
                    if len(data) > MAX_IMAGE_BYTES:
                        raise ValueError("IMAGE_LIMIT")
                    index = 1
                    while f"{book_id}-seite-{index}.jpg" in used_names:
                        index += 1
                    dest = IMAGES / f"{book_id}-seite-{index}.jpg"
                    save_image(data, dest, width=1200)
                    samples.append(f"images/{dest.name}")
                    used_names.add(dest.name)
            except ValueError as exc:
                if str(exc) == "IMAGE_LIMIT":
                    self.send_json({"ok": False, "error": "Ein Vorschaubild ist größer als 15 MB."})
                else:
                    self.send_json({"ok": False, "error": "Ein Vorschaubild konnte nicht gelesen werden – bitte JPG, PNG oder WebP verwenden."})
                return
            except Exception:
                self.send_json({"ok": False, "error": "Ein Vorschaubild konnte nicht gelesen werden – bitte JPG, PNG oder WebP verwenden."})
                return
            book["samples"] = samples
        elif "pdf" in files:
            fname, data = files["pdf"]
            if len(data) > MAX_PDF_BYTES:
                self.send_json({"ok": False, "error": "Die PDF ist größer als 60 MB."})
                return
            if not data.startswith(b"%PDF"):
                self.send_json({"ok": False, "error": "Das ist keine gültige PDF-Datei."})
                return
            try:
                samples = extract_samples(data, book_id)
                if samples:
                    book["samples"] = samples
            except Exception:
                self.send_json({"ok": False, "error": "Die PDF konnte nicht verarbeitet werden."})
                return
        elif fields.get("amazonSamples", "").strip():
            try:
                amazon_samples = json.loads(fields["amazonSamples"])
            except json.JSONDecodeError:
                amazon_samples = []
            if len(kept_samples) + len(amazon_samples) > MAX_SAMPLE_IMAGES:
                self.send_json({"ok": False, "error": f"Bitte insgesamt höchstens {MAX_SAMPLE_IMAGES} Vorschauseiten verwenden."})
                return
            samples = list(kept_samples)
            used_names = {Path(item).name for item in samples}
            for item in amazon_samples[:MAX_SAMPLE_IMAGES - len(samples)]:
                src = IMAGES / Path(str(item)).name
                if not src.is_file() or not src.name.startswith("sample-amazon-"):
                    continue
                index = 1
                while f"{book_id}-seite-{index}.jpg" in used_names:
                    index += 1
                dest = IMAGES / f"{book_id}-seite-{index}.jpg"
                if src.resolve() != dest.resolve():
                    dest.write_bytes(src.read_bytes())
                    src.unlink()
                samples.append(f"images/{dest.name}")
                used_names.add(dest.name)
            if samples:
                book["samples"] = samples
        elif "keepSamples" in fields:
            book["samples"] = kept_samples

        # Erst nach erfolgreicher Verarbeitung alte, jetzt nicht mehr verwendete
        # Dateien entfernen. So lassen sich Cover und einzelne Seiten sicher
        # löschen oder ersetzen, ohne bei einem Fehler Daten zu verlieren.
        new_media = {book.get("cover", ""), *book.get("samples", [])}
        for item in {old_cover, *old_samples} - new_media:
            name = Path(item).name
            managed = name == f"cover-{book_id}.jpg" or name.startswith(f"{book_id}-seite-")
            target = IMAGES / name
            if managed and name and target.is_file():
                target.unlink()

        save_state(state)
        self.send_json({"ok": True, "book": book})

    def api_delete(self):
        book_id = self.read_json().get("id", "")
        state = load_state()
        book = next((b for b in state["books"] if b["id"] == book_id), None)
        if book is None:
            self.send_json({"ok": False, "error": "Buch nicht gefunden."})
            return
        # Nur Dateien löschen, die eindeutig zu diesem Buch gehören
        removed = []
        for f in IMAGES.glob(f"cover-{book_id}.jpg"):
            f.unlink()
            removed.append(f.name)
        for f in IMAGES.glob(f"{book_id}-seite-*.jpg"):
            f.unlink()
            removed.append(f.name)
        state["books"] = [b for b in state["books"] if b["id"] != book_id]
        save_state(state)
        self.send_json({"ok": True, "removedFiles": removed})

    # ---------- Reihenfolge, Blätterbuch, Link-Prüfung, Sicherungen ----------
    def api_reorder(self):
        """Neue Reihenfolge der Bücher einer Sprache (per Ziehen in der Liste)."""
        ids = self.read_json().get("ids", [])
        state = load_state()
        books = state["books"]
        if not isinstance(ids, list) or len(set(ids)) != len(ids):
            self.send_json({"ok": False, "error": "Ungültige Reihenfolge."})
            return
        by_id = {b["id"]: b for b in books}
        if any(i not in by_id for i in ids):
            self.send_json({"ok": False, "error": "Ein Buch wurde nicht gefunden."})
            return
        positions = [i for i, b in enumerate(books) if b["id"] in set(ids)]
        for position, book_id in zip(positions, ids):
            books[position] = by_id[book_id]
        save_state(state)
        self.send_json({"ok": True})

    def api_flipbook(self):
        """Blätterbuch einer Sprache anlegen/ersetzen: komplette Innen-PDF, Rückseite und Titelseite."""
        ctype = self.headers.get("Content-Type", "")
        m = re.search(r"boundary=([^;]+)", ctype)
        if not m:
            self.send_json({"ok": False, "error": "Ungültige Anfrage."}, 400)
            return
        fields, files = parse_multipart(self.read_body(MAX_SITE_UPLOAD_BYTES), m.group(1).strip('"'))
        book_id = (fields.get("id") or "").strip()
        lang = (fields.get("lang") or "").strip().lower()
        state = load_state()
        book = next((b for b in state["books"] if b["id"] == book_id), None)
        if book is None:
            self.send_json({"ok": False, "error": "Buch nicht gefunden."})
            return
        pdf = files["pdf"][1] if "pdf" in files else None
        back = files["back"][1] if "back" in files else None
        cover = files["cover"][1] if "cover" in files else None
        limit_text = (fields.get("limit") or "").strip()
        limit = int(limit_text) if limit_text.isdigit() else None
        if not (pdf or back or cover):
            self.send_json({"ok": False, "error": "Bitte eine Datei auswählen."})
            return
        if pdf and len(pdf) > MAX_FLIPBOOK_PDF_BYTES:
            self.send_json({"ok": False, "error": "Die PDF-Datei ist größer als 150 MB."})
            return
        if (back and len(back) > MAX_IMAGE_BYTES) or (cover and len(cover) > MAX_IMAGE_BYTES):
            self.send_json({"ok": False, "error": "Ein Bild ist größer als 15 MB."})
            return
        try:
            if pdf or back:
                extras.set_flipbook(book_id, lang, pdf, back, limit)
            if cover:
                self.save_edition_cover(state, book, lang, cover)
        except extras.AdminError as exc:
            self.send_json({"ok": False, "error": str(exc)})
            return
        self.send_json({"ok": True, "flipbooks": extras.load_flipbooks(), "books": load_state()["books"]})

    def save_edition_cover(self, state: dict, book: dict, lang: str, data: bytes):
        """Titelseite einer Sprach-Ausgabe speichern (Einzelseite oder kompletter Umschlag)."""
        if not extras.LANG_RE.fullmatch(lang or ""):
            raise extras.AdminError("Ungültiger Sprachcode.")
        from PIL import Image as PILImage
        try:
            with PILImage.open(io.BytesIO(data)) as probe:
                spread = probe.width > probe.height * 1.2
            name = f"cover-{book['id']}-{lang}{'-spread' if spread else ''}.jpg"
            save_image(data, IMAGES / name, width=2200 if spread else 760)
        except Exception as exc:
            raise extras.AdminError("Die Titelseite konnte nicht gelesen werden – bitte ein gültiges Bild (JPG/PNG) hochladen.") from exc
        edition = next((e for e in book.setdefault("editions", []) if e.get("language") == lang), None)
        if edition is None:
            edition = {"language": lang, "amazon": ""}
            book["editions"].append(edition)
        edition["cover"] = f"images/{name}"
        if spread:
            edition["coverSpread"] = True
        else:
            edition.pop("coverSpread", None)
        if lang == book.get("lang", "de"):  # Hauptsprache: gilt auch als Cover des Buches
            book["cover"] = edition["cover"]
            if spread:
                book["coverSpread"] = True
            else:
                book.pop("coverSpread", None)
        save_state(state)

    def api_flipbook_delete(self):
        d = self.read_json()
        book_id, lang, part = str(d.get("id", "")), str(d.get("lang", "")), d.get("part", "all")
        try:
            if part == "back":
                extras.remove_flipbook_back(book_id, lang)
            else:
                extras.remove_flipbook(book_id, lang)
        except extras.AdminError as exc:
            self.send_json({"ok": False, "error": str(exc)})
            return
        self.send_json({"ok": True, "flipbooks": extras.load_flipbooks()})

    def api_flipbook_limit(self):
        """Leseprobe auf weniger Seiten verkleinern."""
        d = self.read_json()
        try:
            extras.shrink_flipbook(str(d.get("id", "")), str(d.get("lang", "")), d.get("limit"))
        except extras.AdminError as exc:
            self.send_json({"ok": False, "error": str(exc)})
            return
        self.send_json({"ok": True, "flipbooks": extras.load_flipbooks()})

    def api_flipbook_featured(self):
        """Wählt das Buch für „Blick ins Buch" (leer = automatisch das neueste mit Blätterbuch)."""
        book_id = str(self.read_json().get("id", ""))
        state = load_state()
        if book_id and not any(b["id"] == book_id for b in state["books"]):
            self.send_json({"ok": False, "error": "Buch nicht gefunden."})
            return
        for book in state["books"]:
            if book["id"] == book_id:
                book["showInHero"] = True
            else:
                book.pop("showInHero", None)
        save_state(state)
        self.send_json({"ok": True})

    def api_linkcheck(self):
        results = extras.check_links(extras.collect_links(load_state()))
        self.send_json({"ok": True, "results": results})

    def api_backup_restore(self):
        name = str(self.read_json().get("name", ""))
        path = extras.backup_file(name)
        if path is None:
            self.send_json({"ok": False, "error": "Diese Sicherung gibt es nicht."})
            return
        try:
            restored = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(restored.get("books"), list) or not isinstance(restored.get("site"), dict):
                raise ValueError("unvollständig")
        except Exception:
            self.send_json({"ok": False, "error": "Diese Sicherung ist beschädigt und wurde nicht eingespielt."})
            return
        save_state(restored)  # sichert vorher den aktuellen Stand und erzeugt books.ts neu
        self.send_json({"ok": True})

    def api_undo_publish(self):
        """Letzte Veröffentlichung zurücknehmen (neuer Gegen-Commit, nichts wird gelöscht)."""
        connected, error = git_connection()
        if not connected:
            self.send_json({"ok": False, "error": error})
            return
        if git("fetch", "-q", "origin", timeout=60).returncode != 0:
            self.send_json({"ok": False, "error": "GitHub konnte nicht erreicht werden. Es wurde nichts verändert."})
            return
        if git("status", "--porcelain").stdout.strip():
            self.send_json({"ok": False, "error": "Es gibt noch Änderungen, die nicht veröffentlicht sind. Bitte zuerst veröffentlichen oder verwerfen."})
            return
        head = git("rev-parse", "HEAD").stdout.strip()
        remote = git("rev-parse", "origin/main").stdout.strip()
        subject = git("log", "-1", "--format=%s").stdout.strip()
        if head != remote:
            self.send_json({"ok": False, "error": "Dieser Computer und GitHub sind nicht auf demselben Stand. Es wurde nichts verändert."})
            return
        if not subject.startswith("LambKing Inhalte aktualisiert"):
            self.send_json({"ok": False, "error": "Die letzte Veröffentlichung stammt nicht aus dem Admin und wird deshalb nicht automatisch zurückgenommen."})
            return
        reverted = git("-c", "user.name=Anton Bernt", "-c", "user.email=antonb84@gmail.com", "revert", "--no-edit", "HEAD")
        if reverted.returncode != 0:
            git("revert", "--abort")
            self.send_json({"ok": False, "error": "Das Zurücknehmen war nicht möglich. Es wurde nichts verändert."})
            return
        try:
            render_books_ts(load_state())
        except Exception:
            pass
        pushed = git("push", "origin", "main", timeout=180)
        if pushed.returncode != 0:
            self.send_json({"ok": False, "error": "Zurückgenommen, aber die Übertragung zu GitHub ist fehlgeschlagen. Bitte „Änderungen zur Live-Seite senden“ drücken."})
            return
        self.send_json({"ok": True, "message": "Die letzte Veröffentlichung wurde zurückgenommen. GitHub aktualisiert die Live-Seite jetzt automatisch."})

    def api_media(self, action: str):
        """Seitenbereiche, Titelbild, Kinder-Videos, Gratis-Ausmalbild und App-Screenshots."""
        ctype = self.headers.get("Content-Type", "")
        fields, files = {}, {}
        if ctype.startswith("multipart/"):
            m = re.search(r"boundary=([^;]+)", ctype)
            if not m:
                self.send_json({"ok": False, "error": "Ungültige Anfrage."}, 400)
                return
            fields, files = parse_multipart(self.read_body(MAX_SITE_UPLOAD_BYTES), m.group(1).strip('"'))
        else:
            fields = self.read_json()
        state = load_state()

        def data(name):
            return files[name][1] if name in files else None

        def index():
            try:
                return int(fields.get("index", -1))
            except (TypeError, ValueError):
                return -1

        try:
            if action == "sections":
                raw = fields.get("hidden", [])
                if isinstance(raw, str):
                    raw = json.loads(raw or "[]")
                media.set_hidden_sections(state, raw)
            elif action == "hero-settings":
                media.set_hero_settings(state, fields)
            elif action == "hero":
                if data("image") is None:
                    raise extras.AdminError("Bitte ein Bild auswählen.")
                media.save_hero_image(data("image"))
            elif action == "kids/add":
                if data("video") is None or data("poster") is None:
                    raise extras.AdminError("Bitte ein MP4-Video und ein Standbild auswählen.")
                media.kids_add(state, data("video"), data("poster"), fields.get("title", "") or Path(files["video"][0]).stem)
            elif action == "kids/delete":
                media.kids_remove(state, index())
            elif action == "kids/move":
                media.move_item(state, "kidsVideos", index(), int(fields.get("dir", 0)))
            elif action == "freebie":
                if data("pdf") is None:
                    raise extras.AdminError("Bitte eine PDF-Datei auswählen.")
                media.freebie_set(state, data("pdf"), files["pdf"][0])
            elif action == "appscreens/add":
                if data("image") is None:
                    raise extras.AdminError("Bitte ein Bild auswählen.")
                captions = {"de": {"title": fields.get("titleDe", ""), "text": fields.get("textDe", "")},
                            "en": {"title": fields.get("titleEn", ""), "text": fields.get("textEn", "")}}
                media.appscreen_add(state, data("image"), captions, fields.get("titleDe", "") or Path(files["image"][0]).stem)
            elif action == "appscreens/update":
                captions = {"de": {"title": fields.get("titleDe", ""), "text": fields.get("textDe", "")},
                            "en": {"title": fields.get("titleEn", ""), "text": fields.get("textEn", "")}}
                media.appscreen_update(state, index(), captions)
            elif action == "appscreens/delete":
                media.appscreen_remove(state, index())
            elif action == "appscreens/move":
                media.move_item(state, "appScreens", index(), int(fields.get("dir", 0)))
            else:
                self.send_error(404)
                return
        except extras.AdminError as exc:
            self.send_json({"ok": False, "error": str(exc)})
            return
        save_state(state)
        self.send_json({"ok": True, "media": media.site_media(load_state()["site"])})

    def api_ratings_update(self):
        """Holt die öffentlichen Amazon-Sterne aller Bücher (wie scripts/amazon-bewertungen-aktualisieren.py)."""
        state = load_state()
        report, changed = [], 0
        for book in state["books"]:
            asin = rating_asin(book)
            if not asin:
                continue
            title = book.get("title", book["id"])[:60]
            try:
                info = parse_amazon(fetch_amazon_html(asin))
            except Exception:
                report.append({"book": title, "status": "unsure", "text": "Amazon nicht erreichbar. Bisheriger Stand bleibt erhalten."})
                continue
            rating, count = info.get("amazonRating"), info.get("amazonRatingCount")
            updated = update_rating(book, rating, count)
            if updated is not None:
                changed += int(updated)
                report.append({"book": title, "status": "ok", "text": f"{rating} Sterne, {count} Bewertungen"})
            else:
                report.append({"book": title, "status": "unsure", "text": "Keine vollständigen Bewertungsdaten gefunden. Bisheriger Stand bleibt erhalten."})
        if changed:
            save_state(state)
        self.send_json({"ok": True, "changed": changed, "report": report})

    def api_visibility(self):
        """Blendet ein Buch auf der Landingpage ein oder aus (bleibt im Admin erhalten)."""
        d = self.read_json()
        state = load_state()
        book = next((b for b in state["books"] if b["id"] == d.get("id", "")), None)
        if book is None:
            self.send_json({"ok": False, "error": "Buch nicht gefunden."})
            return
        if d.get("hidden"):
            book["hidden"] = True
        else:
            book.pop("hidden", None)
        save_state(state)
        self.send_json({"ok": True, "hidden": bool(book.get("hidden"))})

    def api_move(self):
        d = self.read_json()
        book_id, direction = d.get("id", ""), d.get("dir", 0)
        state = load_state()
        books = state["books"]
        idx = next((i for i, b in enumerate(books) if b["id"] == book_id), -1)
        new = idx + int(direction)
        if idx < 0 or new < 0 or new >= len(books):
            self.send_json({"ok": False, "error": "Verschieben nicht möglich."})
            return
        books[idx], books[new] = books[new], books[idx]
        save_state(state)
        self.send_json({"ok": True})

    def orphan_media(self, state):
        """Liefert ausschließlich verwaltete, nicht mehr verwendete Buchmedien."""
        used = set()
        for b in state["books"]:
            used.add(Path(b.get("cover", "")).name)
            for s in b.get("samples", []):
                used.add(Path(s).name)
            for edition in b.get("editions", []):
                used.add(Path(edition.get("cover", "")).name)
                for s in edition.get("samples", []):
                    used.add(Path(s).name)
        orphans = []
        for f in IMAGES.iterdir():
            n = f.name
            is_managed_book_media = n.startswith("cover-") or "-seite-" in n or "-preview-" in n or n.startswith("sample-amazon-")
            if f.is_file() and is_managed_book_media and n not in used and not n.startswith("cover-amazon-"):
                orphans.append(n)
        return sorted(orphans)

    def api_orphans(self):
        """Findet Bilddateien, die keinem Buch mehr zugeordnet sind (Wartung)."""
        self.send_json({"ok": True, "orphans": self.orphan_media(load_state())})

    def api_delete_orphans(self):
        """Löscht nur zuvor erneut als verwaist bestätigte, verwaltete Dateien."""
        requested = self.read_json().get("files", [])
        if not isinstance(requested, list):
            self.send_json({"ok": False, "error": "Ungültige Dateiliste."}, 400)
            return
        state = load_state()
        allowed = set(self.orphan_media(state))
        deleted = []
        for name in requested:
            if not isinstance(name, str) or name != Path(name).name or name not in allowed:
                continue
            target = IMAGES / name
            if target.is_file():
                target.unlink()
                deleted.append(name)
        self.send_json({
            "ok": True,
            "deleted": deleted,
            "orphans": self.orphan_media(load_state()),
        })

    # ---------- Website-Einstellungen ----------
    def api_site(self):
        ctype = self.headers.get("Content-Type", "")
        m = re.search(r"boundary=([^;]+)", ctype)
        if not m:
            self.send_json({"ok": False, "error": "Ungültige Anfrage."}, 400)
            return
        fields, files = parse_multipart(self.read_body(MAX_SITE_UPLOAD_BYTES),
                                        m.group(1).strip('"'))
        state = load_state()
        for key in ("brand", "appUrl", "playStoreUrl", "iosStoreUrl", "paypalUrl", "kofiUrl", "authorName", "contactEmail"):
            if key in fields:
                val = fields[key].strip()
                if key.endswith("Url") and val and not val.startswith("https://"):
                    self.send_json({"ok": False, "error": f"{key} muss mit https:// beginnen (oder leer bleiben)."})
                    return
                if key == "contactEmail" and val and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", val):
                    self.send_json({"ok": False, "error": "Bitte eine gültige Kontakt-E-Mail-Adresse eingeben."})
                    return
                state["site"][key] = val
        if "showRatings" in fields:
            state["site"]["showRatings"] = fields["showRatings"].strip().lower() in ("1", "true", "yes", "on")
        if "creatorPartnerEnabled" in fields:
            state["site"]["creatorPartnerEnabled"] = fields["creatorPartnerEnabled"].strip().lower() in ("1", "true", "yes", "on")
        if "frontendTexts" in fields:
            try:
                submitted_texts = json.loads(fields["frontendTexts"])
                if not isinstance(submitted_texts, dict):
                    raise ValueError("TEXTS_INVALID")
                try:
                    text_defaults = json.loads(TEXT_DEFAULTS_JSON.read_text(encoding="utf-8"))
                except Exception:
                    text_defaults = {}
                # Gespeichert werden nur Texte, die vom Standard abweichen – so bleiben Standardtexte änderbar
                state["site"]["frontendTexts"] = {
                    lang: extras.prune_text_overrides(sanitize_text_tree(submitted_texts.get(lang, {})), text_defaults.get(lang, {}))
                    for lang in ("de", "en")
                    if isinstance(submitted_texts.get(lang, {}), dict)
                }
            except (json.JSONDecodeError, ValueError):
                self.send_json({"ok": False, "error": "Die Frontend-Texte konnten nicht gespeichert werden."})
                return
        if "supportedOrganizations" in fields:
            try:
                submitted = json.loads(fields["supportedOrganizations"])
            except json.JSONDecodeError:
                self.send_json({"ok": False, "error": "Die unterstützten Werke konnten nicht gelesen werden."})
                return
            if not isinstance(submitted, list):
                self.send_json({"ok": False, "error": "Die unterstützten Werke haben ein ungültiges Format."})
                return
            current = state["site"].get("supportedOrganizations", [])
            current_by_id = {}
            for old_index, old_item in enumerate(current):
                if not isinstance(old_item, dict):
                    continue
                old_id = str(old_item.get("id", "")).strip()
                if not re.fullmatch(r"[a-z0-9-]{1,80}", old_id):
                    old_id = f"organization-{old_index + 1}"
                current_by_id[old_id] = old_item

            def delete_asset(value: str):
                clean = str(value or "").split("?", 1)[0]
                if clean.startswith("images/support-work-"):
                    target = IMAGES / Path(clean).name
                elif clean.startswith("flyers/support-flyer-"):
                    target = FLYERS / Path(clean).name
                else:
                    return
                if target.is_file():
                    target.unlink()

            organizations = []
            FLYERS.mkdir(parents=True, exist_ok=True)
            timestamp = int(datetime.datetime.now().timestamp())
            used_ids = set()
            for index, item in enumerate(submitted[:MAX_SUPPORTED_ORGANIZATIONS]):
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "")).strip()[:120]
                organization_id = str(item.get("id", "")).strip().lower()
                organization_id = re.sub(r"[^a-z0-9-]", "", organization_id)[:80]
                if not organization_id or organization_id in used_ids:
                    base_id = slugify(name or f"organization-{index + 1}")
                    organization_id = base_id
                    suffix = 2
                    while organization_id in used_ids or organization_id in current_by_id:
                        organization_id = f"{base_id[:70]}-{suffix}"
                        suffix += 1
                used_ids.add(organization_id)
                old = current_by_id.get(organization_id, {})
                url = str(item.get("url", "")).strip()
                if url and not url.startswith("https://"):
                    self.send_json({"ok": False, "error": f"Der Link bei Einrichtung {index + 1} muss mit https:// beginnen."})
                    return
                old_logo = str(old.get("logo", "")).split("?", 1)[0]
                logo = str(item.get("logo", old.get("logo", ""))).strip()
                if logo and not logo.split("?", 1)[0].startswith("images/support-work-"):
                    logo = ""
                remove_logo = bool(item.get("removeLogo"))
                upload_key = f"supportLogo_{index}"
                if upload_key in files:
                    _, image_data = files[upload_key]
                    if len(image_data) > MAX_IMAGE_BYTES:
                        self.send_json({"ok": False, "error": f"Das Logo bei Einrichtung {index + 1} ist größer als 15 MB."})
                        return
                    try:
                        delete_asset(old_logo)
                        destination = IMAGES / f"support-work-{organization_id}.jpg"
                        save_image(image_data, destination, width=720)
                        logo = f"images/{destination.name}?v={timestamp}"
                    except Exception:
                        self.send_json({"ok": False, "error": f"Das Logo bei Einrichtung {index + 1} konnte nicht gelesen werden."})
                        return
                elif remove_logo:
                    logo = ""
                    old_path = IMAGES / Path(old_logo).name
                    if old_logo.startswith("images/support-work-") and old_path.is_file():
                        old_path.unlink()

                flyers = {}
                for flyer_lang in ("de", "en"):
                    flyer_key = "flyerDe" if flyer_lang == "de" else "flyerEn"
                    old_flyer = str(old.get(flyer_key, old.get("flyer", "") if flyer_lang == "de" else ""))
                    flyer = str(item.get(flyer_key, old_flyer)).strip()
                    if flyer and not flyer.split("?", 1)[0].startswith("flyers/support-flyer-"):
                        flyer = ""
                    remove_flyer = bool(item.get("removeFlyerDe" if flyer_lang == "de" else "removeFlyerEn"))
                    flyer_upload_key = f"supportFlyer_{flyer_lang}_{index}"
                    if flyer_upload_key in files:
                        original_name, flyer_data = files[flyer_upload_key]
                        if len(flyer_data) > MAX_FLYER_BYTES:
                            self.send_json({"ok": False, "error": f"Der {flyer_lang.upper()}-Flyer bei Einrichtung {index + 1} ist größer als 25 MB."})
                            return
                        delete_asset(old_flyer)
                        try:
                            if flyer_data.startswith(b"%PDF-"):
                                destination = FLYERS / f"support-flyer-{organization_id}-{flyer_lang}.pdf"
                                destination.write_bytes(flyer_data)
                            else:
                                destination = FLYERS / f"support-flyer-{organization_id}-{flyer_lang}.jpg"
                                save_image(flyer_data, destination, width=1800)
                            flyer = f"flyers/{destination.name}?v={timestamp}"
                        except Exception:
                            self.send_json({"ok": False, "error": f"Der {flyer_lang.upper()}-Flyer bei Einrichtung {index + 1} ist keine gültige PDF- oder Bilddatei."})
                            return
                    elif remove_flyer:
                        delete_asset(old_flyer)
                        flyer = ""
                    flyers[flyer_key] = flyer

                organizations.append({
                    "id": organization_id,
                    "name": name,
                    "url": url[:500],
                    "logo": logo,
                    "logoBackground": "dark" if item.get("logoBackground") == "dark" else "light",
                    "descriptionDe": str(item.get("descriptionDe", "")).strip()[:1200],
                    "descriptionEn": str(item.get("descriptionEn", "")).strip()[:1200],
                    "flyerDe": flyers["flyerDe"],
                    "flyerEn": flyers["flyerEn"],
                })

            # Beim Löschen einer Organisation auch ihre zugehörigen Medien entfernen.
            for old_id, old in current_by_id.items():
                if old_id in used_ids:
                    continue
                for asset_key in ("logo", "flyer", "flyerDe", "flyerEn"):
                    delete_asset(old.get(asset_key, ""))
            state["site"]["supportedOrganizations"] = organizations
        for key in ("impressum", "datenschutz"):
            if key in fields:
                submitted_text = fields[key].strip("\n")
                current_text = state["site"].get(key, "")
                # Nur andere Zeilenumbrüche (der Browser liefert CRLF)? Dann bleibt der Text Byte für Byte unverändert –
                # wichtig für die Datenschutzerklärung, die gerade von den Stores geprüft wird.
                if submitted_text.replace("\r\n", "\n").strip() != current_text.replace("\r\n", "\n").strip():
                    state["site"][key] = submitted_text
        if fields.get("authorPhotoShape") in ("rund", "abgerundet", "eckig"):
            state["site"]["authorPhotoShape"] = fields["authorPhotoShape"]
        if fields.get("authorPhotoSize") in ("klein", "mittel", "gross"):
            state["site"]["authorPhotoSize"] = fields["authorPhotoSize"]
        if "comingSoon" in fields:
            state["comingSoon"] = [c.strip() for c in fields["comingSoon"].split("\n") if c.strip()]
        if "photo" in files:
            _, data = files["photo"]
            if len(data) > MAX_IMAGE_BYTES:
                self.send_json({"ok": False, "error": "Das Foto ist größer als 15 MB."})
                return
            try:
                dest = IMAGES / "autor.jpg"
                save_image(data, dest, width=600)
            except Exception:
                self.send_json({"ok": False, "error": "Das Foto konnte nicht gelesen werden – bitte ein gültiges Bild hochladen."})
                return
            state["site"]["authorPhoto"] = f"images/autor.jpg?v={int(datetime.datetime.now().timestamp())}"
        save_state(state)
        self.send_json({"ok": True, "site": state["site"]})

    # ---------- Kategorien ----------
    def api_categories(self):
        """Kategorien hinzufügen/umbenennen/umfärben/löschen."""
        d = self.read_json()
        action = d.get("action")
        state = load_state()
        cats = state.setdefault("categories", [])
        if action == "add":
            label_de = (d.get("labelDe") or "").strip()
            if not label_de:
                self.send_json({"ok": False, "error": "Bitte einen Namen für die Kategorie eingeben."})
                return
            cid = slugify(d.get("id") or label_de)
            cid = re.sub(r"[^a-z0-9-]", "", cid)
            if not cid or any(c["id"] == cid for c in cats):
                self.send_json({"ok": False, "error": "Diese Kategorie existiert schon."})
                return
            color = (d.get("color") or "#1B3A5C").strip()
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                color = "#1B3A5C"
            cats.append({
                "id": cid,
                "labelDe": label_de,
                "labelEn": (d.get("labelEn") or label_de).strip(),
                "typeDe": (d.get("typeDe") or label_de).strip(),
                "typeEn": (d.get("typeEn") or d.get("typeDe") or label_de).strip(),
                "color": color,
            })
        elif action == "delete":
            cid = d.get("id", "")
            if any(b.get("category") == cid for b in state["books"]):
                self.send_json({"ok": False, "error": "In dieser Kategorie gibt es noch Bücher. Bitte die Bücher zuerst einer anderen Kategorie zuordnen."})
                return
            if len(cats) <= 1:
                self.send_json({"ok": False, "error": "Es muss mindestens eine Kategorie geben."})
                return
            cats = [c for c in cats if c["id"] != cid]
            state["categories"] = cats
        else:
            self.send_json({"ok": False, "error": "Unbekannte Aktion."})
            return
        save_state(state)
        self.send_json({"ok": True, "categories": state["categories"]})

    # ---------- Git / GitHub ----------
    def api_git_status(self):
        """Echter Status aus Git: ungesicherte Änderungen + letzte Sicherung."""
        connected, error = git_connection()
        if not connected:
            self.send_json({"ok": False, "configured": False, "error": error})
            return
        fetched = git("fetch", "-q", "origin", timeout=60)
        if fetched.returncode != 0:
            self.send_json({"ok": False, "configured": True, "error": "GitHub konnte nicht erreicht werden. Lokale Änderungen bleiben erhalten."})
            return
        status_proc = git("status", "--porcelain")
        if status_proc.returncode != 0:
            self.send_json({"ok": False, "configured": True, "error": "Der lokale Änderungsstand konnte nicht gelesen werden."})
            return
        status = status_proc.stdout
        changed = len([l for l in status.splitlines() if l.strip()])
        ahead_proc = git("rev-list", "--count", "origin/main..HEAD")
        behind_proc = git("rev-list", "--count", "HEAD..origin/main")
        if ahead_proc.returncode != 0 or behind_proc.returncode != 0:
            self.send_json({"ok": False, "configured": True, "error": "Der Abgleich mit GitHub ist fehlgeschlagen."})
            return
        ahead = ahead_proc.stdout.strip()
        behind = behind_proc.stdout.strip()
        last = git("log", "origin/main", "-1", "--format=%ci").stdout.strip()
        self.send_json({
            "ok": True, "configured": True,
            "unsaved": changed,
            "groups": extras.summarize_changes(status.splitlines()),
            "unpublished": int(ahead or 0),
            "behind": int(behind or 0),
            "lastBackup": last,
        })

    def api_action_status(self):
        """Status des letzten GitHub-Actions-Laufs (öffentliches Repo, keine Anmeldung nötig)."""
        slug = repo_slug()
        if not slug:
            self.send_json({"ok": False, "error": "GitHub-Remote nicht gefunden."})
            return
        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{slug}/actions/runs?per_page=1",
                headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read().decode())
            run = (d.get("workflow_runs") or [{}])[0]
            self.send_json({
                "ok": True,
                "status": run.get("status", ""),
                "conclusion": run.get("conclusion", ""),
                "headSha": run.get("head_sha", ""),
                "createdAt": run.get("created_at", ""),
                "updatedAt": run.get("updated_at", ""),
                "url": run.get("html_url", f"https://github.com/{slug}/actions"),
            })
        except Exception:
            self.send_json({"ok": False, "error": "Status konnte nicht abgerufen werden.",
                            "url": f"https://github.com/{slug}/actions"})

    # ---------- Build & Veröffentlichen ----------
    def api_build(self):
        try:
            ok, log = build_site(timeout=300)
            self.send_json({"ok": ok, "log": log})
        except Exception:
            self.send_json({"ok": False, "log": "Build konnte nicht gestartet werden."})

    def api_publish(self):
        """Veröffentlichen = prüfen → committen → zu GitHub main pushen.
        GitHub Actions baut danach automatisch die Live-Seite."""
        state = load_state()

        connected, connection_error = git_connection()
        if not connected:
            self.send_json({"ok": False, "stage": "git", "error": connection_error + " Es wurde nichts zur Live-Seite übertragen."})
            return

        # 1. Pflichtdaten validieren (Pre-Publish-Ampel)
        checks = precheck(state)
        rot = [t for st, t in checks if st == "rot"]
        if rot:
            self.send_json({"ok": False, "stage": "checks",
                            "error": "Veröffentlichung nicht möglich – bitte zuerst die Pflichtangaben vervollständigen.",
                            "details": rot, "checks": checks})
            return

        # 2. Qualität prüfen (lint + Tests + Build)
        ok, check_log = build_site(command="check", timeout=600)
        if not ok:
            self.send_json({"ok": False, "stage": "build",
                            "error": "Veröffentlichung abgebrochen: Prüfung oder Bau der Seite ist fehlgeschlagen.",
                            "log": check_log, "checks": checks})
            return

        # 2b. Browser-Test wie bei GitHub (Navigation, Buchfenster, Sprachwechsel). So schlägt der Aufbau bei GitHub
        # nicht erst nach dem Hochladen fehl. Ohne installierten Chrome wird dieser Schritt übersprungen.
        e2e_ok, e2e_log = build_site(command="test:e2e", timeout=600)
        if not e2e_ok and "nicht gefunden" not in e2e_log:
            self.send_json({"ok": False, "stage": "build",
                            "error": "Veröffentlichung abgebrochen: Der Browser-Test ist fehlgeschlagen. Es wurde nichts übertragen.",
                            "log": e2e_log, "checks": checks})
            return

        # 3. Remote-Konflikte erkennen – nichts blind überschreiben
        fetched = git("fetch", "-q", "origin", timeout=60)
        if fetched.returncode != 0:
            self.send_json({"ok": False, "stage": "git", "error": "GitHub konnte nicht erreicht werden. Es wurde nichts übertragen.", "checks": checks})
            return
        behind_proc = git("rev-list", "--count", "HEAD..origin/main")
        if behind_proc.returncode != 0:
            self.send_json({"ok": False, "stage": "git", "error": "Der Abgleich mit GitHub ist fehlgeschlagen. Es wurde nichts übertragen.", "checks": checks})
            return
        behind = behind_proc.stdout.strip()
        if behind not in ("", "0"):
            self.send_json({"ok": False, "stage": "git",
                            "error": "Auf GitHub befindet sich eine neuere Version. Bitte zuerst synchronisieren.",
                            "checks": checks})
            return

        # 4. Commit (nachvollziehbare Nachricht für die Versionshistorie)
        added = git("add", "-A")
        if added.returncode != 0:
            self.send_json({"ok": False, "stage": "git", "error": "Die lokalen Änderungen konnten nicht vorbereitet werden. Es wurde nichts übertragen.", "checks": checks})
            return
        # Schutz: nur Dateien übertragen, die zur Landingpage gehören (keine Entwürfe, keine riesigen Dateien)
        excluded = []
        try:
            blocked = extras.classify_new_paths(extras.staged_new_files())
            if blocked:
                excluded = sorted({extras.top_level_of(p) if reason.startswith("liegt außerhalb") else p for p, reason in blocked})
                extras.exclude_locally(excluded)
        except Exception:
            git("reset", "-q")
            self.send_json({"ok": False, "stage": "git", "error": "Die Dateien konnten nicht geprüft werden. Es wurde nichts übertragen.", "checks": checks})
            return
        status = git("status", "--porcelain")
        if status.returncode != 0:
            self.send_json({"ok": False, "stage": "git", "error": "Der lokale Änderungsstand konnte nicht gelesen werden. Es wurde nichts übertragen.", "checks": checks})
            return
        if not status.stdout.strip():
            # Ein vorheriger Push kann fehlgeschlagen sein, obwohl der Commit
            # bereits lokal erstellt wurde. In diesem Fall den wartenden Commit
            # erneut senden, statt fälschlich „keine Änderungen“ zu melden.
            ahead_proc = git("rev-list", "--count", "origin/main..HEAD")
            if ahead_proc.returncode != 0:
                self.send_json({"ok": False, "stage": "git", "error": "Der lokale Veröffentlichungsstand konnte nicht geprüft werden.", "checks": checks})
                return
            if ahead_proc.stdout.strip() in ("", "0"):
                self.send_json({"ok": True, "already": True, "checks": checks,
                                "message": "Keine neuen lokalen Änderungen. Die Live-Seite ist bereits auf dem aktuellen Stand."})
                return
        else:
            msg = f"LambKing Inhalte aktualisiert ({datetime.datetime.now().strftime('%d.%m.%Y %H:%M')})"
            commit = git("-c", "user.name=Anton Bernt", "-c", "user.email=antonb84@gmail.com",
                         "commit", "-qm", msg)
            if commit.returncode != 0:
                self.send_json({"ok": False, "stage": "git", "error": "Veröffentlichung abgebrochen: Commit fehlgeschlagen.",
                                "log": commit.stderr[-2000:], "checks": checks})
                return

        # 5. Push – ohne --force, mit Erfolgskontrolle
        push = git("push", "origin", "main", timeout=180)
        if push.returncode != 0:
            err = push.stderr.lower()
            if "authentication" in err or "credentials" in err:
                msg2 = "Dieser Computer ist noch nicht bei GitHub angemeldet."
            else:
                msg2 = "Veröffentlichung abgebrochen: Übertragung zu GitHub fehlgeschlagen."
            self.send_json({"ok": False, "stage": "push", "error": msg2,
                            "log": push.stderr[-2000:], "checks": checks})
            return

        head = git("rev-parse", "HEAD").stdout.strip()
        self.send_json({"ok": True, "checks": checks, "commit": head, "excluded": excluded,
                        "message": "Die Änderungen wurden vollständig zu GitHub übertragen. GitHub aktualisiert jetzt automatisch die Live-Seite. Du musst nicht erneut klicken.",
                        "actionsUrl": f"https://github.com/{repo_slug()}/actions" if repo_slug() else ""})


def acquire_instance_lock():
    """Hält genau eine Admin-Instanz offen und wird beim Programmende freigegeben."""
    lock_path = ROOT / ".admin-instance.lock"
    handle = lock_path.open("a+b")
    if lock_path.stat().st_size == 0:
        handle.write(b"1")
        handle.flush()
    handle.seek(0)
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (OSError, IOError):
        handle.close()
        return None
    return handle


def is_admin_on(port: int) -> bool:
    """Antwortet auf diesem Port wirklich das LambKing-Admin-Programm (und nicht ein anderes Programm)?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
            return "LambKing Admin" in response.read(6000).decode("utf-8", "ignore")
    except Exception:
        return False


PORT_FILE = ROOT / ".admin-port"


def open_browser(url: str):
    if not os.environ.get("LAMBKING_NO_BROWSER"):
        webbrowser.open(url)


def report_already_running(port: int):
    url = f"http://localhost:{port}/"
    print("=" * 56)
    print("  LambKing Admin läuft bereits!")
    print(f"  Öffne einfach: {url}")
    print("=" * 56)
    open_browser(url)
    if sys.stdin.isatty():
        try:
            input("\n  Zum Schließen Enter drücken …")
        except EOFError:
            pass


def main():
    IMAGES.mkdir(parents=True, exist_ok=True)
    FLYERS.mkdir(parents=True, exist_ok=True)
    instance_lock = acquire_instance_lock()
    if instance_lock is None:
        # Das Admin-Programm läuft schon: auf dem Port, den es sich gemerkt hat
        try:
            running_port = int(PORT_FILE.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            running_port = PORT
        report_already_running(running_port)
        return
    # Ist der gewünschte Port von einem ANDEREN Programm belegt (z. B. dem Test-Server der App),
    # weicht das Admin-Programm auf den nächsten freien Port aus, statt dieses fremde Programm zu öffnen.
    server = None
    port = PORT
    for candidate in range(PORT, PORT + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", candidate), Handler)
            port = candidate
            break
        except OSError:
            if is_admin_on(candidate):
                report_already_running(candidate)
                return
    if server is None:
        print("  Kein freier Port für das Admin-Programm gefunden (8123–8142 sind belegt).")
        if sys.stdin.isatty():
            try:
                input("\n  Zum Schließen Enter drücken …")
            except EOFError:
                pass
        return
    try:
        PORT_FILE.write_text(str(port), encoding="utf-8")
    except OSError:
        pass
    url = f"http://localhost:{port}/"
    print("=" * 56)
    print("  LambKing Admin läuft!")
    if port != PORT:
        print(f"  (Port {PORT} ist von einem anderen Programm belegt, deshalb Port {port}.)")
    print(f"  Verwaltungsseite: {url}")
    print("  Zum Beenden dieses Fenster einfach schließen.")
    print("=" * 56)
    open_browser(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    if "--render-only" in sys.argv:
        render_books_ts(load_state())
    else:
        main()
