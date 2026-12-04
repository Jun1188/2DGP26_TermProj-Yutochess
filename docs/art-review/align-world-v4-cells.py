"""이번 작업의 초안을 보존하고 생성된 여섯 칸의 윤곽 크기를 통일한다."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('world_v4',HERE/'process-world-v4.py')
world=importlib.util.module_from_spec(spec)
spec.loader.exec_module(world)
draft=world.DEST/'world-v4-drafts'
draft.mkdir(exist_ok=False)
manifest=world.DEST/'manifest-v4-world.json'
m=json.loads(manifest.read_text(encoding='utf-8-sig'))
archived=[]
for name in ('normal','start','center','corner','gate-finish','wall'):
    path=world.DEST/f'map-v4-cell-{name}.png'
    _,_,pixels=world.read_png(path)
    tile=world.sample(world.trim(pixels),12,12)
    backup=draft/path.name
    shutil.move(str(path),str(backup))
    e=world.export(path.stem,[tile],'map',source_slot=('normal','start','center','corner','gate-finish','wall').index(name),opaque_bounds=[0,0,12,12])
    m['resources']=[e if old['file']==e['file'] else old for old in m['resources']]
    archived.append(dict(file=backup.relative_to(world.ROOT).as_posix(),bytes=backup.stat().st_size,reason='이번 작업의 최초 12x12 캔버스 초안. 정렬 전 생성 결과 보존.'))
sheet=HERE/'map-v4-sheet.png'
backup=draft/'map-v4-sheet-first-draft.png'
shutil.move(str(sheet),str(backup))
archived.append(dict(file=backup.relative_to(world.ROOT).as_posix(),bytes=backup.stat().st_size,reason='실제 칸 윤곽 통일 전 리뷰 시트 초안 보존.'))
backup=draft/'manifest-v4-world-first-draft.json'
shutil.move(str(manifest),str(backup))
archived.append(dict(file=backup.relative_to(world.ROOT).as_posix(),bytes=backup.stat().st_size,reason='최초 출력 manifest 보존. 최종본은 상위 폴더 manifest-v4-world.json.'))
m['map']['cell_opaque_bounds']=[0,0,12,12]
m['preserved_task_drafts']=archived
world.text_new(manifest,json.dumps(m,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(dict(cell_files=6,opaque_bounds=[0,0,12,12],preserved_task_drafts=archived),ensure_ascii=False))
