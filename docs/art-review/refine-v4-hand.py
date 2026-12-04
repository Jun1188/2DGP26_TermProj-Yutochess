import sys
sys.dont_write_bytecode=True
import importlib.util,json,hashlib
from pathlib import Path
p=Path('docs/art-review/process-v4-hand.py')
spec=importlib.util.spec_from_file_location('handpost',p)
a=importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)
mp=a.PIXEL/'manifest-v4-hand.json'
m=json.loads(mp.read_text(encoding='utf-8-sig'))
original={r['path']:r for r in m['assets']}
def owned(path):
    key=path.relative_to(a.ROOT).as_posix()
    if path.exists() and key in original:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=original[key]['sha256']:
            raise RuntimeError('중간 변경 발견: '+key)
    elif path.exists() and path not in (mp,a.REVIEW/'v4-hand-files.md'):
        raise RuntimeError('이번 생성물 외 파일 보존: '+key)
a.fresh=owned
for kind in ('buttons','banners'):
    _,_,px=a.read_png(a.SOURCE/(kind+'-generated.png'))
    if kind=='buttons':
        fs,boxes=a.frames_from(px,4,3,(19,9),cleanup=1,row_shared=True)
        for r,state in enumerate(('normal','hot','disabled')):
            for c,action in enumerate(('select','reroll','lock','unlock')):
                name='v4-hand-btn-'+action+('' if state=='normal' else '-'+state)+'.png'
                meta=original['docs/detailed-design/assets/pixel-v2/'+name]
                a.save(name,[fs[r*4+c]],'pixel',extra=dict(source_id=kind,label_baked=False,label_ko=meta['label_ko'],label_rect_native=[8,2,9,5],source_crop_in_cell=boxes[r]))
    else:
        fs,boxes=a.frames_from(px,6,6,(96,24),row_shared=True)
        for r in range(6):
            mode,tier=('current' if r<3 else 'recommended'),r%3+1
            seq=fs[r*6:(r+1)*6]
            a.save(f'v4-combo-{mode}-g{tier}-enter.png',seq,'pixel',fps=15,extra=dict(source_id=kind,anchor_native=[48,12],source_crop_in_cell=boxes[r],text_overlay_after_frame=2,text_rect_final_native=[17,6,62,12]))
            a.save(f'v4-combo-{mode}-g{tier}.png',[seq[-1]],'pixel',nine=[17,6,17,6],extra=dict(source_id=kind,text_baked=False))
_,_,px=a.read_png(a.SOURCE/'reels-generated.png')
w,h=len(px[0]),len(px)
cell=a.rect(px,[7*w//8,h//2,w,h])
area=a.rect(cell,[int(len(cell[0])*.14),int(len(cell)*.2),int(len(cell[0])*.86),int(len(cell)*.88)])
for row in area:
    for x,p in enumerate(row):
        if p[3]<220 or not(p[0]>p[2]*1.5 and p[0]>75):row[x]=a.CLEAR
icon=a.reduced(a.rect(area,a.bbox(area)),(12,12))
a.remove_specks(icon)
a.save('v4-icon-joker-knot.png',[icon],'pixel',extra=dict(source_id='reels',shared_hand_and_slot=False))
changes={r['path']:r for r in a.ASSETS}
m['assets']=[changes.get(r['path'],r) for r in m['assets']]
m['postprocess'].append('buttons and banners use independent shared crop per animation/state row')
a.json_new(mp,m)
a.ASSETS=m['assets']
a.make_review_data(m)
print('정렬 갱신:',len(changes),'파일; 최종 PNG:',len(m['assets']))