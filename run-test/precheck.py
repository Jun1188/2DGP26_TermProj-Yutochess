"""커밋 전 검사기 (사용자 요청 2026-12-07): 창 없이 테스트를 돌리고, 실제 버그와 '테스트 기대값만 낡은' 실패를 가른다.

실행:  run-test 폴더에서  python precheck.py            (정적 검사 + 전체 테스트)
       python precheck.py --static                       (정적 검사만, 몇 초)
       python precheck.py tests.test_ux_heuristics       (일부 모듈·테스트만)
끝 코드: 0 = 통과, 1 = 실패·오류 또는 정적 검사 문제.

왜 만들었나: 화면 검토 장면을 더하거나 의도한 UI 변경을 할 때, 게임은 맞는데 테스트에 박힌 기대값
(장면 이름별 예외, 좌표 Rect, 개수)이 낡아 실패하는 일이 되풀이됐다. 이 검사기는
1) 테스트가 부르는 장면 이름이 실제 검토 장면에 있는지, 파생 장면의 기준 장면이 있는지 미리 보고,
2) 테스트를 돌린 뒤 실패마다 '기대값 의심'(실패 줄에 상수·좌표·장면 이름이 박혀 있음)인지 표시하고,
   그 테스트 파일이 이번 변경 파일과 어떻게 엮이는지 함께 보여 준다.
'기대값 의심'도 버그일 수 있다. 바뀐 값이 이번 변경의 의도인지 확인한 뒤에만 기대값을 고친다.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCENE_NAME = re.compile(r"'(\d\d[a-z]?-[a-z0-9-]+)'")
# 기대값 의심: 실패 줄에 좌표 Rect, 두 자리 이상 숫자, 장면 이름, 인자 위치의 문자열 목록이 박혀 있다.
# left['rect'] 같은 사전 접근은 상수가 아니므로 제외한다.
LITERAL = re.compile(r"Rect\(|\b\d{2,}\b|'\d\d[a-z]?-[a-z0-9-]+'|[(,]\s*\[\s*'")


def read(path):
    with open(os.path.join(HERE, path), encoding='utf-8-sig') as f:
        return f.read()


def static_check():
    """테스트가 부르는 장면 이름과 검토 장면 정의를 대조한다. 실행 없이 소스만 읽는다."""
    source = read('ui_review_scenes.py')
    defined = set(re.findall(r"yield '([^']+)'", source))
    variants = dict(re.findall(r"tutorial\('([^']+)', '([^']+)'\)", source))
    defined |= set(variants)
    problems = []
    for variant, base in sorted(variants.items()):
        if base not in defined:
            problems.append(f"파생 장면 {variant}의 기준 장면 {base}가 없습니다.")
    for name in sorted(os.listdir(os.path.join(HERE, 'tests'))):
        if not name.endswith('.py'):
            continue
        for lineno, line in enumerate(read(os.path.join('tests', name)).splitlines(), 1):
            for scene in SCENE_NAME.findall(line):
                if scene not in defined:
                    problems.append(f"tests/{name}:{lineno} 장면 '{scene}'이 검토 장면에 없습니다(오타·이름 변경·삭제).")
    return problems, len(defined), len(variants)


def changed_files():
    """작업 트리·스테이지에서 바뀐 파일(커밋 전 변경). git이 없으면 빈 목록."""
    try:
        out = subprocess.run(['git', 'status', '--porcelain'], cwd=HERE, capture_output=True, text=True,
                             encoding='utf-8', errors='replace', check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [line[3:].strip().strip('"') for line in out.splitlines() if line.strip()]


def run_tests(names):
    fd, out = tempfile.mkstemp(suffix='.json', prefix='yut-precheck-')
    os.close(fd)
    env = dict(os.environ, PYTHONIOENCODING='utf-8', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    code = ("import sys, test_gui, unittest, json, os\n"
            "names = sys.argv[2:]\n"
            "if not names:\n"
            "    test_gui.worker(sys.argv[1])\n"
            "else:\n"
            "    os.chdir(test_gui.HERE)\n"
            "    suite = unittest.defaultTestLoader.loadTestsFromNames(names)\n"
            "    with open(os.devnull, 'w', encoding='utf-8') as sink:\n"
            "        result = unittest.TextTestRunner(stream=sink, resultclass=test_gui._JsonResult, verbosity=0).run(suite)\n"
            "    json.dump(dict(records=result.records, run=result.testsRun), open(sys.argv[1], 'w', encoding='utf-8'), ensure_ascii=False)\n")
    proc = subprocess.run([sys.executable, '-c', code, out, *names], cwd=HERE, env=env, capture_output=True,
                          text=True, encoding='utf-8', errors='replace')
    try:
        with open(out, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    finally:
        try:
            os.remove(out)
        except OSError:
            pass
    if data is None:
        print('테스트 실행기가 결과를 남기지 못했습니다.')
        print(proc.stderr[-3000:])
        sys.exit(1)
    return data


def classify(rec, changed):
    """실패 줄에 상수가 박혀 있으면 '기대값 의심'으로 본다. 판단의 출발점일 뿐 확정이 아니다."""
    line = rec.get('line', '')
    suspect = rec.get('kind') == 'FAIL' and bool(LITERAL.search(line))
    test_file = (rec.get('where') or '').split(':')[0].replace('\\', '/')
    touched = [c for c in changed if c.endswith('.py') and 'tests/' not in c.replace('\\', '/')]
    note = ('기대값 의심: 실패 줄에 상수·좌표·장면 이름이 있습니다. 이번 변경이 그 값을 의도해서 바꿨는지 '
            '확인하고, 의도했다면 기대값과 그 이유 주석을 함께 고치세요.' if suspect else
            '동작 실패: 기대값보다 코드 쪽 원인일 가능성이 큽니다. 실제 버그로 보고 원인을 찾으세요.')
    if touched:
        note += f" (이번 변경 소스: {', '.join(touched[:6])}; 실패 테스트: {test_file})"
    return note


def main():
    os.chdir(HERE)
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    problems, scenes, variants = static_check()
    print(f'[정적 검사] 검토 장면 {scenes}개(파생 {variants}개) · 문제 {len(problems)}건')
    for problem in problems:
        print('  - ' + problem)
    if '--static' in sys.argv:
        sys.exit(1 if problems else 0)
    import test_gui
    data = run_tests(args)
    records = data['records']
    bad = [r for r in records if r['kind'] in ('FAIL', 'ERROR')]
    skipped = sum(1 for r in records if r['kind'] == 'skip')
    print(f"[테스트] 실행 {data['run']} · 실패 {sum(r['kind'] == 'FAIL' for r in bad)} · "
          f"오류 {sum(r['kind'] == 'ERROR' for r in bad)} · 건너뜀 {skipped}")
    changed = changed_files()
    for rec in bad:
        print()
        print(test_gui.report(rec))
        print('  분류: ' + classify(rec, changed))
    sys.exit(1 if (bad or problems) else 0)


if __name__ == '__main__':
    main()
