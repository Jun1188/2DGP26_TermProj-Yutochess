"""Separate Pico2D scene, board and tuning editor."""
import argparse
from copy import deepcopy
import json

from app import App, GOLD, MUTED
from editor_data import edit_board, validate_data, write_data
from engine import Game, ROOT, load_data
from scenes import catalog, load_scene, next_player_hand
from view_model import LAYER_NAMES


class TesterApp(App):
    def __init__(self, scene, seed, font=None, data=None, diagnostics=False):
        super().__init__(seed=seed, font=font, data=data)
        self.testing = True
        self.splash = None
        self.diagnostics = diagnostics
        self.rows = catalog(self.game.data)
        self.page = next((i // 8 for i, row in enumerate(self.rows) if row[0] == scene), 0)
        self.scene(scene)

    def forced_hand(self):
        return next_player_hand(self.game)

    def configure(self):
        """Edit a draft independently of the active game, then apply or export it."""
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox, simpledialog

        draft = deepcopy(self.game.data)
        window = tk.Tk()
        window.title('윷토체스 데이터 편집기')
        window.geometry('860x680')
        body = ttk.Frame(window, padding=12)
        body.pack(fill='both', expand=True)
        bar = ttk.Frame(body)
        bar.pack(fill='x')
        area = tk.Text(body, wrap='none', undo=True, font=('Consolas', 11))
        area.pack(fill='both', expand=True, pady=8)
        keys = ['board', 'bigBoard'] + [row['id'] for act in draft['run']['acts'] for row in act['rounds']]
        switch = ttk.Combobox(bar, values=keys, state='readonly', width=16)
        switch.pack(side='left')
        selected = keys[self.game.state['round'] + 2]
        switch.set(selected)

        def target(key):
            if key in ('board', 'bigBoard'):
                return draft, key
            for act in draft['run']['acts']:
                for i, row in enumerate(act['rounds']):
                    if row['id'] == key:
                        return act['rounds'], i
            raise ValueError('라운드 ID가 변경되었습니다.')

        def text_for_value():
            parent, key = target(selected)
            area.delete('1.0', 'end')
            area.insert('1.0', json.dumps(parent[key], ensure_ascii=False, indent=2))

        def sync():
            parent, key = target(selected)
            value = json.loads(area.get('1.0', 'end'))
            if isinstance(key, int) and value.get('id') != selected:
                raise ValueError('라운드 ID는 고정입니다.')
            parent[key] = value

        def on_change(_):
            nonlocal selected
            try:
                sync()
                selected = switch.get()
                text_for_value()
            except (ValueError, AttributeError) as error:
                switch.set(selected)
                messagebox.showerror('편집 오류', str(error), parent=window)

        def change_board(action):
            try:
                sync()
                if selected not in ('board', 'bigBoard'):
                    raise ValueError('먼저 board 또는 bigBoard를 선택하세요.')
                first = simpledialog.askstring('보드 칸', '칸 ID', parent=window)
                if first is None: return
                second = simpledialog.askstring('연결 칸', '연결할 다음 칸 ID', parent=window) if action == 'add' else None
                if action == 'add' and second is None: return
                draft[selected] = edit_board(draft[selected], action, first, second)
                text_for_value()
            except (ValueError, KeyError, TypeError) as error:
                messagebox.showerror('보드 편집 오류', str(error), parent=window)

        def import_config():
            nonlocal draft
            path = filedialog.askopenfilename(parent=window, filetypes=[('게임 데이터', '*.json')])
            if path:
                try:
                    new_data = load_data(path)
                    draft = new_data
                    text_for_value()
                except (ValueError, OSError) as error:
                    messagebox.showerror('불러오기 오류', str(error), parent=window)

        def apply_config(export=False):
            try:
                sync()
                validate_data(draft)
                if export:
                    path = filedialog.asksaveasfilename(parent=window, initialfile='game-data.edited.json', defaultextension='.json')
                    if path: write_data(path, draft)
                    return
                game = Game(data=deepcopy(draft), seed=self.game.state['seed'])
                game.start(round_index=self.game.state['round'])
                self.game = game
                self.rows = catalog(draft)
                self.loaded_art.clear()
                for key in self.game.data['presentation']['sprites']['objects']:
                    self.load_art(key)
                self.motion_config = draft['presentation']['motion']
                self.reset_score_feedback()
                self.edit = False
                self.message = '편집한 데이터로 라운드 재시작'
                window.destroy()
            except (ValueError, TypeError, KeyError, OSError) as error:
                messagebox.showerror('적용 오류', str(error), parent=window)

        switch.bind('<<ComboboxSelected>>', on_change)
        ttk.Button(bar, text='연결에 칸 추가', command=lambda: change_board('add')).pack(side='left')
        ttk.Button(bar, text='칸 삭제', command=lambda: change_board('remove')).pack(side='left')
        ttk.Button(bar, text='JSON 불러오기', command=import_config).pack(side='right')
        footer = ttk.Frame(body)
        footer.pack(fill='x')
        ttk.Label(footer, text='라운드: turnLimit · bosses · monsters · tileCount · tilePlacements').pack(side='left')
        ttk.Button(footer, text='적용 후 플레이', command=apply_config).pack(side='right')
        ttk.Button(footer, text='JSON 내보내기', command=lambda: apply_config(True)).pack(side='right')
        text_for_value()
        window.mainloop()

    def scene(self, key):
        load_scene(self.game, key); self.edit = False; self.hover_path = None
        self.inventory_page = 0; self.reset_score_feedback()
        self.message = dict(self.rows)[key]; self.drawing_until = 0

    def tester_sidebar(self):
        self.text(15, 795, '장면별 수동 진단', GOLD)
        self.button(15, 756, 95, 30, '이전 목록', lambda: setattr(self, 'page', max(0, self.page - 1)))
        self.button(120, 756, 110, 30, '다음 목록', lambda: setattr(self, 'page', min((len(self.rows) - 1) // 8, self.page + 1)))
        for i, (key, label) in enumerate(self.rows[self.page * 8:self.page * 8 + 8]):
            self.button(15, 720 - i * 30, 215, 27, label[:18], lambda key=key: self.scene(key))
        self.text(15, 465, '레이어 표시 · 진단', GOLD)
        for i, name in enumerate(LAYER_NAMES):
            self.button(15, 431 - i * 25, 215, 23, ('[ON] ' if self.layers[name] else '[OFF] ') + name, lambda name=name: self.toggle_layer(name))
        self.button(15, 228, 102, 27, '편집 ' + ('ON' if self.edit else 'OFF'), lambda: setattr(self, 'edit', not self.edit), bool(self.game.state['pieces']))
        self.button(125, 228, 105, 27, '효과 ' + ('ON' if self.effects else 'OFF'), lambda: setattr(self, 'effects', not self.effects))
        self.button(15, 193, 215, 27, '동작 줄이기 ' + ('ON' if self.reduced else 'OFF'), self.toggle_motion)
        self.button(15, 158, 215, 27, 'F5 상태 JSON 저장', self.save)
        if self.diagnostics:
            self.button(15, 121, 215, 27, '단계 진단: 적 턴만 실행', lambda: self.diagnostic_step('enemy'), bool(self.game.state['pieces']))
            self.button(15, 89, 215, 27, '단계 진단: 마스터 1틱', lambda: self.diagnostic_step('master'), bool(self.game.state['pieces']))
        else: self.lines(15, 130, 'SPACE 진행 / R 교체 / 1~8 손패 / ESC 종료', 17)
        self.button(15, 55, 215, 28, '턴 · 보드 · 배치 JSON 편집', self.configure)

    def cycle_forced(self):
        values = [None] + list(self.game.hands); s = self.game.state
        current = next_player_hand(self.game)
        s['practice_fixed'] = False
        s['forced'] = values[(values.index(current) + 1) % len(values)]

    def edit_unit(self):
        units = self.game.state['pieces'] + self.game.state['guards']
        return units[self.edit_index % len(units)]

    def adjust(self, key, delta):
        unit = self.edit_unit(); value = unit.get(key, 0) + delta
        self.game.edit_unit(unit, **{key: round(value, 3)})
        self.reset_score_feedback()

    def editor_panel(self):
        unit = self.edit_unit()
        self.button(900, 748, 350, 30, '편집 대상 ' + str(unit['id']) + ' (다음)', lambda: setattr(self, 'edit_index', self.edit_index + 1))
        self.lines(900, 722, '보드 칸을 클릭하면 선택한 말/보스를 이동합니다.', 26)
        for row, (key, delta, title) in enumerate([('weight', 100, '보유 W'), ('healthScale', .1, '추가 HP 배율'), ('attackScale', .1, '추가 공격 배율')] + ([('visionRange', 1, '시야')] if unit.get('role') == 'monster' else [])):
            y = 640 - row * 52
            self.text(900, y + 25, title + ' ' + str(unit.get(key)))
            self.button(900, y - 7, 60, 27, '-', lambda key=key, delta=delta: self.adjust(key, -delta))
            self.button(970, y - 7, 60, 27, '+', lambda key=key, delta=delta: self.adjust(key, delta))
        self.lines(900, 405, 'HP/공격 ' + str(self.game.stats(unit)) + '\n받은 피해량을 보존합니다.', 28)
        state = self.game.state
        self.text(900, 332, f"경과 턴 {state['turn']}  /  남은 투척 {state['tosses']}", GOLD)
        for i, (key, delta, title) in enumerate((('turn', -1, '턴 -'), ('turn', 1, '턴 +'),
                                                 ('tosses', -1, '투척 -'), ('tosses', 1, '투척 +'))):
            self.button(900 + i * 81, 294, 76, 27, title, lambda k=key,d=delta: self.edit_clock(k, d))

    def edit_clock(self, key, delta):
        state = self.game.state
        state[key] = max(0, min(99, state[key] + delta))
        self.game.touch()

    def teleport(self, pos):
        unit = self.edit_unit()
        if unit.get('role'):
            if pos in ('END', 'J'): return
            unit['pos'] = pos; unit['history'] = []; self.game.touch()
        else:
            if pos == 'END': return
            group = next((g for g in self.game.living() if unit['id'] in g['ids']), None)
            if group:
                route = group['route'] if pos in self.game.board['routes'][group['route']] else next(k for k, path in self.game.board['routes'].items() if pos in path)
                self.game.place(group, pos, route)

    def diagnostic_step(self, kind):
        self.key_route = None
        s = self.game.state; s['feedback'] = []; s['events'] = []
        if kind == 'enemy': self.game.enemy_phase()
        else: s['turn'] += 1; self.game.master_phase()
        if not self.game.living(): s['phase'] = 'LOSE'; s['pending'] = None
        self.game.touch(); self.feedback(); self.message = '단독 단계 실행: ' + kind + ' / 장면 재선택으로 초기화'

    def save(self):
        payload = dict(kind='yutochess-pico2d-diagnostic', dataVersion=self.game.data['version'], layers=self.layers, state=self.game.state)
        (ROOT / 'saved-scene.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8-sig')
        self.message = 'saved-scene.json 저장 완료 (pico2d 전용 진단 스냅샷)'



def main():
    parser = argparse.ArgumentParser(description='윷토체스 tester · 훈련 장면과 공통 JSON 편집')
    parser.add_argument('--scene', default='stack')
    parser.add_argument('--seed', type=int, default=20261109)
    parser.add_argument('--font')
    parser.add_argument('--data')
    parser.add_argument('--list-scenes', action='store_true')
    args = parser.parse_args()
    try:
        data = load_data(args.data)
        if args.list_scenes:
            for key, name in catalog(data):
                print(key, name)
            return
        tester = TesterApp(args.scene, args.seed, args.font, data)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    tester.run()


if __name__ == '__main__':
    main()
