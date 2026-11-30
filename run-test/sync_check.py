"""Automated HTML <-> pico2d parity & asset manifest verifier.

Run: python run-test/sync_check.py [--sync-data]
Checks:
  1. docs/detailed-design/game-data.json == run-test/game-data.json parity
  2. Every asset in uiSpec.uiAssets & presentation.sprites.objects exists
  3. Both HTML (boxing-game.js) and pico2d (app.py) consume shared uiSpec thresholds
  4. Engine data validation (editor_data.validate_data) passes cleanly
"""
from __future__ import annotations
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
SHARED = ROOT.parent / 'docs' / 'detailed-design'


def main() -> int:
    sync_flag = '--sync-data' in sys.argv
    shared_json = SHARED / 'game-data.json'
    local_json = ROOT / 'game-data.json'
    errors: list[str] = []

    shared_text = shared_json.read_text(encoding='utf-8-sig')
    data = json.loads(shared_text)

    if sync_flag:
        local_json.write_bytes(shared_json.read_bytes())
        print('[sync] copied docs/detailed-design/game-data.json -> run-test/game-data.json')

    if not local_json.is_file():
        errors.append('run-test/game-data.json missing')
    else:
        local_data = json.loads(local_json.read_text(encoding='utf-8-sig'))
        if local_data != data:
            errors.append('game-data.json drift between docs/detailed-design/ and run-test/ (run with --sync-data)')

    sys.path.insert(0, str(ROOT))
    from editor_data import validate_data
    try:
        validate_data(data)
    except Exception as exc:
        errors.append(f'validate_data failed: {exc}')

    ui_spec = data.get('uiSpec') or {}
    if not ui_spec.get('flameThresholds') or not ui_spec.get('strings') or not ui_spec.get('boardVisuals'):
        errors.append('game-data.json uiSpec incomplete')

    assets_dir = SHARED / 'assets'
    ui_assets = ui_spec.get('uiAssets', [])
    missing_ui = [name for name in ui_assets if not (assets_dir / name).is_file()]
    if missing_ui:
        errors.append(f'missing UI/FX assets in docs/detailed-design/assets/: {missing_ui}')

    sprite_objs = data.get('presentation', {}).get('sprites', {}).get('objects', {})
    missing_sprites = [
        f"{k}:{entry['file']}"
        for k, entry in sprite_objs.items()
        if not (SHARED / entry['file']).is_file()
    ]
    if missing_sprites:
        errors.append(f'missing sprite sheets: {missing_sprites}')

    js_src = (SHARED / 'boxing-game.js').read_text(encoding='utf-8-sig')
    py_src = (ROOT / 'app.py').read_text(encoding='utf-8-sig')
    if 'uiSpec?.flameThresholds' not in js_src:
        errors.append('boxing-game.js not wired to D.uiSpec.flameThresholds')
    if 'flame_thresholds' not in py_src:
        errors.append('run-test/app.py not wired to vm.flame_thresholds')

    if errors:
        print('SYNC CHECK FAILED:')
        for err in errors:
            print('  -', err)
        return 1

    print(
        f"SYNC CHECK PASSED: game-data.json parity OK | "
        f"{len(ui_assets)} UI/FX assets OK | {len(sprite_objs)} sprite sheets OK | "
        f"HTML & pico2d uiSpec wired"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
