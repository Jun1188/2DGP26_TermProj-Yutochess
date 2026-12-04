"""모델 원화의 축소·팔레트 정리·정렬. 실루엣을 코드로 그리지 않는다."""
from collections import Counter, deque
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'run-test'))
from process_flame_sheet import read_png, write_png
import check_scorebox

ASSETS = ROOT / 'docs/detailed-design/assets/pixel-v2'
REVIEW = ROOT / 'docs/art-review'
SOURCE = REVIEW / 'sources/flame-v6-generated.png'
CLEAR = (0, 0, 0, 0)
RAMPS = {
    'yut': ((2, 70, 74, 255), (130, 187, 157, 255), (171, 226, 185, 255)),
    'cell': ((232, 92, 52, 255), (207, 162, 76, 255), (253, 199, 73, 255)),
}

def save(path, pixels):
    write_png(path, len(pixels[0]), len(pixels), pixels)

def largest_component(points):
    pending = set(points)
    groups = []
    while pending:
        start = pending.pop()
        group, todo = {start}, deque([start])
        while todo:
            x, y = todo.popleft()
            for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if q in pending:
                    pending.remove(q)
                    group.add(q)
                    todo.append(q)
        groups.append(group)
    return max(groups, key=len)

def tone(p):
    return min(range(3), key=lambda i: sum((p[c] - RAMPS['yut'][i][c]) ** 2 for c in range(3)))

def foreground(p):
    return p[3]>=192 and min(sum((p[c]-color[c])**2 for c in range(3)) for color in RAMPS['yut'])<70**2

def remove_alpha_spurs(frame):
    # 축소 과정에서 생긴 한 점짜리 돌기만 배경으로 제거한다.
    while True:
        opaque={(x,y) for y,row in enumerate(frame) for x,p in enumerate(row) if p[3]}
        noise=[(x,y) for x,y in opaque if y<38 and sum(q in opaque for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)))<2]
        if not noise:
            return frame
        for x,y in noise:
            frame[y][x]=CLEAR

def load_source():
    width, height, pixels = read_png(SOURCE)
    result, crops = [], []
    for index in range(8):
        x0, x1 = index%4*width//4, (index%4+1)*width//4
        y0, y1 = index//4*height//2, (index//4+1)*height//2
        cell = [r[x0:x1] for r in pixels[y0:y1]]
        body = largest_component({(x,y) for y,row in enumerate(cell) for x,p in enumerate(row) if foreground(p)})
        bottom = max(y for x,y in body)+1
        mid = bottom - (y1-y0)//6
        row = [x for x,y in body if y==mid]
        left, right = min(row), max(row)+1
        top = min(y for x,y in body)
        seam = bottom-(right-left)/2
        crops.append(dict(cell=[x0,y0,x1,y1], body_x=[left,right], top=top, seam=seam, bottom=bottom))
        result.append((cell,body,left,right,top,seam))
    return result, crops

def scaled_upper(source, height, box):
    if not height:
        return [r[:] for r in box]
    cell, body, left, right, top, seam = source
    result = [r[:] for r in box]
    # 모델 원화의 윗부분을 아래쪽 기준으로 축소한다. 윤곽을 덧그리지 않는다.
    for y in range(32-height,38):
        sy = (top + (y-(32-height)+.5)*(seam-top)/height if y<32
              else seam+(y-32+.5)*(right-left)/48)
        for x in range(4,52):
            sx = left+(x-4+.5)*(right-left)/48
            samples = []
            for dy in (-1/3,0,1/3):
                for dx in (-1/3,0,1/3):
                    px=round(sx+dx*(right-left)/48)
                    py=round(sy+dy*((seam-top)/height if y<32 else (right-left)/48))
                    samples.append(tone(cell[py][px]) if (px,py) in body else -1)
            value = Counter(samples).most_common(1)[0][0]
            result[y][x] = RAMPS['yut'][value] if value>=0 else CLEAR
    result[38:] = [r[:] for r in box[38:]]
    return remove_alpha_spurs(result)

def recolor(frame, kind):
    lookup = dict(zip(RAMPS['yut'], RAMPS[kind]))
    return [[lookup.get(p,p) for p in row] for row in frame]

def scaled_preview(pixels, scale=3, background=(14,16,26,255)):
    return [[p if p[3] else background for p in row for _ in range(scale)] for row in pixels for _ in range(scale)]

def main():
    source, crops = load_source()
    _,_,base = read_png(ASSETS/'scoremorph-v5-yut-box.png')
    animations, entries = {}, {}
    for kind in RAMPS:
        box = recolor(base,kind)
        animations[kind,'box',0] = [box]
        for tier,height in enumerate((14,21,28),1):
            burn = [recolor(scaled_upper(s,height,base),kind) for s in source]
            ignite = [recolor(scaled_upper(source[0],round(height*p),base),kind) for p in (0,.15,.35,.58,.8,1)]
            settle = [recolor(scaled_upper(source[-1],round(height*p),base),kind) for p in (1,.8,.58,.35,.15,0)]
            for phase,frames in (('burn',burn),('ignite',ignite),('settle',settle)):
                animations[kind,phase,tier] = frames
    for (kind,phase,tier),fs in animations.items():
        name = f'scoremorph-v6-{kind}-{phase}'+(f'-t{tier}' if tier else '')+'.png'
        pixels = [sum(rows,[]) for rows in zip(*fs)]
        save(ASSETS/name,pixels)
        entries[name] = dict(frame_size=[56,56],frames=len(fs),fps=10 if phase=='burn' else 16 if tier else 0,
                            loop=phase=='burn',pivot=[28,0],number_area=[6,38,44,16],
                            sha256=hashlib.sha256((ASSETS/name).read_bytes()).hexdigest())

    rows = [(kind,phase,tier) for kind in RAMPS for tier in (1,2,3) for phase in ('ignite','burn','settle')]
    sheet = [[CLEAR]*(56*8) for _ in range(56*len(rows))]
    for r,key in enumerate(rows):
        for c,f in enumerate(animations[key]):
            for y,row in enumerate(f):
                sheet[r*56+y][c*56:(c+1)*56] = row
    save(REVIEW/'flame-v6-sheet.png',scaled_preview(sheet))
    # 기존 숫자 아틀라스를 합성한 실제 크기 3배의 정적 시안이다.
    canvas = [[(14,16,26,255)]*128 for _ in range(56*3)]
    for r,tier in enumerate((1,2,3)):
        for kind,left,text,atlas_name in (('yut',4,'×3','digits-cream.png'),('cell',68,'21600','digits-ink.png')):
            frame = animations[kind,'burn',tier][2]
            for y,row in enumerate(frame):
                for x,p in enumerate(row):
                    if p[3]: canvas[r*56+y][left+x]=p
            _,gh,atlas = read_png(ASSETS/atlas_name)
            tx = left+28-len(text)*4
            for char in text:
                sx = '0123456789×+-,.'.index(char)*8
                for y in range(gh):
                    for x in range(8):
                        p=atlas[y][sx+x]
                        if p[3]: canvas[r*56+40+y][tx+x]=p
                tx+=8
    save(REVIEW/'flame-v6-preview.png',scaled_preview(canvas))

    # 기존 검사기는 수정하지 않고 입력 경로만 메모리에서 v6로 연결한다.
    real_frames = check_scorebox.frames
    outputs = []
    for phase in ('ignite','burn','settle'):
        def mapped(path):
            name = path.stem.split('-')
            kind,tier = name[1],int(name[2][1:])
            target = f'scoremorph-v6-{kind}-box.png' if tier==0 else f'scoremorph-v6-{kind}-{phase}-t{tier}.png'
            return real_frames(ASSETS/target)
        check_scorebox.frames=mapped
        capture=io.StringIO()
        with contextlib.redirect_stdout(capture):
            check_scorebox.main()
        outputs.append(phase+'\n'+capture.getvalue())
    check_scorebox.frames=real_frames
    output='\n'.join(outputs)
    (REVIEW/'flame-v6-check-scorebox.txt').write_text(output,encoding='utf-8-sig')
    print(output)
    manifest=dict(schema='yutochess.scoremorph.v6',generator='built-in imagegen',source=str(SOURCE.relative_to(ROOT)),
        source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),source_crops=crops,
        references=['docs/art-review/flame-v5-preview.png','docs/art-review/flame-v2-sheet.png','run-test/assets/yut-card-back.png'],
        entries=entries,display_scale=3,filter='nearest',sheet_row_order=[list(k) for k in rows],
        number_area_bottom_left=[6,2,44,16],number_area_top_left=[6,38,44,16],
        postprocess='alpha>=192 and palette distance<70; largest connected component; 3x3 modal area downsample; fixed palette; remove alpha spurs; lower-anchor vertical reduction; fixed previous calm box below y38',
        animation_origin='8 burn poses generated by model; ignite/settle are anchored vertical reductions of generated endpoints',
        check_scorebox_output=output,game_run=False,tests_run=False,playback_verified=False)
    (ASSETS/'manifest-flame-v6.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8-sig')

if __name__=='__main__':
    main()

