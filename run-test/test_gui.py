"""unittest GUI 실행기 (사용자 요청 2026-12-06).

실행:  run-test 폴더에서  python tester.py --tests  또는  python test_gui.py
- tests/ 전체를 별도 프로세스로 돌리고 실패·오류를 목록으로 보여 준다.
- 항목마다 위치·메시지·추정 원인·해결 방향·전체 traceback을 보여 준다.
- [오류 전체 복사] 한 번으로 실패 내용 전부를 Claude에게 붙여 넣기 좋은 형태로 클립보드에 담는다.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- worker (별도 프로세스)

class _JsonResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []

    def _add(self, test, kind, err=None):
        rec = dict(id=test.id(), kind=kind, description=str(test))
        if err is not None:
            etype, value, tb = err
            rec['etype'] = etype.__name__
            rec['message'] = str(value)
            rec['traceback'] = ''.join(traceback.format_exception(etype, value, tb))
            frames = [f for f in traceback.extract_tb(tb) if f.filename.startswith(HERE)]
            if frames:
                f = frames[-1]
                rec['where'] = f'{os.path.relpath(f.filename, HERE)}:{f.lineno}'
                rec['line'] = (f.line or '').strip()
        self.records.append(rec)

    def addSuccess(self, test):
        super().addSuccess(test)
        self._add(test, 'ok')

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._add(test, 'FAIL', err)

    def addError(self, test, err):
        super().addError(test, err)
        self._add(test, 'ERROR', err)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.records.append(dict(id=test.id(), kind='skip', description=str(test), message=reason))

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            kind = 'FAIL' if issubclass(err[0], test.failureException) else 'ERROR'
            self._add(subtest, kind, err)


def worker(out_path):
    os.chdir(HERE)
    sys.path.insert(0, HERE)
    suite = unittest.defaultTestLoader.discover('tests', top_level_dir='.')
    with open(os.devnull, 'w', encoding='utf-8') as sink:
        runner = unittest.TextTestRunner(stream=sink, resultclass=_JsonResult, verbosity=0)
        result = runner.run(suite)
    # 모듈을 못 불러온 경우 unittest는 _FailedTest를 ERROR로 넣어 준다.
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(dict(records=result.records, run=result.testsRun), f, ensure_ascii=False)


# ---------------------------------------------------------------- 원인·해결 추정

def diagnose(rec):
    """예외 종류와 메시지로 원인과 해결 방향을 추정한다. 확정 진단이 아니라 출발점이다."""
    etype, msg = rec.get('etype', ''), rec.get('message', '')
    if etype in ('ModuleNotFoundError', 'ImportError'):
        return ('모듈을 불러오지 못했습니다. 실행 폴더가 다르거나 패키지가 없습니다.',
                'run-test 폴더에서 실행하세요. 외부 패키지라면 pip install -r requirements.txt.')
    if etype == 'KeyError':
        return (f'사전에 {msg} 키가 없습니다. 게임 데이터 사본이 서로 다르거나 이름이 바뀌었을 수 있습니다.',
                'docs/detailed-design/game-data.json과 run-test/game-data.json이 같은지, 키 이름이 코드와 맞는지 확인하세요.')
    if etype == 'FileNotFoundError':
        return ('파일 경로를 찾지 못했습니다.', '리소스 파일 이름·위치와 코드의 경로를 비교하세요.')
    if etype == 'ValueError' and 'unpack' in msg:
        return ('값의 개수가 테스트가 기대한 개수와 다릅니다. 버튼·항목이 늘거나 줄었을 수 있습니다.',
                '의도한 UI 변경이면 테스트의 개수 기대값을 바꾸고, 아니면 추가된 항목을 확인하세요.')
    if etype == 'AttributeError':
        return ('객체에 해당 속성·메서드가 없습니다. 이름이 바뀌었거나 Mock이 빠졌을 수 있습니다.',
                '메시지의 이름을 코드에서 검색하고, 테스트의 Mock 대상도 확인하세요.')
    if etype == 'TypeError':
        return ('함수 인자 개수나 값의 형식이 맞지 않습니다.', '바뀐 함수 시그니처와 호출부를 비교하세요.')
    if etype == 'AssertionError' or rec.get('kind') == 'FAIL':
        if 'Lists differ' in msg or 'Tuples differ' in msg:
            cause = '목록 기대값과 실제 결과가 다릅니다.'
        elif re.search(r'not found in|not in', msg):
            cause = '있어야 할 값(예: 리소스 이름)이 결과에 없습니다.'
        elif re.match(r'(True|False) != (True|False)|False is not true|True is not false', msg):
            cause = '켜짐/꺼짐 같은 상태가 기대와 반대입니다.'
        else:
            cause = '테스트 기대값과 실제 결과가 다릅니다.'
        return (cause, '최근 변경이 의도한 동작이면 테스트 기대값을 갱신하고, 의도하지 않았다면 코드를 고치세요.')
    return ('예외가 발생했습니다.', '아래 traceback의 마지막 프로젝트 줄부터 확인하세요.')


def report(rec):
    cause, fix = diagnose(rec)
    lines = [f"[{rec['kind']}] {rec['id']}"]
    if rec['description'] != rec['id']:
        lines.append(f"  설명: {rec['description']}")
    if rec.get('where'):
        lines.append(f"  위치: {rec['where']}  →  {rec.get('line', '')}")
    lines.append(f"  예외: {rec.get('etype', '')}: {rec.get('message', '').strip()}")
    lines.append(f'  추정 원인: {cause}')
    lines.append(f'  해결 방향: {fix}')
    lines.append('  traceback:')
    lines.extend('    ' + l for l in rec.get('traceback', '').rstrip().splitlines())
    return '\n'.join(lines)


# ---------------------------------------------------------------- GUI

def main():
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title('윷토체스 unittest 실행기')
    root.geometry('1200x760')
    state = dict(records=[], proc=None, out=None, shown=[])

    top = ttk.Frame(root, padding=8)
    top.pack(fill='x')
    status = ttk.Label(top, text='준비')
    only_bad = tk.BooleanVar(value=True)

    body = ttk.PanedWindow(root, orient='horizontal')
    body.pack(fill='both', expand=True, padx=8, pady=(0, 8))
    left = ttk.Frame(body)
    tree = ttk.Treeview(left, columns=('kind', 'where'), show='tree headings', selectmode='extended')
    tree.heading('#0', text='테스트')
    tree.heading('kind', text='결과')
    tree.heading('where', text='위치')
    tree.column('#0', width=420)
    tree.column('kind', width=60, anchor='center')
    tree.column('where', width=200)
    tree.tag_configure('FAIL', foreground='#b00020')
    tree.tag_configure('ERROR', foreground='#c05000')
    tree.tag_configure('ok', foreground='#2e7d32')
    sb = ttk.Scrollbar(left, orient='vertical', command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side='left', fill='both', expand=True)
    sb.pack(side='right', fill='y')
    detail = tk.Text(body, wrap='word', font=('Consolas', 10))
    body.add(left, weight=1)
    body.add(detail, weight=1)

    def bad():
        return [r for r in state['records'] if r['kind'] in ('FAIL', 'ERROR')]

    def refill():
        tree.delete(*tree.get_children())
        state['shown'] = bad() if only_bad.get() else state['records']
        for i, r in enumerate(state['shown']):
            name = r['description'] if r['description'] != r['id'] else r['id']
            tree.insert('', 'end', iid=str(i), text=name, values=(r['kind'], r.get('where', '')), tags=(r['kind'],))
        if state['shown']:
            tree.selection_set('0')

    def show(_=None):
        detail.delete('1.0', 'end')
        sel = tree.selection()
        detail.insert('1.0', '\n\n'.join(report(state['shown'][int(i)]) for i in sel)
                      if sel else '항목을 고르면 원인과 해결 방향이 보입니다.')

    def copy(text, what):
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        status.config(text=f'{what} 클립보드에 복사했습니다. 대화창에 붙여 넣으세요.')

    def summary_head():
        recs = state['records']
        count = lambda k: sum(r['kind'] == k for r in recs)
        return (f"unittest 결과: 실행 {state.get('run', 0)} · 실패 {count('FAIL')} · 오류 {count('ERROR')} · "
                f"건너뜀 {count('skip')}  (python -m unittest discover -s tests -t . , run-test)")

    def copy_all():
        items = bad()
        if not items:
            copy(summary_head() + '\n모두 통과했습니다.', '결과를')
            return
        copy(summary_head() + '\n\n' + '\n\n'.join(report(r) for r in items), f'오류 {len(items)}건을')

    def copy_selected():
        sel = tree.selection()
        if sel:
            copy('\n\n'.join(report(state['shown'][int(i)]) for i in sel), f'선택한 {len(sel)}건을')

    def poll():
        proc = state['proc']
        if proc.poll() is None:
            root.after(200, poll)
            return
        state['proc'] = None
        run_btn.config(state='normal')
        try:
            with open(state['out'], encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            err = proc.stderr.read() if proc.stderr else ''
            data = dict(run=0, records=[dict(id='테스트 실행기', kind='ERROR', description='테스트 실행기',
                                             etype='RuntimeError', message='결과 파일을 만들지 못했습니다.',
                                             traceback=err)])
        finally:
            try:
                os.remove(state['out'])
            except OSError:
                pass
        state['records'], state['run'] = data['records'], data.get('run', 0)
        refill()
        show()
        status.config(text=summary_head())

    def run():
        if state['proc']:
            return
        fd, out = tempfile.mkstemp(suffix='.json', prefix='yut-tests-')
        os.close(fd)
        state['out'] = out
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        state['proc'] = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--worker', out], cwd=HERE,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                         encoding='utf-8', errors='replace', env=env)
        run_btn.config(state='disabled')
        status.config(text='테스트 실행 중...')
        root.after(200, poll)

    run_btn = ttk.Button(top, text='테스트 실행', command=run)
    run_btn.pack(side='left')
    ttk.Button(top, text='오류 전체 복사', command=copy_all).pack(side='left', padx=(8, 0))
    ttk.Button(top, text='선택 항목 복사', command=copy_selected).pack(side='left', padx=(8, 0))
    ttk.Checkbutton(top, text='실패·오류만 보기', variable=only_bad, command=lambda: (refill(), show())).pack(side='left', padx=12)
    status.pack(side='left', padx=8)
    tree.bind('<<TreeviewSelect>>', show)
    root.bind('<Control-Shift-C>', lambda _: copy_all())
    root.after(100, run)
    root.mainloop()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--worker':
        worker(sys.argv[2])
    else:
        main()
