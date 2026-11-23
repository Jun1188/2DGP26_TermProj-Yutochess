"""Refresh the standalone HTML snapshot from the shared JSON."""
from pathlib import Path
import json


def main():
    root = Path(__file__).resolve().parent
    source = json.loads((root / 'game-data.json').read_text(encoding='utf-8-sig'))
    data = json.dumps(source, ensure_ascii=False, indent=2).replace('<', r'\u003c')
    html = root / 'index.html'
    original = html.read_text(encoding='utf-8-sig')
    marker = '<script id="embeddedGameData" type="application/json">'
    start = original.index(marker) + len(marker)
    end = original.index('</script>', start)
    html.write_text(original[:start] + '\n' + data + '\n' + original[end:], encoding='utf-8-sig')


if __name__ == '__main__':
    main()
