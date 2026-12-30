#!/usr/bin/env python3
"""Jahresunabhaengiger, konservativer Montagskegler-Datenimport.

Liest Quellen aus jahresquellen.json, validiert die Jahresdaten und erzeugt
zunaechst NUR Vorschau-Dateien in einem Ausgabeverzeichnis. Die bestehende
GitHub-App und der produktive 2027-Workflow werden nicht veraendert.
"""
import argparse
import json
import re
import tempfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

import openpyxl

PLAYERS = {'Steve', 'Adriano', 'Jan', 'Mike', 'Ecki', 'Fitze', 'Micha', 'Troster', 'Rene', 'Carsten'}
ALIASES = {'Sven': 'Troster'}
FIELDS = ('neun', 'ecken', 'volle', 'raeumer', 'gesamt', 'bestimmer', 'six', 'pinErgebnis', 'pin', 'preis')


def normalize_name(name):
    name = str(name or '').strip()
    return ALIASES.get(name, name)


def date_value(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        value = value.strip()
        for fmt in ('%Y-%m-%d', '%d.%m.%Y'):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                pass
    return None


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def download(url, destination):
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.netloc not in {'www.dropbox.com', 'dropbox.com'}:
        raise ValueError('Nur HTTPS-Dropbox-Links erlaubt')
    params = dict(parse_qsl(parts.query, keep_blank_values=True))
    params['dl'] = '1'
    direct = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(params), ''))
    req = Request(direct, headers={'User-Agent': 'MontagskeglerUpdater/1.0'})
    with urlopen(req, timeout=45) as response:
        content = response.read(30_000_001)
    if len(content) > 30_000_000 or not content.startswith(b'PK'):
        raise ValueError('Dropbox lieferte keine gueltige XLSX-Datei (oder Datei zu gross)')
    destination.write_bytes(content)


def read_year(workbook, year):
    if 'Statistik 1' not in workbook.sheetnames or 'Spiele' not in workbook.sheetnames:
        raise ValueError(f'{year}: Statistik 1 oder Spiele fehlt')
    ws = workbook['Statistik 1']
    header = [c.value for c in ws[1]]
    # Some Excel templates repeat the player name across cells of the same
    # ten-column statistics block. Treat those cells as ONE player, not duplicates.
    candidates = [(idx, normalize_name(v)) for idx, v in enumerate(header)
                  if normalize_name(v) in PLAYERS]
    starts = []
    for idx, name in candidates:
        if starts and idx < starts[-1][0] + len(FIELDS):
            if name != starts[-1][1]:
                raise ValueError(f'{year}: Verschiedene Spielernamen im selben Statistikblock '
                                 f'(Spalten {starts[-1][0]+1} und {idx+1})')
            continue
        starts.append((idx, name))
    if len({name for _, name in starts}) != len(starts):
        raise ValueError(f'{year}: Spielername in getrennten Statistikbloecken doppelt')
    if not starts:
        raise ValueError(f'{year}: Keine Spielernamen in Statistik 1 erkannt')
    days = {}
    for row in ws.iter_rows(min_row=7, values_only=True):
        day = date_value(row[0] if row else None)
        if not day:
            continue
        if day.year != year:
            raise ValueError(f'{year}: Spieltag {day} liegt im falschen Jahr')
        players = {}
        for start, name in starts:
            vals = [number(row[start + i]) if start + i < len(row) else None for i in range(10)]
            if vals[4] is None and all(v is None for v in vals):
                continue
            if name in players:
                raise ValueError(f'{year}: Spieler {name} doppelt am {day}')
            players[name] = dict(zip(FIELDS, vals))
        if players:
            key = day.isoformat()
            if key in days:
                raise ValueError(f'{year}: Spieltag {key} doppelt')
            days[key] = {'date': key, 'players': players}
    if not days:
        return [], []
    valid = set(days)
    games = []
    sheet = workbook['Spiele']
    names = [normalize_name(c.value) for c in sheet[1]]
    for rownum, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), 2):
        if not row or not isinstance(row[0], str) or not row[0].strip():
            continue
        game = row[0].strip()
        if game.lower() == 'spiele' or game.isdigit():
            continue
        entries = []
        for col in range(1, min(11, len(names))):
            fee = number(row[col]) if col < len(row) else None
            if names[col] in PLAYERS and fee is not None and 0 <= fee < 100:
                entries.append((names[col], round(fee, 4)))
        if not entries:
            continue
        raw = row[11] if len(row) > 11 else None
        game_day = date_value(raw)
        if not game_day or game_day.isoformat() not in valid:
            raise ValueError(f'{year}: Spiele Zeile {rownum}, {game}: Datum {raw!r} passt zu keinem Spieltag')
        for player, fee in entries:
            games.append({'year': str(year), 'date': game_day.isoformat(), 'game': game,
                          'player': player, 'fee': fee, 'row': rownum})
    return [days[k] for k in sorted(days)], games


def run(args):
    sources = json.loads(Path(args.config).read_text(encoding='utf-8'))
    if not isinstance(sources, dict) or not sources:
        raise ValueError('Konfiguration muss ein nicht-leeres Jahres-Dictionary sein')
    selected = sorted(int(k) for k in sources)
    if args.year:
        selected = [y for y in selected if y in args.year]
    if not selected:
        raise ValueError('Keine passenden Jahre konfiguriert')
    historical_path = Path(args.history)
    if not historical_path.is_file():
        raise FileNotFoundError(f'Historie fehlt: {historical_path}')
    existing = json.loads(historical_path.read_text(encoding='utf-8'))
    if not isinstance(existing, list) or len([r for r in existing if int(r.get('year', 0)) < min(selected)]) < 13165:
        raise ValueError('Historien-Schutz: mindestens 13.165 alte Spieleintraege erforderlich')
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    yearly = {}
    with tempfile.TemporaryDirectory() as tmp:
        for year in selected:
            source = sources[str(year)]
            local = Path(args.local_dir) / f'{year}.xlsx' if args.local_dir else None
            if local and local.exists():
                path = local
            elif args.offline:
                print(f'{year}: Offline, keine lokale Datei vorhanden; Jahr uebersprungen')
                continue
            else:
                path = Path(tmp) / f'{year}.xlsx'
                download(source, path)
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            try:
                days, games = read_year(wb, year)
            finally:
                wb.close()
            if not days:
                print(f'{year}: keine Spieltage; vorhandene Daten bleiben erhalten')
                continue
            prior = [r for r in existing if int(r.get('year', 0)) == year]
            if prior and len(games) < len(prior):
                raise ValueError(f'{year}: neue Datei hat weniger Spieleintraege ({len(games)}) als Historie ({len(prior)}); Abbruch')
            yearly[year] = (days, games)
            print(f'{year}: {len(days)} Spieltage, {len(games)} Spieleintraege')
    # Nur erfolgreich gelesene Jahre ersetzen; alle anderen bleiben unveraendert.
    replace = set(yearly)
    merged = [dict(r, player=normalize_name(r.get('player'))) for r in existing
              if int(r.get('year', 0)) not in replace]
    for year in sorted(yearly):
        merged.extend(yearly[year][1])
    if len([r for r in merged if int(r.get('year', 0)) < min(selected)]) < 13165:
        raise ValueError('Historien-Schutz: Historie nach Merge unvollstaendig')
    if len({(str(r.get('year')), r.get('row'), r.get('player')) for r in merged}) != len(merged):
        raise ValueError('Doppelte (Jahr, Excel-Zeile, Spieler)-Schluessel erkannt')
    preview = out / 'spiele-daten.vorschau.json'
    preview.write_text(json.dumps(merged, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    for year, (days, _) in yearly.items():
        (out / f'{year}.json').write_text(json.dumps(days, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'Vorschau: {len(merged)} Eintraege in {preview}; keine App-Datei ueberschrieben')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='jahresquellen.json')
    parser.add_argument('--history', default='spiele/spiele-daten.json')
    parser.add_argument('--output', default='vorschau')
    parser.add_argument('--year', type=int, action='append', help='Nur angegebenes Jahr einlesen (wiederholbar)')
    parser.add_argument('--local-dir', help='Lokale Excel-Dateien als 2027.xlsx, 2028.xlsx usw.')
    parser.add_argument('--offline', action='store_true', help='Keine Dropbox-Abfragen')
    run(parser.parse_args())
