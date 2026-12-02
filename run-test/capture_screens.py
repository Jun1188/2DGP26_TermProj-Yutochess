"""창 없이 Pico2D 화면을 PNG로 저장한다.

사용: python run-test/capture_screens.py [출력폴더]
SDL dummy 비디오 드라이버와 소프트웨어 렌더러로 그린 뒤, 화면 갱신 직전에 픽셀을 읽는다.
"""
import ctypes
import os
import struct
import sys
import time
import zlib
from pathlib import Path

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pico2d as p  # noqa: E402
import pico2d.pico2d as pp  # noqa: E402
from sdl2 import SDL_RenderReadPixels, SDL_PIXELFORMAT_ABGR8888  # noqa: E402

from app import App, W, H  # noqa: E402

OUT = Path([a for a in sys.argv[1:] if not a.startswith('--')][0]) if [a for a in sys.argv[1:] if not a.startswith('--')] else HERE.parent / 'docs' / 'screens'
_pending = {'name': None}


def _png(path, width, height, rgba):
    rows = b''.join(b'\x00' + rgba[y * width * 4:(y + 1) * width * 4] for y in range(height))
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    data = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows, 6)) + chunk(b'IEND', b''))
    path.write_bytes(data)


_original_update = pp.update_canvas


def _capturing_update():
    name = _pending['name']
    if name:
        buf = ctypes.create_string_buffer(W * H * 4)
        if SDL_RenderReadPixels(pp.renderer, None, SDL_PIXELFORMAT_ABGR8888, buf, W * 4) == 0:
            _png(OUT / f'{name}.png', W, H, buf.raw)
            print('saved', OUT / f'{name}.png')
        else:
            print('read failed', name)
        _pending['name'] = None
    _original_update()


pp.update_canvas = _capturing_update
p.update_canvas = _capturing_update


def boot():
    app = App()
    app.p = p
    p.open_canvas(W, H, sync=False)
    import sdl2
    sdl2.SDL_SetHint(b'SDL_RENDER_SCALE_QUALITY', b'0')
    if not pp.renderer:  # dummy 드라이버: 가속 렌더러가 NULL이면 소프트웨어 렌더러로 교체
        from sdl2 import SDL_CreateRenderer, SDL_RENDERER_SOFTWARE
        pp.renderer = SDL_CreateRenderer(pp.window, -1, SDL_RENDERER_SOFTWARE)
    reg, bold = app.find_font()
    app.small = p.load_font(bold, 18)
    app.font = p.load_font(reg, 20)
    app.bold = p.load_font(bold, 20)
    app.large = p.load_font(bold, 32)
    app.hero = p.load_font(bold, 40)
    app.wordmark = p.load_font(bold, 76)
    app._build_glyph_map(app.font)
    app.load_card_back()
    for fname in (app.game.data.get('uiSpec') or {}).get('uiAssets', []):
        app.load_ui_asset(fname)
    for key in list(app.game.data['presentation']['sprites']['objects'].keys()):
        try:
            app.load_art(key)
        except (OSError, RuntimeError):
            pass
    app.reduced = True  # 연출 대기 없이 최종 상태를 그린다.
    return app


def shot(app, name, settle=3):
    # 연출 타이머가 끝난 상태를 찍기 위해 몇 프레임 먼저 그린다.
    for _ in range(settle):
        app.render()
    _pending['name'] = name
    app.render()
    print('  ', name, 'splash=', app.splash, 'phase=', app.game.state.get('phase'))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    app = boot()
    g = app.game
    shot(app, '01-title')
    app.splash = 'deck'
    shot(app, '02-deck')
    app.pick_starter(g.data['starterDecks'][0]['id'])
    for _ in range(200):
        app.tick_loading(time.monotonic() + 10)
        if app.splash is None:
            break
    shot(app, '03-round-select')
    app.choose_round(0)
    shot(app, '04-risk')
    app.choose_risk('standard')
    shot(app, '05-deck-reveal')
    app.continue_round()
    shot(app, '06-play-draw')
    g.draw_hand()
    g.reveal_hand()
    app.drawing_until = 0
    shot(app, '07-play-select')
    for uid in list(g.state['hand'])[:4]:
        g.select(uid)
    shot(app, '08-play-selected')
    g.toss()
    g.toggle_lock(0)
    shot(app, '08b-play-rethrow')
    g.state['score'] = g.state['target']
    g.finish_turn(False)
    shot(app, '09-reward')
    app.primary()
    shot(app, '10-shop')
    # 1-2, 1-3을 점수 강제로 통과시켜 데모 종료 화면까지 간다.
    for _ in range(2):
        app.shop_exit_action('다음')[1]()
        card = next(c for c in g.round_cards() if c.get('available', True))
        app.choose_round(card['index']); app.choose_risk('standard'); app.continue_round()
        g.state['score'] = g.state['target']; g.finish_turn(False)
        app.primary()
    shot(app, '11-demo-end')
    app.continue_infinite()
    app.shop_exit_action('다음')[1]()
    card = next(c for c in g.round_cards() if c.get('available', True))
    app.choose_round(card['index'])
    shot(app, '12-infinite-round')
    app.choose_risk('standard'); app.continue_round()
    shot(app, '13-infinite-play')
    p.close_canvas()


def capture_boards():
    """실제 진행으로 라운드를 차례로 깨며 라운드마다 플레이 시작 화면을 찍는다."""
    app = boot()
    g = app.game
    app.splash = None
    g.start(starter=g.data['starterDecks'][0]['id'], prepare=True, select_rounds=True)
    for _ in range(9):
        cards = [c for c in g.round_cards() if c.get('available', True)] if hasattr(g, 'round_cards') else []
        index = cards[0]['index'] if cards else 0
        app.choose_round(index)
        app.choose_risk('standard')
        app.continue_round()
        shot(app, f"board-{g.row['id']}")
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        app.primary()
        if g.state['phase'] != 'SHOP':
            break
        app.shop_exit_action('다음')[1]()
        if g.state['phase'] != 'ROUND':
            break
    p.close_canvas()

def capture_v2():
    from ui_review_scenes import scenes
    OUT.mkdir(parents=True, exist_ok=True)
    app = boot()
    try:
        for name in scenes(app):
            shot(app, name)
    finally:
        p.close_canvas()


if __name__ == '__main__':
    if '--v2' in sys.argv:
        capture_v2()
    elif '--boards' in sys.argv:
        sys.argv.remove('--boards')
        OUT.mkdir(parents=True, exist_ok=True)
        capture_boards()
    else:
        main()
