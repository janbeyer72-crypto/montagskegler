#!/usr/bin/env python3
"""Read-only comparison of old and consolidated Montagskegler preview outputs.

Example:
 python scripts/vergleichstest_montagskegler.py --baseline alte-vorschau \
   --candidate neue-vorschau --repeat wiederholung --reference spiele/spiele-daten.json
Exit 0 = all available required tests passed; 1 = differences or missing files.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

JSON_FILES = ['spiele/spiele-daten.json', 'daten/alle-spieltage.json', 'daten/jahre.json']
HTML_BLOCKS = {
    'rueckblick/index.html': ['DAYS'],
    'auszeichnungen/index.html': ['AWARD_DAYS'],
    'vergleich/index.html': ['DATA'],
    'entwicklung/index.html': ['DATA'],
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def embedded(text, name):
    m = re.search(r'\bconst\s+' + re.escape(name) + r'\s*=\s*', text)
    if not m:
        raise ValueError('Datenblock fehlt: ' + name)
    value, _ = json.JSONDecoder().raw_decode(text[m.end():])
    return value

def key_game(x):
    return (str(x.get('year')), x.get('date'), x.get('row'), x.get('game'), x.get('player'))

def key_day(x):
    return x['date']

def compare(label, left, right, findings):
    if canonical(left) == canonical(right):
        findings.append((label, 'OK', 'inhaltlich identisch'))
        return
    if isinstance(left, list) and isinstance(right, list):
        a = Counter(canonical(x) for x in left)
        b = Counter(canonical(x) for x in right)
        findings.append((label, 'FEHLER', f'{len(left)} vs. {len(right)} Eintraege; fehlen {sum((a-b).values())}, zusaetzlich {sum((b-a).values())}'))
    else:
        findings.append((label, 'FEHLER', 'Inhalt unterschiedlich'))

def check_unique(label, records, key, findings):
    keys = [key(x) for x in records]
    duplicates = len(keys) - len(set(keys))
    findings.append((label, 'FEHLER' if duplicates else 'OK', f'{duplicates} doppelte Schluessel'))

def check_file(label, baseline, candidate, findings, parser=load):
    if not baseline.is_file() or not candidate.is_file():
        findings.append((label, 'FEHLER', 'Datei fehlt: ' + ', '.join(str(x) for x in (baseline, candidate) if not x.is_file())))
        return None, None
    try:
        a, b = parser(baseline), parser(candidate)
        compare(label, a, b, findings)
        return a, b
    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        findings.append((label, 'FEHLER', str(exc)))
        return None, None

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline', type=Path, required=True, help='Ausgabe der bisherigen Skripte')
    p.add_argument('--candidate', type=Path, required=True, help='Ausgabe der neuen Routine')
    p.add_argument('--repeat', type=Path, help='Ausgabe eines zweiten identischen neuen Laufs')
    p.add_argument('--reference', type=Path, default=Path('spiele/spiele-daten.json'))
    p.add_argument('--report', type=Path, default=Path('vergleichsbericht.json'))
    args = p.parse_args()
    paths = [args.baseline, args.candidate] + ([args.repeat] if args.repeat else [])
    if any(not x.is_dir() for x in paths):
        p.error('Alle angegebenen Vorschauverzeichnisse muessen existieren')
    if not args.reference.is_file():
        p.error('Historische Referenzdatei fehlt')
    protected = [args.reference]  # no writes to input files
    before = {str(x): digest(x) for x in protected}
    findings = []
    try:
        ref = load(args.reference)
        if not isinstance(ref, list):
            raise ValueError('Referenzspiele muessen eine Liste sein')
        old, new = check_file('Spielhistorie', args.baseline / JSON_FILES[0], args.candidate / JSON_FILES[0], findings)
        if isinstance(new, list):
            historical = Counter(canonical(x) for x in ref if int(x.get('year', 0)) <= 2026)
            actual = Counter(canonical(x) for x in new if int(x.get('year', 0)) <= 2026)
            missing = sum((historical - actual).values())
            findings.append(('Historischer Bestand', 'FEHLER' if missing else 'OK', f'{len(ref)} Referenzeintraege, {missing} historische Eintraege fehlen'))
            check_unique('Spielschluessel', new, key_game, findings)
        for rel in JSON_FILES[1:]:
            a, b = check_file(rel, args.baseline / rel, args.candidate / rel, findings)
            if rel.endswith('alle-spieltage.json') and isinstance(b, list):
                check_unique('Spieltage', b, key_day, findings)
        for rel, names in HTML_BLOCKS.items():
            left, right = args.baseline / rel, args.candidate / rel
            if not left.is_file() or not right.is_file():
                findings.append((rel, 'FEHLER', 'HTML-Vorschau fehlt'))
                continue
            a, b = left.read_text(encoding='utf-8'), right.read_text(encoding='utf-8')
            # CSS/JS layout must stay identical outside the data assignments.
            for name in names:
                if not re.search(r'\bconst\s+' + re.escape(name) + r'\s*=', a) and not re.search(r'\bconst\s+' + re.escape(name) + r'\s*=', b):
                    findings.append((rel + ' ' + name, 'OFFEN', 'Datenblock in beiden Seiten nicht vorhanden; nur vollstaendiger HTML-Vergleich'))
                    findings.append((rel + ' Layout', 'OK' if a == b else 'FEHLER', 'Vollstaendige HTML-Datei verglichen'))
                    continue
                try:
                    compare(rel + ' ' + name, embedded(a, name), embedded(b, name), findings)
                    pat = re.compile(r'\bconst\s+' + re.escape(name) + r'\s*=\s*')
                    def strip(text):
                        m = pat.search(text)
                        if not m: raise ValueError(name + ' fehlt')
                        _, length = json.JSONDecoder().raw_decode(text[m.end():])
                        return text[:m.end()] + '[]' + text[m.end()+length:]
                    findings.append((rel + ' Layout', 'OK' if strip(a) == strip(b) else 'FEHLER', 'HTML ohne Datenblock verglichen'))
                except (ValueError, TypeError) as exc:
                    findings.append((rel, 'FEHLER', str(exc)))
        if args.repeat:
            for rel in JSON_FILES + list(HTML_BLOCKS):
                x, y = args.candidate / rel, args.repeat / rel
                if not x.is_file() or not y.is_file():
                    findings.append(('Wiederholung ' + rel, 'FEHLER', 'Datei fehlt'))
                else:
                    findings.append(('Wiederholung ' + rel, 'OK' if digest(x) == digest(y) else 'FEHLER', 'Bytevergleich'))
        else:
            findings.append(('Wiederholung', 'OFFEN', '--repeat nicht angegeben'))
        after = {str(x): digest(x) for x in protected}
        findings.append(('Quelldatenschutz', 'OK' if before == after else 'FEHLER', 'Referenz unveraendert'))
    except (ValueError, KeyError, TypeError) as exc:
        findings.append(('Allgemein', 'FEHLER', str(exc)))
    for name, status, detail in findings:
        print(f'[{status}] {name}: {detail}')
    # report must not be written within input preview folders
    report = args.report.resolve()
    if any(report == x.resolve() or x.resolve() in report.parents for x in paths):
        p.error('Bericht darf nicht im Vorschauordner gespeichert werden')
    report.write_text(json.dumps([dict(test=a, status=b, detail=c) for a,b,c in findings], ensure_ascii=False, indent=2), encoding='utf-8')
    return 1 if any(s == 'FEHLER' for _, s, _ in findings) else 0

if __name__ == '__main__':
    sys.exit(main())
