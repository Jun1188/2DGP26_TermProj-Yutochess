"""모델 원화를 잘라 정렬·축소·양자화한다. 새 그림을 그리지 않는다."""
from collections import Counter, deque
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'run-test'))
from process_flame_sheet import read_png, write_png

REVIEW = ROOT / 'docs/art-review'
DEST = ROOT / 'docs/detailed-design/assets/pixel-v2'
PAL = [tuple(bytes.fromhex(c[1:])) + (255,) for c in json.loads((DEST / 'palette.json').read_text(encoding='utf-8-sig'))['colors']]
CLEAR = (0, 0, 0, 0)
TEAL = (2, 70, 74, 255)
MINT = (130, 187, 157, 255)
GOLD = (253, 199, 73, 255)
ORANGE = (232, 92, 52, 255)
RAMP = [TEAL, (33, 89, 80, 255), MINT, (171, 226, 185, 255)]
CELL_RAMP = [ORANGE, (207, 162, 76, 255), GOLD, (246, 238, 220, 255)]
ENTRIES = []
GROUPS = {}
NUMERIC = {}
LOOPS = {}


def blank(w, h):
    return [[CLEAR] * w for _ in range(h)]


def crop(p, x0, y0, x1, y1):
    return [r[x0:x1] for r in p[y0:y1]]


def paste(dst, src, x, y):
    for sy, row in enumerate(src):
        if not 0 <= y + sy < len(dst):
            continue
        for sx, pixel in enumerate(row):
            if 0 <= x + sx < len(dst[0]) and pixel[3]:
                dst[y + sy][x + sx] = pixel


@lru_cache(maxsize=65536)
def nearest(px, ramp=tuple(PAL)):
    return min(ramp, key=lambda c: sum((px[k] - c[k]) ** 2 * (3, 4, 2)[k] for k in range(3)))


def sample(p, w, h, ramp=tuple(PAL), flame=False, opaque=False):
    sh, sw = len(p), len(p[0])
    out = blank(w, h)
    for y in range(h):
        for x in range(w):
            samples = []
            for dy in (.2, .5, .8):
                for dx in (.2, .5, .8):
                    sx, sy = min(sw - 1, int((x + dx) * sw / w)), min(sh - 1, int((y + dy) * sh / h))
                    q = p[sy][sx]
                    if not opaque and (q[3] < 224 or (flame and sum((q[k] - nearest(q, ramp)[k]) ** 2 for k in range(3)) > 110**2)):
                        samples.append(CLEAR)
                    else:
                        samples.append(nearest(q, ramp))
            out[y][x] = Counter(samples).most_common(1)[0][0]
    return out


def components(p, minimum=2, largest=False):
    todo = {(x, y) for y, row in enumerate(p) for x, q in enumerate(row) if q[3]}
    groups = []
    while todo:
        seed = todo.pop()
        group, queue = {seed}, deque([seed])
        while queue:
            x, y = queue.popleft()
            for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if q in todo:
                    todo.remove(q)
                    group.add(q)
                    queue.append(q)
        groups.append(group)
    keep = set().union(*(sorted(groups, key=len, reverse=True)[:1] if largest else [g for g in groups if len(g) >= minimum])) if groups else set()
    return [[q if (x, y) in keep else CLEAR for x, q in enumerate(row)] for y, row in enumerate(p)]


def trim(p):
    coords = [(x, y) for y, row in enumerate(p) for x, q in enumerate(row) if q[3]]
    if not coords:
        raise ValueError('원화에서 불투명 영역을 찾지 못함')
    x0, x1 = min(x for x, y in coords), max(x for x, y in coords) + 1
    y0, y1 = min(y for x, y in coords), max(y for x, y in coords) + 1
    return crop(p, x0, y0, x1, y1)


def slots(p, cols, rows):
    h, w = len(p), len(p[0])
    return [crop(p, col*w//cols, row*h//rows, (col+1)*w//cols, (row+1)*h//rows) for row in range(rows) for col in range(cols)]


def save_new(path, p):
    if path.exists():
        raise FileExistsError(path)
    write_png(path, len(p[0]), len(p), p)


def text_new(path, s):
    with path.open('x', encoding='utf-8-sig', newline='\n') as f:
        f.write(s)


def diff(a, b):
    return sum(p != q for ra, rb in zip(a, b) for p, q in zip(ra, rb))


def export(name, frames, group, **extra):
    h, w, count = len(frames[0]), len(frames[0][0]), len(frames)
    strip = [sum((f[y] for f in frames), []) for y in range(h)]
    path = DEST / (name + '.png')
    save_new(path, strip)
    pixels = [p for row in strip for p in row]
    entry = dict(file=path.relative_to(ROOT).as_posix(), source_frame_size=[w, h], strip_size=[w*count, h], frames=count, layout='horizontal', display_scale=3, screen_frame_size=[w*3, h*3], group=group, opaque_colors=len({p[:3] for p in pixels if p[3]}), outside_palette=sum(p not in PAL for p in pixels if p[3]), partial_alpha_pixels=sum(p[3] not in (0, 255) for p in pixels), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), **extra)
    ENTRIES.append(entry)
    GROUPS[name] = frames
    return entry


def cycle_order(frames):
    # 12개 생성 포즈를 모두 보존하고 이웃 차이가 작은 순환 순서로 정렬한다.
    n = len(frames)
    distance = [[diff(a,b) for b in frames] for a in frames]
    best = None
    for start in range(n):
        order, left = [start], set(range(n)) - {start}
        while left:
            nxt = min(left, key=lambda i: distance[order[-1]][i])
            order.append(nxt)
            left.remove(nxt)
        changed = True
        while changed:
            changed = False
            for a in range(1,n-1):
                for b in range(a+1,n):
                    old = distance[order[a-1]][order[a]] + distance[order[b]][order[(b+1)%n]]
                    new = distance[order[a-1]][order[b]] + distance[order[a]][order[(b+1)%n]]
                    if new < old:
                        order[a:b+1] = reversed(order[a:b+1])
                        changed = True
        cost = sum(distance[order[i]][order[(i+1)%n]] for i in range(n))
        if best is None or cost < best[0]:
            best = cost, order
    order = best[1]
    seam = min(range(n), key=lambda i: distance[order[i]][order[(i+1)%n]])
    return order[seam+1:] + order[:seam+1]


def flame_assets(source):
    _, _, p = read_png(source)
    poses = [trim(components(sample(s, 84, 90, tuple(RAMP), flame=True), largest=True)) for s in slots(p,4,3)]
    _, _, old_box = read_png(DEST/'scoremorph-v5-yut-box.png')
    box = blank(56,60)
    paste(box, old_box, 0,4)
    # 숫자 영역은 기존 v5의 단색 부분을 자르고 확대하여 모든 프레임에 동일 합성한다.
    fixed = sample(crop(old_box,6,39,50,53),44,16,tuple(RAMP))
    paste(box,fixed,6,44)

    def frame(index, rise):
        if rise == 0:
            return [r[:] for r in box]
        out = [r[:] for r in box]
        resized = components(sample(poses[index],54,rise+16,tuple(RAMP)),largest=True)
        paste(out,resized,1,44-rise)
        paste(out,fixed,6,44)
        return out

    order = cycle_order([frame(i,44) for i in range(12)])
    for kind in ('yut','cell'):
        def recolor(f):
            return [[CELL_RAMP[RAMP.index(q)] if q in RAMP else q for q in row] for row in f] if kind == 'cell' else f
        base = recolor(box)
        export(f'scoremorph-v5x-{kind}-box',[base],'flame', number_region=[6,44,44,16], loop=False)
        for tier,rise in enumerate((22,32,44),1):
            burn = [recolor(frame(i,rise)) for i in order]
            ignite = [recolor(frame(order[min(i,11)], round(rise*s))) for i,s in enumerate((0,.12,.25,.42,.60,.77,.91,1))]
            ignite[-1] = burn[0]
            settle = [recolor(frame(order[(i+11)%12], round(rise*s))) for i,s in enumerate((1,.91,.77,.60,.42,.25,.12,0))]
            settle[0],settle[-1] = burn[-1],base
            for action,frames in (('ignite',ignite),('burn',burn),('settle',settle)):
                name = f'scoremorph-v5x-{kind}-{action}-t{tier}'
                entry=export(name,frames,'flame',number_region=[6,44,44,16],loop=action=='burn',suggested_fps=12,source_pose_order=order if action=='burn' else None)
                region = [q for row in base[44:60] for q in row[6:50]]
                NUMERIC[name] = dict(region_size=[44,16],different_pixels=sum(q!=r for f in frames for q,r in zip([q for row in f[44:60] for q in row[6:50]],region)), colors=len(set(region)))
                if action=='burn':
                    deltas=[diff(frames[i],frames[(i+1)%12]) for i in range(12)]
                    LOOPS[name]=dict(unique_frames=len({bytes(c for row in f for q in row for c in q) for f in frames}),edge_changed_pixels=deltas,seam_changed_pixels=deltas[-1],seam_no_greater_than_max_internal=deltas[-1]<=max(deltas[:-1]),visual_seamless='user_review_required')
                    entry['loop_metrics']=LOOPS[name]
    return dict(source_grid=[4,3],source_pose_order=order,tier_rise=[22,32,44],number_region=[6,44,44,16],numeric_region_metrics=NUMERIC,loop_metrics=LOOPS)


def map_assets(atlas, board):
    _,_,p=read_png(atlas)
    cells=[components(sample(s,12,12)) for s in slots(p,8,4)]
    names=['cell-normal','cell-start','cell-center','cell-corner','cell-gate-finish','cell-wall','overlay-trap','overlay-treasure','overlay-bonus']
    for i,name in enumerate(names):
        tile=sample(trim(cells[i]),12,12) if i<6 else cells[i]
        export('map-v4-'+name,[tile],'map', source_slot=i)
    for i,name in enumerate(('h','v','ne','se'),9):
        shape=[[MINT if q[3] else CLEAR for q in row] for row in cells[i]]
        export('map-v4-path-'+name,[shape],'map',monochrome=True,source_slot=i)
    for route,color in (('a',MINT),('b',ORANGE),('c',GOLD)):
        def tint(f):
            return [[color if q[3] and max(q[:3])>110 else (PAL[0] if q[3] else CLEAR) for q in row] for row in f]
        for i,direction in enumerate(('e','se','s','sw','w','nw','n','ne'),16):
            export(f'map-v4-arrow-{route}-{direction}',[tint(cells[i])],'map',route=route,source_slot=i)
        for direction,i in (('h',13),('v',14),('ne',15),('se',31)):
            mono=[[color if q[3] else CLEAR for q in row] for row in cells[i]]
            export(f'map-v4-preview-{route}-{direction}',[mono],'map',route=route,monochrome=True,source_slot=i)
        frames=[tint(cells[i]) for i in range(24,28)]
        entry=export(f'map-v4-destination-{route}',frames,'map',route=route,loop=True,suggested_fps=6,source_slots=[24,25,26,27])
        entry['unique_frames']=len({bytes(v for row in f for q in row for v in q) for f in frames})
        export(f'map-v4-route-{route}',[cells[28+'abc'.index(route)]],'map',route=route)
    _,_,p=read_png(board)
    p=sample(p,248,200,opaque=True)
    export('map-v4-board',[p],'map',note='바탕과 매듭·구름 테두리가 합쳐진 744x600 화면 영역')
    # 같은 생성 보드에서 테두리만 분리한다. 그림을 새로 만들지 않는다.
    border=[[q if x<24 or x>=224 or y<24 or y>=176 else CLEAR for x,q in enumerate(row)] for y,row in enumerate(p)]
    export('map-v4-border',[border],'map',inner_clear_rect=[24,24,200,152])
    return dict(source_grid=[8,4],cell_shape='square',cell_frame_size=[12,12],board_frame_size=[248,200],route_colors=dict(a='#82BB9D',b='#E85C34',c='#FDC749'),directions_image_coordinates='e,se,s,sw,w,nw,n,ne; y downward')


def gm_assets(atlas,ui):
    _,_,p=read_png(atlas)
    raw=[components(sample(s,48,48),largest=True) for s in slots(p,6,7)]
    for row,(name,count,loop) in enumerate((('idle',4,True),('talk',4,True),('laugh',4,True),('tile-adjust',6,False),('piece-control',6,False),('pair-seal',6,False),('warning',4,True))):
        frames=[]
        for s in raw[row*6:row*6+count]:
            out=blank(48,48)
            cropped=trim(s)
            paste(out,cropped,(48-len(cropped[0]))//2,48-len(cropped))
            frames.append(out)
        export('gm-v4-'+name,frames,'gm',loop=loop,suggested_fps=6,source_row=row,baseline_y=47)
    _,_,p=read_png(ui)
    raw=slots(p,3,3)
    for i,name,inset,opacity in ((0,'event-panel',16,192),(1,'speech-bubble',8,255)):
        s=trim(components(sample(raw[i],96,96),largest=True))
        panel=sample(s,48,48)
        export('gm-v4-'+name,[panel],'gm',nine_slice_insets=[inset]*4,render_opacity=opacity,texture_alpha=[0,255],note='반투명은 통합 시 전체 패널 opacity 192로 설정. PNG 자체에는 중간 알파 없음.' if opacity<255 else '말풍선 꼬리는 별도 리소스')
    for i,name in ((2,'speech-tail'),(3,'icon-tile-adjust'),(4,'icon-piece-move'),(5,'icon-pair-seal'),(6,'icon-probability'),(7,'icon-reward'),(8,'mask-badge')):
        side=12 if i==2 else 24
        s=trim(components(sample(raw[i],96,96)))
        export('gm-v4-'+name,[components(sample(s,side,side))],'gm',source_slot=i)
    return dict(avatar_source_grid=[6,7],frame_size=[48,48],baseline_y=47,unused_source_cels=8,panel_opacity_policy='binary texture alpha; render event panel at 192/255 after integration; game code untouched')


def main():
    generation=json.loads((REVIEW/'world-v4-generation.json').read_text(encoding='utf-8-sig'))
    sources={}
    for g in generation['generations']:
        src=Path(g['generated_path'])
        dest=ROOT/g['project_copy']
        if dest.exists():
            raise FileExistsError(dest)
        shutil.copyfile(src,dest)
        sources[g['kind']]=dest
        g['source_size']=list(read_png(dest)[:2])
        g['sha256']=hashlib.sha256(dest.read_bytes()).hexdigest()
    flame=flame_assets(sources['flame'])
    map_meta=map_assets(sources['map'],sources['board'])
    gm=gm_assets(sources['gm'],sources['ui'])
    manifest=dict(schema=4,task='B: score flame expansion, map, gaksital game master',generator='built-in image_gen; source crop, nearest/majority downsample, fixed palette, alpha threshold, frame alignment and sheet assembly only',palette='palette.json',alpha=[0,255],display_scale=3,filter='nearest',sources=generation,source_pngs_are_not_runtime_assets=True,source_pngs_excluded_from_palette_alpha_metrics=True,flame=flame,map=map_meta,gm=gm,resources=ENTRIES,review_sheets=['docs/art-review/flame-v5x-sheet.png','docs/art-review/flame-v5x-compare.png','docs/art-review/map-v4-sheet.png','docs/art-review/gm-v4-sheet.png'],aesthetic_verdict=None,game_execution=False,tests_executed=False,committed=False)
    text_new(DEST/'manifest-v4-world.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    total=sum(e['frames'] for e in ENTRIES)
    print(json.dumps(dict(sprite_files=len(ENTRIES),frames=total,outside_palette=sum(e['outside_palette'] for e in ENTRIES),partial_alpha_pixels=sum(e['partial_alpha_pixels'] for e in ENTRIES),number_region_different_pixels=sum(e['different_pixels'] for e in NUMERIC.values()),groups=dict(Counter(e['group'] for e in ENTRIES)),loop_metrics=LOOPS),ensure_ascii=False))


if __name__=='__main__':
    main()
