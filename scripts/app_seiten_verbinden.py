#!/usr/bin/env python3
"""Vorsichtige Verbindung der Jahresvorschau mit bestehenden App-Daten und Rueckblick.
Schreibt nur in --output; niemals direkt in das Repository.
"""
import argparse, json, re
from pathlib import Path


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def patch_array(html, name, incoming):
    # Parse an embedded JS JSON array without eval; preserve other JS and layout.
    match = re.search(r'\bconst\s+' + re.escape(name) + r'\s*=\s*(\[)', html)
    if not match:
        return None
    decoder = json.JSONDecoder()
    try:
        old, consumed = decoder.raw_decode(html[match.start(1):])
    except json.JSONDecodeError:
        return None
    if not isinstance(old, list):
        return None
    merged = {str(x['date']): x for x in old if isinstance(x, dict) and 'date' in x}
    for day in incoming:
        merged[day['date']] = day
    updated = [merged[k] for k in sorted(merged)]
    replacement = json.dumps(updated, ensure_ascii=False, separators=(',', ':'))
    return html[:match.start(1)] + replacement + html[match.start(1)+consumed:], len(old), len(updated)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--preview', default='vorschau')
    ap.add_argument('--repo', default='.')
    ap.add_argument('--output', default='app-vorschau')
    a = ap.parse_args()
    src, repo, out = map(Path, (a.preview, a.repo, a.output))
    records = json.loads((src/'spiele-daten.vorschau.json').read_text(encoding='utf-8'))
    if len([x for x in records if int(x['year']) <= 2026]) < 13165:
        raise ValueError('Historien-Schutz: mindestens 13.165 Eintraege bis 2026 fehlen')
    annual = {}
    for file in src.glob('20[0-9][0-9].json'):
        days = json.loads(file.read_text(encoding='utf-8'))
        if days:
            annual[int(file.stem)] = days
    write(out/'spiele/spiele-daten.json', records)
    write(out/'daten/jahre.json', {str(y): len(d) for y, d in sorted(annual.items())})
    for year, days in annual.items():
        write(out/f'daten/{year}.json', days)
    write(out/'daten/alle-spieltage.json', sorted((d for days in annual.values() for d in days), key=lambda d: d['date']))
    print('Spielestatistik: JSON verbunden,', len(records), 'Eintraege')
    for target, var in [('rueckblick/index.html', 'DAYS'), ('auszeichnungen/index.html', 'AWARD_DAYS')]:
        source = repo/target
        if not source.exists():
            print(target, ': Datei fehlt, uebersprungen')
            continue
        text = source.read_text(encoding='utf-8')
        result = patch_array(text, var, [d for days in annual.values() for d in days])
        if result is None:
            print(target, ': Datenblock nicht als JSON lesbar, unveraendert')
            continue
        changed, before, after = result
        dest = out/target
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(changed, encoding='utf-8')
        print(target, ':', before, '->', after, 'Spieltage')
    print('Weitere Seiten koennen daten/Jahr.json konsumieren; HTML-Adapter dafuer noch separat pruefen.')

if __name__ == '__main__':
    main()
