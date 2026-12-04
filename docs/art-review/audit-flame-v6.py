"""v6 PNG 정적 수치. 게임·재생 테스트는 실행하지 않는다."""
from collections import Counter, deque
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'run-test'))
from process_flame_sheet import read_png
D=ROOT/'docs/detailed-design/assets/pixel-v2'
R=ROOT/'docs/art-review'
PALETTE={tuple(bytes.fromhex(c[1:])) for c in json.loads((D/'palette.json').read_text(encoding='utf-8-sig'))['colors']}

def components(points):
    todo=set(points)
    sizes=[]
    while todo:
        start=todo.pop()
        work=deque([start])
        n=1
        while work:
            x,y=work.popleft()
            for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if q in todo:
                    todo.remove(q)
                    work.append(q)
                    n+=1
        sizes.append(n)
    return sorted(sizes,reverse=True)

def changed(a,b):
    return sum(p!=q for ra,rb in zip(a,b) for p,q in zip(ra,rb))

records={}
allframes={}
for path in sorted(D.glob('scoremorph-v6-*.png')):
    w,h,pixels=read_png(path)
    kind=path.name.split('-')[2]
    body=(2,70,74) if kind=='yut' else (232,92,52)
    _,_,ref=read_png(D/f'scoremorph-v6-{kind}-box.png')
    fs=[[r[k*56:(k+1)*56] for r in pixels] for k in range(w//56)]
    allframes[path.name]=fs
    items=[]
    for f in fs:
        opaque={(x,y) for y,r in enumerate(f) for x,p in enumerate(r) if p[3]}
        top=min(y for x,y in opaque)
        end_pixels=[(x,y) for x,y in opaque if sum(q in opaque for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)))<2]
        band=max(sum(a[3] and b[3] and a[:3]!=b[:3] for a,b in zip(f[y-1],f[y])) for y in range(1,39))/48
        lower45=sum(p[3]>0 and p[:3]!=body for y,row in enumerate(f) if 32-(32-top)*.45<=y<38 for p in row)
        widths=[]
        if '-burn-' in path.name:
            tops={x:min(y for xx,y in opaque if xx==x) for x in range(4,52)}
            split1=max(range(17,26),key=tops.get)
            split2=max(range(37,46),key=tops.get)
            for left,right in ((4,split1+1),(split1+1,split2+1),(split2+1,52)):
                peak=min(y for x,y in opaque if left<=x<right)
                y=(peak+32)//2
                widths.append(sum(f[y][x][3]>0 for x in range(left,right)))
        items.append(dict(top=top,flame_height=max(0,32-top),opaque_pixels=len(opaque),
            components=components(opaque),one_neighbor_pixels=end_pixels,
            overhang_any_height=sum(x<4 or x>=52 for x,y in opaque),
            number_area_diff=sum(f[y][x]!=ref[y][x] for y in range(38,54) for x in range(6,50)),
            number_area_nonbody=sum(f[y][x]!=(body+(255,)) for y in range(38,54) for x in range(6,50)),
            lower45_nonbody=lower45,
            palette_outside=sum(p[3]>0 and p[:3] not in PALETTE for row in f for p in row),
            partial_alpha=sum(p[3] not in (0,255) for row in f for p in row),
            horizontal_color_change=band,tongue_midheight_widths=widths))
    diffs=[changed(fs[k],fs[(k+1)%len(fs)]) for k in range(len(fs))] if len(fs)>1 else []
    records[path.name]=dict(size=[w,h],frames=len(fs),per_frame=items,
        transition_changed_pixels=diffs,loop_ratio=(diffs[-1]/max(diffs[:-1])) if len(diffs)>1 and max(diffs[:-1]) else None)

continuity={}
for kind in ('yut','cell'):
    for tier in (1,2,3):
        stem=f'scoremorph-v6-{kind}-'
        box=allframes[stem+'box.png'][0]
        ignite=allframes[stem+f'ignite-t{tier}.png']
        burn=allframes[stem+f'burn-t{tier}.png']
        settle=allframes[stem+f'settle-t{tier}.png']
        continuity[f'{kind}-t{tier}']=dict(box_to_ignite=changed(box,ignite[0]),
            ignite_to_burn=changed(ignite[-1],burn[0]),burn_to_settle=changed(burn[-1],settle[0]),
            settle_to_box=changed(settle[-1],box))
flat=[f for r in records.values() for f in r['per_frame']]
summary=dict(files=len(records),frames=len(flat),max_horizontal_color_change=max(f['horizontal_color_change'] for f in flat),
    overhang_any_height=sum(f['overhang_any_height'] for f in flat),
    number_area_diff=sum(f['number_area_diff'] for f in flat),
    number_area_nonbody=sum(f['number_area_nonbody'] for f in flat),
    lower45_nonbody=sum(f['lower45_nonbody'] for f in flat),
    palette_outside=sum(f['palette_outside'] for f in flat),
    partial_alpha=sum(f['partial_alpha'] for f in flat),
    max_components=max(len(f['components']) for f in flat),
    one_neighbor_pixels=sum(len(f['one_neighbor_pixels']) for f in flat),
    tongue_midheight_min=min(w for f in flat for w in f['tongue_midheight_widths']))
output=dict(method='PNG static measurements; existing check_scorebox.py separately maps v6 paths',summary=summary,continuity=continuity,files=records)
(R/'flame-v6-metrics.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8-sig')
manifest_path=D/'manifest-flame-v6.json'
manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
manifest.update(acceptance=summary,continuity=continuity,metrics_file='docs/art-review/flame-v6-metrics.json',
    prompt_file='docs/art-review/flame-v6-prompt.md',review_file='docs/art-review/flame-v6.md',
    sheet_file='docs/art-review/flame-v6-sheet.png',preview_file='docs/art-review/flame-v6-preview.png',
    source_box='docs/detailed-design/assets/pixel-v2/scoremorph-v5-yut-box.png',
    source_box_note='Calm silhouette retained; cell palette remapped; generated flame sampled above fixed number area.',
    burn_height_px=[14,21,28],palettes={'yut':['#02464A','#82BB9D','#ABE2B9'],'cell':['#E85C34','#CFA24C','#FDC749']},
    measured_loop_ratios={k:r['loop_ratio'] for k,r in records.items() if '-burn-' in k})
manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8-sig')
print(json.dumps(summary))
print('burn loop ratios:',{k:r['loop_ratio'] for k,r in records.items() if '-burn-' in k})

