"""TOML 원본을 HTML용 JSON과 단독 HTML에 복사한다. 게임·검증기는 호출하지 않는다."""
import json
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / 'docs' / 'detailed-design'


def main():
    maps = {p.stem: tomllib.loads(p.read_text(encoding='utf-8-sig'))
            for p in sorted((HERE / 'maps').glob('*.toml'))}
    for path in (HERE / 'game-data.json', SHARED / 'game-data.json'):
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        data['mapsV2'] = maps
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    source = json.loads((SHARED / 'game-data.json').read_text(encoding='utf-8-sig'))
    html = SHARED / 'index.html'
    original = html.read_text(encoding='utf-8-sig')
    marker = '<script id="embeddedGameData" type="application/json">'
    start = original.index(marker) + len(marker)
    end = original.index('</script>', start)
    payload = json.dumps(source, ensure_ascii=False, indent=2).replace('<', r'\u003c')
    html.write_text(original[:start] + '\n' + payload + '\n' + original[end:], encoding='utf-8-sig')


if __name__ == '__main__':
    main()
