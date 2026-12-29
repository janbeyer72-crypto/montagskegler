#!/usr/bin/env python3
"""Aktualisiert ausschließlich die 2027-Ergebnisdaten in der bestehenden 2027/index.html."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import date, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import openpyxl

METRICS = ('Neunen', 'Ecken', 'Volle', 'Räumer', 'Gesamt', 'Bestimmer', '6-Tage', 'Pin Ergebnis', 'Pin', 'Preis')

def direct_url(url):
    p = urlsplit(url)
    if p.hostname not in ('www.dropbox.com', 'dropbox.com') or not p.path.startswith('/scl/fi/'):
        raise ValueError('Nur ein Dropbox-Freigabelink /scl/fi/ ist erlaubt')
    q = dict(parse_qsl(p.query, keep_blank_values=True))
    q.pop('st', None)
    q['dl'] = '1'
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ''))

def download(url):
    req = Request(direct_url(url), headers={'User-Agent': 'Montagskegler-GitHub-Update/1.0'})
    with urlopen(req, timeout=75) as response:
        payload = response.read(25 * 1024 * 1024 + 1)
    if len(payload) > 25 * 1024 * 1024 or not payload.startswith(b'PK'):
        raise ValueError('Download ist keine gültige Excel-Datei oder zu groß')
    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
        f.write(payload)
        return Path(f.name)

def parse_workbook(path, today=None):
    today = today or date.today()
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb['Statistik 1']
        names = [ws.cell(1, 2 + 10 * i).value for i in range(10)]
        if len(set(names)) != 10 or any(not isinstance(n, str) or not n.strip() for n in names):
            raise ValueError('Spieler-Spalten in Statistik 1 unerwartet')
        days = []
        for row in ws.iter_rows(min_row=7, max_row=ws.max_row, max_col=101, values_only=True):
            day = row[0]
            if isinstance(day, datetime): day = day.date()
            if not isinstance(day, date) or day.year != 2027: continue
            players = {}
            for i, name in enumerate(names):
                vals = row[1 + 10 * i:11 + 10 * i]
                # Eine echte Eingabe kann auch 0 sein; leere Formeln sind keine Spielteilnahme.
                if not any(isinstance(v, (float, int)) and not isinstance(v, bool) for v in vals):
                    continue
                if day > today:
                    raise ValueError(f'Ergebnis in der Zukunft entdeckt: {day}; Abbruch statt Veröffentlichung')
                players[name] = [round(v, 8) if isinstance(v, (int, float)) and not isinstance(v, bool) else None for v in vals]
            if players:
                days.append({'date': day.isoformat(), 'players': players})
        return names, days
    finally:
        wb.close()

def update_html(path, names, days):
    original = path.read_text(encoding='utf-8')
    for element, data in [('extraDays', days), ('extraNames', names)]:
        pattern = rf'(<script\s+type="application/json"\s+id="{element}">)(.*?)(</script>)'
        payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
        payload = payload.replace('<', '\\u003c')
        original, count = re.subn(pattern, lambda m: m.group(1) + payload + m.group(3), original, flags=re.S)
        if count != 1: raise ValueError(f'HTML enthält nicht genau einen Datenblock {element}')
    if original != path.read_text(encoding='utf-8'):
        path.write_text(original, encoding='utf-8')
        print(f'Aktualisiert: {path}, {len(days)} Spieltage')
    else:
        print(f'Keine Änderung: {path}, {len(days)} Spieltage')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--excel', type=Path, help='Lokale Excel-Datei zum Testen (statt Dropbox)')
    parser.add_argument('--html', type=Path, default=Path('2027/index.html'))
    args = parser.parse_args()
    path = args.excel
    temp = None
    if path is None:
        link = os.environ.get('DROPBOX_URL')
        if not link: parser.error('DROPBOX_URL fehlt')
        path = temp = download(link)
    try:
        names, days = parse_workbook(path)
        update_html(args.html, names, days)
    finally:
        if temp: temp.unlink(missing_ok=True)

if __name__ == '__main__': main()
