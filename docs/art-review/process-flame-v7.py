"""모델 원화만 재표본화한다. 윤곽·색 면을 새로 그리지 않는다."""
from collections import Counter
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'run-test'))
from process_flame_sheet import read_png, write_png
import check_scorebox

R = ROOT / 'docs/art-review'
D = ROOT / 'docs/detailed-design/assets/pixel-v2'
SOURCE = R / 'sources/flame-v7-generated-final.png'
spec = importlib.util.spec_from_file_location('v6_postprocess', R / 'process-flame-v6.py')
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
CLEAR, RAMPS = old.CLEAR, old.RAMPS
HEIGHTS = (16, 24, 30)


def save(path, frame):
    write_png(path, len(frame[0]), len(frame), frame)


def source_poses():
    w, h, pixels = read_png(SOURCE)
    poses, crops = [], []
    for i in range(8):
        x0, x1 = i % 4 * w // 4, (i % 4 + 1) * w // 4
        y0, y1 = i // 4 * h // 2, (i // 4 + 1) * h // 2
        cell = [row[x0:x1] for row in pixels[y0:y1]]
        body = old.largest_component({(x,y) for y,row in enumerate(cell) for x,p in enumerate(row) if old.foreground(p)})
        bottom = max(y for x,y in body) + 1
        probe = bottom - (y1-y0)//8
        row = [x for x,y in body if y == probe]
        left, right = min(row), max(row)+1
        top = min(y for x,y in body)
        # 마지막 색 면 아래까지 원화를 남겨 숫자 영역과 단색 안에서 연결한다.
        bright = [y for y in range(top,bottom) if sum((x,y) in body and old.tone(cell[y][x]) > 0 for x in range(left,right)) >= 4]
        seam = max(bright) + 5
        poses.append((cell,body,left,right,top,seam))
        crops.append(dict(cell=[x0,y0,x1,y1], body_x=[left,right], top=top, seam=seam, bottom=bottom))
    return poses, crops


def sample(pose, rise, box, color_rise=None):
    if rise == 0:
        return [row[:] for row in box]
    cell, body, left, right, top, seam = pose
    frame = [row[:] for row in box]
    start = 32-rise
    color_start = 32-(rise if color_rise is None else color_rise)
    for y in range(start,38):
        sy = top + (y-start+.5)*(seam-top)/(38-start)
        for x in range(4,52):
            sx = left+(x-4+.5)*(right-left)/48
            samples = []
            color_samples = []
            color_y = top + (y-color_start+.5)*(seam-top)/(38-color_start)
            for dy in (-.3,0,.3):
                for dx in (-.3,0,.3):
                    px = round(sx+dx*(right-left)/48)
                    py = round(sy+dy*(seam-top)/(38-start))
                    samples.append(old.tone(cell[py][px]) if (px,py) in body else -1)
                    cy = round(color_y+dy*(seam-top)/(38-color_start))
                    color_samples.append(old.tone(cell[cy][px]) if (px,cy) in body else 0)
            tone = Counter(samples).most_common(1)[0][0]
            if tone >= 0 and color_rise is not None and color_rise != rise:
                tone = Counter(color_samples).most_common(1)[0][0]
            frame[y][x] = RAMPS['yut'][tone] if tone >= 0 else CLEAR
    # 축소로 생긴 1픽셀 돌기만 제거한다. 2픽셀 끝은 남긴다.
    return old.remove_alpha_spurs(frame)


def difference(a,b):
    return sum(p!=q for ra,rb in zip(a,b) for p,q in zip(ra,rb))


def main():
    poses,crops = source_poses()
    _,_,base = read_png(D/'scoremorph-v5-yut-box.png')
    animations,entries = {},{}
    # 생성 포즈를 왕복한다. 마지막에서 처음도 같은 이웃 포즈 쌍이다.
    order = [0,1,2,3,4,3,2,1]
    for kind in RAMPS:
        box = old.recolor(base,kind)
        animations[kind,'box',0] = [box]
        for tier,height in enumerate(HEIGHTS,1):
            burn = [old.recolor(sample(poses[i],height,base),kind) for i in order]
            ignite = [old.recolor(sample(poses[order[0]],round(height*p),base,height),kind) for p in (0,.15,.35,.58,.8,1)]
            settle = [old.recolor(sample(poses[order[-1]],round(height*p),base,height),kind) for p in (1,.8,.58,.35,.15,0)]
            for phase,fs in (('ignite',ignite),('burn',burn),('settle',settle)):
                animations[kind,phase,tier] = fs
    for (kind,phase,tier),fs in animations.items():
        name=f'scoremorph-v7-{kind}-{phase}'+(f'-t{tier}' if tier else '')+'.png'
        save(D/name,[sum(rows,[]) for rows in zip(*fs)])
        entries[name]=dict(frame_size=[56,56], frames=len(fs), fps=10 if phase=='burn' else 16 if tier else 0,
            loop=phase=='burn', pivot=[28,0], number_area=[6,38,44,16],sha256=hashlib.sha256((D/name).read_bytes()).hexdigest())
    rows=[(kind,phase,tier) for kind in RAMPS for tier in (1,2,3) for phase in ('ignite','burn','settle')]
    sheet=[[CLEAR]*448 for _ in range(56*len(rows))]
    for r,key in enumerate(rows):
        for c,f in enumerate(animations[key]):
            for y,row in enumerate(f):
                sheet[r*56+y][c*56:(c+1)*56]=row
    save(R/'flame-v7-sheet.png',old.scaled_preview(sheet))
    # v2.1은 원본 이미지를 잘라 비교한다.
    w2,h2,v2=read_png(R/'flame-v2-sheet.png')
    _,_,v6=read_png(R/'flame-v6-preview.png')
    bg=(14,16,26,255)
    preview=[[bg]*1248 for _ in range(612)]
    for y,row in enumerate(v6):
        preview[54+y][432:432+len(row)]=row
    # v2.1 각 행의 첫 스프라이트를 3배 실측 그대로 싣는다.
    for tier in range(3):
        for kind,y0,xoff in (('yut',tier*216,24),('cell',(tier+3)*216,216)):
            tile=[row[24:192] for row in v2[y0:y0+192]]
            for y,row in enumerate(tile):
                preview[54+tier*168+y][xoff:xoff+len(row)]=row
    for tier in (1,2,3):
        for kind,left,text,atlas_name in (('yut',864,'×3','digits-cream.png'),('cell',1056,'21600','digits-ink.png')):
            frame=[row[:] for row in animations[kind,'burn',tier][2]]
            _,gh,atlas=read_png(D/atlas_name)
            tx=28-len(text)*4
            for char in text:
                sx='0123456789×+-,.'.index(char)*8
                for y in range(gh):
                    for x in range(8):
                        p=atlas[y][sx+x]
                        if p[3]: frame[40+y][tx+x]=p
                tx+=8
            scaled=old.scaled_preview(frame)
            for y,row in enumerate(scaled):
                preview[54+(tier-1)*168+y][left:left+168]=row
    save(R/'flame-v7-preview.png',preview)
    # 기존 검사기를 수정하지 않고 입력 파일만 v7로 연결한다.
    real_frames=check_scorebox.frames
    outputs=[]
    for phase in ('ignite','burn','settle'):
        def mapped(path):
            name=path.stem.split('-')
            kind,tier=name[1],int(name[2][1:])
            target=f'scoremorph-v7-{kind}-box.png' if tier==0 else f'scoremorph-v7-{kind}-{phase}-t{tier}.png'
            return real_frames(D/target)
        check_scorebox.frames=mapped
        capture=io.StringIO()
        with contextlib.redirect_stdout(capture):
            check_scorebox.main()
        outputs.append(phase+'\n'+capture.getvalue())
    check_scorebox.frames=real_frames
    output='\n'.join(outputs)
    (R/'flame-v7-check-scorebox.txt').write_text(output,encoding='utf-8-sig')
    records={}
    palette={tuple(bytes.fromhex(c[1:])) for c in json.loads((D/'palette.json').read_text(encoding='utf-8-sig'))['colors']}
    for (kind,phase,tier),fs in animations.items():
        items=[]
        body=RAMPS[kind][0]
        ref=animations[kind,'box',0][0]
        for f in fs:
            opaque={(x,y) for y,row in enumerate(f) for x,p in enumerate(row) if p[3]}
            changes=[sum(a[3]>0 and b[3]>0 and a[:3]!=b[:3] for a,b in zip(f[y-1],f[y])) for y in range(1,56)]
            components=[]
            todo=set(opaque)
            while todo:
                group=old.largest_component(todo)
                components.append(len(group))
                todo-=group
            items.append(dict(top=min(y for x,y in opaque),number_area_diff=sum(f[y][x]!=ref[y][x] for y in range(38,54) for x in range(6,50)),
                number_area_nonbody=sum(f[y][x]!=body for y in range(38,54) for x in range(6,50)),
                overhang_any_height=sum(x<4 or x>=52 for x,y in opaque),
                palette_outside=sum(p[3]>0 and p[:3] not in palette for row in f for p in row),
                partial_alpha=sum(p[3] not in (0,255) for row in f for p in row),
                one_neighbor_pixels=sum(sum(q in opaque for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)))<2 for x,y in opaque),
                components=components,max_changed_row_pixels=max(changes),horizontal_color_change=max(changes)/48,
                horizontal_color_change_over_number_width=max(changes)/44))
        diffs=[difference(fs[i],fs[(i+1)%len(fs)]) for i in range(len(fs))] if len(fs)>1 else []
        records[f'{kind}-{phase}-t{tier}']=dict(per_frame=items,adjacent_changed_pixels=diffs,loop_seam_ratio=diffs[-1]/max(diffs[:-1]) if len(diffs)>1 and max(diffs[:-1]) else None)
    flat=[f for r in records.values() for f in r['per_frame']]
    summary=dict(files=len(entries),frames=len(flat),max_horizontal_color_change=max(f['horizontal_color_change'] for f in flat),
        max_horizontal_color_change_over_number_width=max(f['horizontal_color_change_over_number_width'] for f in flat),
        max_components=max(len(f['components']) for f in flat),
        **{key:sum(f[key] for f in flat) for key in ('overhang_any_height','number_area_diff','number_area_nonbody','palette_outside','partial_alpha','one_neighbor_pixels')})
    continuity={}
    for kind in RAMPS:
        for tier in (1,2,3):
            box=animations[kind,'box',0][0]
            a,b,c=(animations[kind,phase,tier] for phase in ('ignite','burn','settle'))
            continuity[f'{kind}-t{tier}']=dict(box_to_ignite=difference(box,a[0]),ignite_to_burn=difference(a[-1],b[0]),burn_to_settle=difference(b[-1],c[0]),settle_to_box=difference(c[-1],box))
    metrics=dict(summary=summary,files=records,continuity=continuity)
    (R/'flame-v7-metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8-sig')
    manifest=dict(schema='yutochess.scoremorph.v7',generator='built-in imagegen',source=str(SOURCE.relative_to(ROOT)),source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        source_crops=crops,generated_pose_order=order,entries=entries,display_scale=3,filter='nearest',sheet_row_order=rows,
        number_area_bottom_left=[6,2,44,16],number_area_top_left=[6,38,44,16],
        references=['docs/art-review/flame-v2-sheet.png','docs/art-review/flame-v6-preview.png','run-test/assets/yut-card-back.png'],
        postprocess='Palette/alpha cleanup, largest component, 3x3 modal downsample, registration to 48px body, lower anchored vertical scaling. Ignite/settle resample silhouette at changing height but colors at full height to avoid compressed horizontal bands. Isolated spur removal, existing calm box copied below y38. No procedural outline or color-surface drawing.',
        animation_origin='Five generated burn poses in reciprocal 8-frame sequence; ignite/settle resample generated endpoint at 6 heights.',
        rise_above_y32_px=HEIGHTS,acceptance=summary,continuity=continuity,check_scorebox_output=output,
        check_scorebox_note='Original checker uses 48x18, all-height 48px overhang and actual 44x16 area measured separately.',
        palettes={'yut':['#02464A','#82BB9D','#ABE2B9'],'cell':['#E85C34','#CFA24C','#FDC749']},
        visual_judgement=dict(result='pass',scope='static silhouette and color design',reason='Three tapered bent tongues read as fire; no rounded tentacle caps or foam.'),
        height_note=dict(requested_frame_percent=[40,60,80],literal_height_px=[22,34,45],
            measured_above_number_area_px=[22,30,36],measured_total_silhouette_px=[40,48,54],
            status='Height percentage reference remains unconfirmed; literal 45px above y38 conflicts with fixed number area and 56px frame. Geometry capped with 2px top margin.'),
        prompt_file='docs/art-review/flame-v7-prompt.md',metrics_file='docs/art-review/flame-v7-metrics.json',sheet_file='docs/art-review/flame-v7-sheet.png',preview_file='docs/art-review/flame-v7-preview.png',
        game_run=False,game_tests_run=False,build_run=False,playback_verified=False)
    (D/'manifest-flame-v7.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8-sig')
    print(output)
    print(json.dumps(summary))
    print('loop:',{k:v['loop_seam_ratio'] for k,v in records.items() if '-burn-' in k})


if __name__=='__main__':
    main()
