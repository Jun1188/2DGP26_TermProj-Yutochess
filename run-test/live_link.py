"""Standard-library adapter for the file-based Chaos Live Editor protocol."""
from collections import deque
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import time


CURVE_KINDS = ('linear', 'smoothstep', 'smootherstep', 'cubic_out', 'exp_decay', 'spring')


def eval_curve(kind, t, rate=6.0):
    t = max(0.0, min(1.0, t))
    if kind == 'smoothstep':
        return t * t * (3 - 2 * t)
    if kind == 'smootherstep':
        return t * t * t * (t * (t * 6 - 15) + 10)
    if kind == 'cubic_out':
        return 1 - (1 - t) ** 3
    if kind == 'exp_decay':
        return 1 - math.exp(-max(.01, rate) * t)
    if kind == 'spring':
        w = max(1.0, rate)
        return 1 - math.exp(-.5 * w * t) * math.cos(w * t)
    return t


@dataclass(frozen=True)
class ParamDef:
    name: str
    group: str
    default: float
    min_val: float
    max_val: float
    is_int: bool = False
    step: float = .05
    label: str = ''

    def clamp(self, value):
        if type(value) not in (int, float) or (isinstance(value, float) and not math.isfinite(value)):
            raise ValueError(f'Invalid numeric value for {self.name}')
        value = max(self.min_val, min(self.max_val, value))
        return round(value) if self.is_int else value


@dataclass(frozen=True)
class CurveDef:
    name: str
    kind: str
    duration: float = .4
    rate: float = 6.0
    label: str = ''


def default_param_defs():
    groups = {
        'Difficulty': (
            ('difficulty.enemy_hp_scale', 1., .5, 3.),
            ('difficulty.enemy_attack_scale', 1., .5, 3.),
            ('difficulty.target_scale', 1., .5, 3.),
            ('difficulty.reward_scale', 1., .5, 3.),
        ),
        'Combat': (
            ('piece.base_weight', 100, 10, 1000), ('piece.base_health', 40, 10, 300),
            ('piece.base_attack', 8, 1, 100), ('piece.hp_weight_coeff', .25, 0., 1.),
            ('piece.atk_weight_coeff', .18, 0., 1.), ('combat.pressure', .8, .2, 2.),
            ('combat.shortcut_solo_dmg_x', .6, .2, 1.5), ('combat.gate_dmg_x', .75, .2, 1.5),
            ('combat_v3.draw_on_start', 2, 0, 6), ('combat_v3.heavy_x', 2., 1., 4.),
        ),
        'AI': (
            ('ai.vision_range', 3, 0, 15), ('master.cycle_turns', 3, 1, 9),
            ('master.mcts_iterations', 40, 16, 160), ('master.mcts_horizon', 3, 1, 5),
        ),
        'Scoring': (
            ('scoring.normal_per_step', 10, 1, 100), ('scoring.finish_reward', 100, 20, 500),
            ('scoring.fast_finish_per_toss', .1, 0., .5),
            ('scoring_v3.move_per_step', 10, 1, 100), ('scoring_v3.heal_per_buff', 2, 0, 10),
        ),
        'Economy': (
            ('economy.interest_per', 5, 1, 20), ('economy.interest_cap', 3, 0, 15),
            ('economy.per_remaining_toss', .25, 0., 2.),
        ),
        'Motion': (
            ('motion.step.duration', .46, .08, 1.5), ('motion.toss.duration', .52, .1, 1.5),
            ('motion.draw.duration', .34, .06, 1.5), ('motion.draw.stagger_ms', 45, 0, 300),
            ('motion.draw.arc_px', 24, 0, 120), ('motion.draw.angle_deg', -8, -90, 90),
        ),
        'Sim': (('sim.time_scale', 1., .05, 3.),),
    }
    return [
        ParamDef(name, group, default, low, high, isinstance(default, int),
                 1 if isinstance(default, int) else .05, name.rsplit('.', 1)[-1].replace('_', ' '))
        for group, rows in groups.items() for name, default, low, high in rows
    ]


def default_curve_defs():
    return [
        CurveDef('motion.step', 'linear', .46),
        CurveDef('motion.draw', 'cubic_out', .34),
        CurveDef('hud.score_box', 'smoothstep', .4),
        CurveDef('hud.card_lift', 'linear', .15),
    ]


class TimingRecorder:
    def __init__(self, enabled=False):
        self.enabled = enabled
        self._samples = {}

    def scope(self, name):
        return self._measure(name) if self.enabled else nullcontext()

    @contextmanager
    def _measure(self, name):
        start = time.perf_counter()
        try:
            yield
        finally:
            self.record(name, (time.perf_counter() - start) * 1000)

    def record(self, name, ms):
        if self.enabled:
            if name not in self._samples:
                self._samples[name] = deque(maxlen=240)
            self._samples[name].append(ms)

    def snapshot(self):
        return {name: dict(avg_ms=sum(values) / len(values), max_ms=max(values))
                for name, values in self._samples.items()} if self.enabled else {}


class LiveLink:
    def __init__(self, live_dir, poll_interval=.25):
        self.live_dir = Path(live_dir)
        self.poll_interval = poll_interval
        self.param_defs = {param.name: param for param in default_param_defs()}
        self._next_poll = -math.inf
        self._seq = 0
        self._input_seq = {'tuning': -1, 'commands': -1}
        self._commands = []
        self._updates = {}
        self._last_tuning = {}
        self._frames = deque(maxlen=240)
        self._time_scale = 1.0
        self._status = deque(maxlen=20)

    def _read_new(self, channel):
        try:
            data = json.loads((self.live_dir / f'{channel}.json').read_text(encoding='utf-8-sig'))
        except (OSError, UnicodeError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        seq = data.get('seq')
        if data.get('version', data.get('protocol', 1)) != 1 or type(seq) is not int or seq <= self._input_seq[channel]:
            return None
        return data

    def poll(self, wall_now):
        if wall_now < self._next_poll:
            return False
        self._next_poll = wall_now + self.poll_interval
        data = self._read_new('tuning')
        if data is not None:
            params, curves = data.get('params', {}), data.get('curves', {})
            if isinstance(params, dict) and isinstance(curves, dict):
                self._input_seq['tuning'] = data['seq']
                # Older v1 clients send curve controls inside params.
                params, curves = dict(params), dict(curves)
                for curve in default_curve_defs():
                    for field in ('kind', 'duration', 'rate'):
                        key = f'{curve.name}.{field}'
                        if key in params and key not in self.param_defs:
                            patch = curves.get(curve.name, {})
                            if isinstance(patch, dict):
                                curves[curve.name] = {field: params.pop(key), **patch}
                for section, values in (('params', params), ('curves', curves)):
                    before = self._last_tuning.get(section, {})
                    changed = {k: v for k, v in values.items() if k not in before or before[k] != v}
                    if changed:
                        self._updates.setdefault(section, {}).update(changed)
                    self._last_tuning[section] = values
        data = self._read_new('commands')
        if data is not None and isinstance(data.get('commands'), list):
            self._input_seq['commands'] = data['seq']
            self._commands.extend(cmd for cmd in data['commands'] if isinstance(cmd, dict))
        return True

    def take_commands(self):
        commands, self._commands = self._commands, []
        return commands

    def take_tuning_updates(self):
        updates, self._updates = self._updates, {}
        return updates

    def record_frame(self, work_ms, time_scale):
        self._frames.append(work_ms)
        self._time_scale = time_scale

    def record_status(self, message, level='info'):
        self._status.append(dict(message=str(message), level=level))

    def publish(self, wall_now, draw_calls, payload):
        samples = sorted(self._frames)
        count = len(samples)
        avg = sum(samples) / count if count else 0.
        render = payload.get('render', {})
        perf = dict(avg_ms=avg, p95_ms=samples[math.ceil(.95 * count) - 1] if count else 0.,
                    max_ms=samples[-1] if count else 0., fps=1000 / avg if avg else 0.,
                    draw_calls=draw_calls, text_cache_size=render.get('text_cache_size', 0),
                    timings=payload.get('timings', {}))
        frame = dict(perf, physics_ticks=payload.get('sim', {}).get('ticks', 0), time_scale=self._time_scale)
        tuning = payload.get('tuning', {})
        definitions = []
        for p in self.param_defs.values():
            definitions.append(dict(asdict(p), value=tuning.get(p.name, p.default),
                                    min=p.min_val, max=p.max_val, desc=p.label))
        self._seq += 1
        doc = dict(payload, version=1, app='yutochess', seq=self._seq, timestamp=wall_now,
                   perf=perf, param_defs=definitions, status_log=list(self._status),
                   protocol=1, game='yutochess', time_sec=wall_now, frame=frame,
                   counters=dict(draw_calls=draw_calls, triangles=0, entities=len(payload.get('entities', []))),
                   selected=payload.get('selected_entity_id'), log=[row['message'] for row in self._status])
        path = self.live_dir / 'telemetry.json'
        temp = path.with_suffix('.json.tmp')
        try:
            self.live_dir.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps(doc, ensure_ascii=False, allow_nan=False), encoding='utf-8')
            os.replace(temp, path)
        except OSError:
            # Windows readers may briefly deny replacement. The next poll publishes a fresh snapshot.
            pass
