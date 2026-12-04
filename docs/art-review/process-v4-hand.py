"""생성 원화의 축소, 팔레트 변환, 알파 정리, 정렬 및 시트 합치기만 수행한다."""
import hashlib
import json
import shutil
import sys
from collections import Counter, deque
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'run-test'))
from process_flame_sheet import read_png, write_png

REVIEW = ROOT / 'docs/art-review'
PIXEL = ROOT / 'docs/detailed-design/assets/pixel-v2'
LACQUER = ROOT / 'docs/detailed-design/assets/lacquer'
SOURCE = PIXEL / 'v4-hand-source'
PAL = [tuple(bytes.fromhex(c[1:])) for c in json.loads((PIXEL / 'palette.json').read_text(encoding='utf-8-sig'))['colors']]
CLEAR = (*PAL[0], 0)
ASSETS, SOURCE_INFO, IMAGES = [], [], {}


def fresh(path):
    if path.exists():
        raise FileExistsError(f'기존 파일 보존: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)


def json_new(path, data):
    fresh(path)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')


@lru_cache(maxsize=65536)
def quantize(rgb):
    return min(PAL, key=lambda c: sum((c[i] - rgb[i]) ** 2 * (3, 4, 2)[i] for i in range(3)))


def rect(px, box):
    x0, y0, x1, y1 = box
    return [row[x0:x1] for row in px[y0:y1]]


def bbox(px, threshold=220):
    points = [(x, y) for y, row in enumerate(px) for x, p in enumerate(row) if p[3] >= threshold]
    if not points:
        raise ValueError('불투명 원화가 없는 셀')
    xs, ys = zip(*points)
    return [min(xs), min(ys), max(xs) + 1, max(ys) + 1]


def reduced(px, size):
    """격자별 3x3 표본 최빈 팔레트 색; 알파 220 이상만 보존한다."""
    sw, sh = len(px[0]), len(px)
    dw, dh = size
    out = []
    for y in range(dh):
        row = []
        for x in range(dw):
            samples = [px[min(sh - 1, int((y + oy) * sh / dh))][min(sw - 1, int((x + ox) * sw / dw))]
                       for oy in (0.2, 0.5, 0.8) for ox in (0.2, 0.5, 0.8)]
            votes = Counter(quantize(p[:3]) for p in samples if p[3] >= 220)
            row.append((*votes.most_common(1)[0][0], 255) if sum(votes.values()) >= 5 else CLEAR)
        out.append(row)
    return out


def remove_specks(px, limit=2):
    """배경 제거 잔여 연결 성분만 지운다. 색 면과 윤곽은 추가하지 않는다."""
    h, w = len(px), len(px[0])
    seen = set()
    removed = 0
    for y in range(h):
        for x in range(w):
            if not px[y][x][3] or (x, y) in seen:
                continue
            seen.add((x, y))
            todo, component = [(x, y)], []
            while todo:
                ax, ay = todo.pop()
                component.append((ax, ay))
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = ax + dx, ay + dy
                    if 0 <= nx < w and 0 <= ny < h and px[ny][nx][3] and (nx, ny) not in seen:
                        seen.add((nx, ny))
                        todo.append((nx, ny))
            if len(component) <= limit:
                removed += len(component)
                for ax, ay in component:
                    px[ay][ax] = CLEAR
    return removed


def frames_from(px, cols, rows, size, cleanup=2, row_shared=False):
    w, h = len(px[0]), len(px)
    cells, boxes = [], []
    for r in range(rows):
        for c in range(cols):
            cell = rect(px, [c * w // cols, r * h // rows, (c + 1) * w // cols, (r + 1) * h // rows])
            cells.append(cell)
            boxes.append(bbox(cell))
    # A shared crop keeps motion amplitude instead of fitting each frame independently.
    union = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
    row_unions = []
    for r in range(rows):
        bb = boxes[r*cols:(r+1)*cols]
        row_unions.append([min(b[0] for b in bb), min(b[1] for b in bb), max(b[2] for b in bb), max(b[3] for b in bb)])
    result = []
    for i, cell in enumerate(cells):
        frame = reduced(rect(cell, row_unions[i//cols] if row_shared else union), size)
        remove_specks(frame, cleanup)
        result.append(frame)
    return result, row_unions if row_shared else union


def strip(frames):
    return [sum((f[y] for f in frames), []) for y in range(len(frames[0]))]


def save(name, frames, group, scale=3, nine=None, fps=0, loop=False, screen=None, extra=None):
    folder = LACQUER if group == 'lacquer' else PIXEL
    path = folder / name
    fresh(path)
    px = strip(frames)
    w, h = len(frames[0][0]), len(frames[0])
    write_png(path, len(px[0]), len(px), px)
    # These are the explicitly requested image measurements, not game tests.
    rw, rh, loaded = read_png(path)
    pixels = [p for row in loaded for p in row]
    item = dict(path=path.relative_to(ROOT).as_posix(), source_size=[rw, rh], frame_size=[w, h],
                frames=len(frames), layout='horizontal', display_scale=scale,
                display_frame_size=screen or [w * scale, h * scale], fps_suggested=fps,
                loop=loop, alpha_values=sorted({p[3] for p in pixels}),
                semi_transparent_pixels=sum(p[3] not in (0, 255) for p in pixels),
                off_palette_pixels=sum(p[:3] not in PAL for p in pixels),
                opaque_colors=len({p[:3] for p in pixels if p[3]}),
                distinct_frames=len({hashlib.sha256(bytes(v for row in f for p in row for v in p)).hexdigest() for f in frames}),
                bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if nine:
        item['nine_slice_ltrb_native'] = nine
    if extra:
        item.update(extra)
    ASSETS.append(item)
    IMAGES[name] = frames
    return item


def source(job):
    p = Path(job['source_path'])
    target = SOURCE / (job['id'] + '-generated.png')
    fresh(target)
    shutil.copyfile(p, target)
    w, h, px = read_png(target)
    SOURCE_INFO.append(dict(id=job['id'], path=target.relative_to(ROOT).as_posix(), size=[w, h],
                            sha256=hashlib.sha256(target.read_bytes()).hexdigest(), production_asset=False))
    print('source', job['id'], w, h, flush=True)
    return px


def clear_navy_wells(px):
    """캐비닛의 4개 navy 창 배경 연결 성분을 투명 구멍으로 바꾼다."""
    h, w = len(px), len(px[0])
    seen, found = set(), []
    for y in range(h):
        for x in range(w):
            if (x, y) in seen or px[y][x][:3] not in PAL[:3] or not px[y][x][3]:
                continue
            todo, comp = [(x, y)], []
            seen.add((x, y))
            while todo:
                ax, ay = todo.pop()
                comp.append((ax, ay))
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = ax + dx, ay + dy
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen and px[ny][nx][3] and px[ny][nx][:3] in PAL[:3]:
                        seen.add((nx, ny))
                        todo.append((nx, ny))
            if len(comp) > 250:
                found.append(comp)
    found.sort(key=len, reverse=True)
    holes = []
    for comp in found[:4]:
        xs, ys = zip(*comp)
        holes.append([min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1])
        for x, y in comp:
            px[y][x] = CLEAR
    return sorted(holes)


def main():
    jobs = json.loads((REVIEW / 'v4-hand-generation.json').read_text(encoding='utf-8-sig'))['jobs']
    for job in jobs:
        px = source(job)
        kind = job['id']
        if kind == 'cards':
            fs, crop = frames_from(px, 4, 2, (126, 122))
            for name, f in zip(('base', 'joker', 'marked', 'selected', 't2', 't3', 't4', 'recommended'), fs):
                save(f'card-v4-{name}.png', [f], 'lacquer', scale=1, nine=[25, 20, 25, 20],
                     extra=dict(source_id=kind, source_crop_in_cell=crop, compact_screen_size=[126, 60],
                                empty_content_rect_native=[27, 22, 72, 78],
                                compact_content_rect_screen=[27, 22, 72, 16],
                                text_and_icon_baked=False))
        elif kind == 'buttons':
            fs, crop = frames_from(px, 4, 3, (19, 9), cleanup=1, row_shared=True)
            for row, state in enumerate(('normal', 'hot', 'disabled')):
                for col, action in enumerate(('select', 'reroll', 'lock', 'unlock')):
                    suffix = '' if state == 'normal' else '-' + state
                    save(f'v4-hand-btn-{action}{suffix}.png', [fs[row * 4 + col]], 'pixel',
                         extra=dict(source_id=kind, label_baked=False, label_ko={'select':'선택','reroll':'리롤','lock':'잠금','unlock':'해제'}[action],
                                    label_rect_native=[8, 2, 9, 5], source_crop_in_cell=crop[row]))
        elif kind == 'banners':
            fs, crop = frames_from(px, 6, 6, (96, 24), row_shared=True)
            for row in range(6):
                mode, tier = ('current' if row < 3 else 'recommended'), row % 3 + 1
                seq = fs[row * 6:(row + 1) * 6]
                save(f'v4-combo-{mode}-g{tier}-enter.png', seq, 'pixel', fps=15,
                     extra=dict(source_id=kind, anchor_native=[48, 12], source_crop_in_cell=crop[row],
                                text_overlay_after_frame=2, text_rect_final_native=[17, 6, 62, 12]))
                save(f'v4-combo-{mode}-g{tier}.png', [seq[-1]], 'pixel', nine=[17, 6, 17, 6],
                     extra=dict(source_id=kind, text_baked=False))
        elif kind == 'cabinet':
            b = bbox(px)
            cropped = rect(px, b)
            # Vertical 9-slice resampling preserves headers while reserving 96 screen pixels for reels.
            split_top, split_bottom = 212 - b[1], 543 - b[1]
            fs = (reduced(cropped[:split_top], (162, 14)) +
                  reduced(cropped[split_top:split_bottom], (162, 32)) +
                  reduced(cropped[split_bottom:], (162, 6)))
            remove_specks(fs)
            holes = clear_navy_wells(fs)
            save('v4-slot-body.png', [fs], 'pixel', extra=dict(source_id=kind, source_crop=b,
                 screen_allocation=[488, 156], horizontal_unused_screen_pixels=2, reel_windows_native=holes,
                 lever_attachment_native=[130, 2, 24, 48], vertical_resample_segments=[14,32,6]))
        elif kind == 'lever':
            fs, crop = frames_from(px, 4, 4, (24, 48))
            for name, indices, fps, loop in (
                    ('idle', [0], 0, False), ('grab', [1], 0, False),
                    ('pull', list(range(4, 12)), 16, False), ('return', [2, 3], 12, False),
                    ('ready', list(range(12, 16)), 6, True)):
                save('v4-slot-lever-' + name + '.png', [fs[i] for i in indices], 'pixel', fps=fps, loop=loop,
                     extra=dict(source_id=kind, source_crop_in_cell=crop, anchor_native=[12, 47]))
        elif kind == 'reels':
            fs, crop = frames_from(px, 8, 2, (21, 32))
            save('v4-slot-reel-spin.png', fs[:8], 'pixel', fps=20, loop=True, extra=dict(source_id=kind, source_crop_in_cell=crop))
            for i, name in enumerate(('empty', 'filled', 'locked', 'front-o', 'back-x')):
                save('v4-slot-' + name + '.png', [fs[8 + i]], 'pixel', extra=dict(source_id=kind))
            # Extract the generated symbol from its well; no icon is painted or reconstructed.
            w, h = len(px[0]), len(px)
            for c, name in ((5, 'lock'), (6, 'unlock'), (7, 'joker-knot')):
                cell = rect(px, [c*w//8, h//2, (c+1)*w//8, h])
                area = rect(cell, [int(len(cell[0])*.14), int(len(cell)*.2), int(len(cell[0])*.86), int(len(cell)*.88)])
                # Navy well and teal rim are extraction background for standalone symbols.
                for row in area:
                    for x, p in enumerate(row):
                        if p[3] < 220 or not (p[0] > p[2]*1.5 and p[0] > 75):
                            row[x] = CLEAR
                icon = reduced(rect(area, bbox(area)), (12, 12))
                remove_specks(icon)
                save(f'v4-icon-{name}.png', [icon], 'pixel', extra=dict(source_id=kind, shared_hand_and_slot=name in ('lock','unlock')))
        elif kind == 'inventory':
            fs, crop = frames_from(px, 2, 1, (64, 64))
            save('v4-inventory-panel.png', [fs[0]], 'pixel', nine=[14, 14, 14, 14], extra=dict(source_id=kind))
            slot = reduced(fs[1], (24, 24))
            save('v4-inventory-slot.png', [slot], 'pixel', nine=[4,4,4,4], extra=dict(source_id=kind))
        elif kind == 'items':
            fs, crop = frames_from(px, 5, 1, (32, 32))
            for name, f in zip(('potion', 'potion-large', 'luck', 'attack-charm', 'defense-charm'), fs):
                save(f'v4-item-{name}-shop.png', [f], 'pixel', extra=dict(source_id=kind))
                small = reduced(f, (16, 16))
                remove_specks(small)
                save(f'v4-item-{name}.png', [small], 'pixel', extra=dict(source_id=kind))
        elif kind == 'itemfx':
            fs, crop = frames_from(px, 6, 3, (32, 32), cleanup=3)
            for row, name in enumerate(('heal', 'luck', 'attack')):
                save(f'v4-fx-use-{name}.png', fs[row*6:(row+1)*6], 'pixel', fps=14,
                     extra=dict(source_id=kind, source_crop_in_cell=crop, anchor_native=[16, 30]))
        elif kind == 'cardfx':
            # Separate motion rows need separate shared bounds; preserve width and landing baseline.
            h = len(px)
            ribbon, crop1 = frames_from(px[:h//2], 6, 1, (64, 16))
            landing, crop2 = frames_from(px[h//2:], 6, 1, (48, 24))
            save('v4-fx-recommend-ribbon.png', ribbon, 'pixel', fps=8, loop=True,
                 extra=dict(source_id=kind, anchor_native=[32, 8], endpoints_native=[[1,8],[62,8]], source_crop_in_cell=crop1))
            save('v4-fx-card-land.png', landing, 'pixel', fps=15,
                 extra=dict(source_id=kind, anchor_native=[24, 23], source_crop_in_cell=crop2))
        elif kind == 'deck':
            fs, crop = frames_from(px, 4, 1, (102, 138), cleanup=3)
            save('v4-fx-deck-ready.png', fs, 'lacquer', scale=1, fps=6, loop=True,
                 extra=dict(source_id=kind, source_crop_in_cell=crop, deck_cover_screen=[94,130],
                            deck_cover_rect_native=[4,4,94,130], anchor_native=[51,69]))
        del px

    aliases = {}
    for name, tier in (('pair',1),('two-pair',1),('triple',2),('straight4',2),('four-kind',3),('joker-included',3)):
        aliases[name] = {mode:dict(still=f'v4-combo-{mode}-g{tier}.png', enter=f'v4-combo-{mode}-g{tier}-enter.png') for mode in ('current','recommended')}
    manifest = dict(version='v4-hand', generated_with='image_gen.imagegen built-in',
        generation_log='docs/art-review/v4-hand-generation.json', raw_sources=SOURCE_INFO,
        coordinate_origin='top-left; pico2d must convert at integration',
        palette_file='docs/detailed-design/assets/pixel-v2/palette.json', alpha_threshold=220,
        postprocess=['3x3 area sampling and nearest palette majority','binary alpha','remove <=2 pixel detached alpha components; VFX <=3','shared bounds per frame family','horizontal strips','vertical cabinet 9-slice resample'],
        assets=ASSETS, combo_aliases=aliases,
        combo_alias_note_ko='6종 조합 이름은 코드가 얹는다. 현재/추천 각각 3등급 바탕을 공유한다. joker-included는 족보 우선순위가 아닌 표시용 기본 연결이며 joker knot 아이콘을 함께 사용한다.',
        no_aesthetic_verdict=True, game_code_modified=False, game_executed=False, tests_executed=False,
        limitations_ko=[
            '9-slice 모서리는 제안값이다. 실제 게임에서 글자·윷 아이콘과 겹치는지 사용자가 확인해야 한다.',
            '126x60 compact 카드의 제안 안전영역 높이는 16px뿐이다. 이름·아이콘·숫자 동시 배치는 통합 담당자가 조정해야 한다.',
            '슬롯 몸체는 162x52 원본을 3배 표시해 486x156이다. 지정 488px 영역 안에 좌우 1px 여백이 남는다. 릴은 21x32 원본으로 63x96이다.',
            '미니 버튼은 19x9 원본을 3배 표시해 57x27이다. 버튼 글자는 포함하지 않으며 코드 오버레이가 필요하다.',
            '조합 6종은 3등급 바탕을 공유한다. 조합 이름 글자는 없으며 O/X만 예외적으로 이미지에 포함했다.',
            '모델 프레임의 실제 재생, 마지막-첫 프레임 연결, 텍스트 가독성, 9-slice 통합은 실행 확인하지 않았다.',
            '원화는 팔레트/반투명 제한 전 자료이며 raw_sources에 별도 구분한다. 수치 집계 대상은 assets의 최종 PNG뿐이다.'
        ])
    json_new(PIXEL / 'manifest-v4-hand.json', manifest)
    make_review_data(manifest)
    print(json.dumps(dict(files=len(ASSETS), frames=sum(a['frames'] for a in ASSETS),
         semi_transparent_pixels=sum(a['semi_transparent_pixels'] for a in ASSETS),
         off_palette_pixels=sum(a['off_palette_pixels'] for a in ASSETS)), ensure_ascii=False), flush=True)


def make_review_data(manifest):
    lines = ['# 작업 A 리소스 v4', '', '미감 판정은 포함하지 않는다. 이 문서는 파일·치수·프레임과 표시 제안만 기록한다.', '',
             '생성: image_gen.imagegen 기본 도구, 원화 11장. 프롬프트: `v4-hand-generation.json`.',
             '리뷰 시트: `v4-hand-slot-sheet.png`. 게임 실행 화면이 아닌 정적 리소스 조립이다.', '',
             '| 파일 | 원본 PNG 크기 | 프레임 크기 | 프레임 수 | 화면 배율 | 프레임 화면 크기 |',
             '|---|---:|---:|---:|---:|---:|']
    for a in ASSETS:
        dims = lambda k: '×'.join(map(str,a[k]))
        lines.append(f"| [{Path(a['path']).name}](../../{a['path']}) | {dims('source_size')} | {dims('frame_size')} | {a['frames']} | {a['display_scale']} | {dims('display_frame_size')} |")
    lines += ['', '## 표시·통합 메모', '',
              '- 카드 9-slice 모서리: 좌/우 25px, 위/아래 20px. 원본 126×122, 2줄 표시 126×60. 이미지 중앙에 글자·윷가락·숫자는 없다.',
              '- 인벤토리 패널 9-slice 14px, 아이템 칸 4px. 배너 9-slice 좌/우 17px, 위/아래 6px.',
              '- 버튼 선택·리롤·잠금·해제는 동작 아이콘만 포함한다. 글자는 코드가 얹어야 한다.',
              '- 조합: 페어/투페어 g1, 트리플/스트레이트 g2, 포카드/조커 포함 g3의 기본 연결. 등급은 코드에서 재지정 가능하다.',
              '- 슬롯 창의 실측 좌표는 manifest의 reel_windows_native를 따른다. 모든 좌표는 왼쪽 위 기준이다.',
              '- 정적 리뷰 시트는 코드 글자의 위치 예시만 제공한다. 게임의 실제 폰트·좌표·스케일 검증은 사용자에게 맡긴다.',
              '', '## 수치', '',
              f"- 최종 PNG {len(ASSETS)}개, 총 {sum(a['frames'] for a in ASSETS)}프레임.",
              f"- 팔레트 밖 픽셀 {sum(a['off_palette_pixels'] for a in ASSETS)}개, 반투명 픽셀 {sum(a['semi_transparent_pixels'] for a in ASSETS)}개.",
              '- 알파는 0/255만 사용한다. 원화는 이 집계에서 제외한다.',
              '', '## 불확실점', '']
    lines += ['- ' + s for s in manifest['limitations_ko']]
    lines += ['', '## 사용자 확인 항목', '',
              '- 각 스트립을 manifest의 제안 FPS로 재생하고 정렬·루프 연결을 확인한다.',
              '- 카드 126×122/126×60과 버튼 57×27에서 실제 코드 글자의 겹침을 확인한다.',
              '- 슬롯 영역 488×156에서 창·O/X·잠금·레버 위치를 확인한다.',
              '- 테스트·게임 실행·빌드·Git 커밋은 수행하지 않았다.', '',
              '원화는 재현을 위한 보존 자료다. 임시·더미 파일은 만들지 않았으며 삭제 작업은 수행하지 않았다.', '']
    path = REVIEW / 'v4-hand-files.md'
    fresh(path)
    path.write_text('\n'.join(lines), encoding='utf-8-sig')


if __name__ == '__main__':
    main()
