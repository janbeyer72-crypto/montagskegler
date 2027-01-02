#!/usr/bin/env python3
"""Ergaenzt zentrale Montagskegler-Ergebnisse aus Jahresstatistik-HTML (DAYS)."""
import argparse
import datetime as dt
import json
import os
import re
import tempfile
from pathlib import Path

FIELDS = ['neunen','ecken','volle','raeumer','fuenf_volle_fuenf_raeumer','bestimmer_wert','sechs_tage_wurfsumme','pin_ergebnis','pin_markierung','preis_eur']

def read_days(path):
    text = path.read_text(encoding='utf-8')
    match = re.search(r'\bDAYS\s*=\s*(\[.*?\])\s*,\s*NAMES\s*=', text, re.S)
    if not match:
        raise ValueError(f'{path}: DAYS-Datenblock fehlt oder hat anderes Format')
    days = json.loads(match.group(1))
    if not isinstance(days, list) or not days:
        raise ValueError('Keine Spieltage vorhanden')
    rows = {}
    for day in days:
        date = day['date']
        dt.date.fromisoformat(date)
        players = day['players']
        if not isinstance(players, dict):
            raise ValueError(f'Ungueltige Spielerliste: {date}')
        for name, values in players.items():
            if not isinstance(name, str) or not name.strip() or not isinstance(values, list) or len(values) != len(FIELDS):
                raise ValueError(f'Ungueltiger Datensatz: {date}, {name}')
            key = (date, name)
            if key in rows:
                raise ValueError(f'Doppelter Eintrag in Quelle: {key}')
            rows[key] = {'datum': date, 'spieler': name, **dict(zip(FIELDS, values))}
    return rows

def update(database, incoming, replace_missing=False):
    if database.get('schema_version') != 1 or database.get('felder') != FIELDS:
        raise ValueError('Unbekanntes Datenbankformat; nichts geaendert')
    existing = {}
    for row in database['ergebnisse']:
        key = (row['datum'], row['spieler'])
        if key in existing:
            raise ValueError(f'Doppelter Eintrag in Datenbank: {key}')
        existing[key] = row.copy()
    added = changed = unchanged = 0
    for key, row in incoming.items():
        if key not in existing:
            existing[key] = row
            added += 1
        else:
            old = existing[key]
            merged = old.copy()
            for field in FIELDS:
                if row[field] is not None or replace_missing:
                    merged[field] = row[field]
            if merged != old:
                existing[key] = merged
                changed += 1
            else:
                unchanged += 1
    database['ergebnisse'] = sorted(existing.values(), key=lambda r: (r['datum'], r['spieler']))
    database['jahre'] = sorted({int(r['datum'][:4]) for r in database['ergebnisse']})
    return added, changed, unchanged

def main():
    parser = argparse.ArgumentParser(description='Jahresstatistik (DAYS) sicher in zentrale JSON-Datenbank uebernehmen')
    parser.add_argument('--input', type=Path, required=True, help='Jahresstatistik, z.B. 2027/index.html')
    parser.add_argument('--database', type=Path, default=Path('gesamt/kegelergebnisse.json'))
    parser.add_argument('--output', type=Path, help='Optionaler anderer Ausgabepfad fuer einen Test')
    parser.add_argument('--write', action='store_true', help='Erst mit diesem Schalter speichern (sonst nur Vorschau)')
    parser.add_argument('--replace-missing', action='store_true', help='Fehlende Quellwerte duerfen vorhandene Werte loeschen')
    args = parser.parse_args()
    incoming = read_days(args.input)
    if not args.database.is_file():
        raise SystemExit(f'Datenbank fehlt: {args.database}; keine neue leere Datenbank angelegt')
    db = json.loads(args.database.read_text(encoding='utf-8'))
    before = len(db['ergebnisse'])
    added, changed, unchanged = update(db, incoming, args.replace_missing)
    print(f'Vorher: {before}; neu: {added}; korrigiert: {changed}; unveraendert: {unchanged}; gesamt: {len(db["ergebnisse"])}')
    if not args.write:
        print('VORSCHAU: Keine Datei geschrieben. Zum Speichern --write verwenden.')
        return
    target = args.output or args.database
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.kegelergebnisse-', suffix='.json', dir=target.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(db, f, ensure_ascii=False, indent=2)
            f.write('\n')
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print(f'Gespeichert: {target}')

if __name__ == '__main__':
    main()
