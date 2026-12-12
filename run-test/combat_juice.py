"""전투 손맛 엔진(v6, 2026-12-11): HP 잔상(Damage Trail)·히트스탑·스킬 이펙트 일정·v6 자산 이름.

그리기와 무관한 순수 계산만 둔다. 화면(ui_v2)은 sync()가 돌려주는 값을 그리기만 한다.
- 피격 즉시 실제 HP 막대(hp)는 새 값으로 잘리고, 이전 위치(trail_start)부터 밝은 잔상(trail)이
  HOLD_SEC 유지 후 DECAY_SEC 동안 로그 곡선을 굽은 단조 3차 Hermite 스플라인으로 따라온다.
- 연타는 진행 중인 잔상 위치에서 이어 붙이고, 회복은 잔상을 끊고 회복 무늬를 켠다.
- 완전 방어는 잔상 없이 방패 울림만, 처치(0 HP)는 0에 먼저 닿고 처치 장면 안에서 잔상을 마친다.
- 히트스탑은 캐릭터 포즈·흔들림만 멈춘다. HP 잔상·입력·적 차례 시계는 실제 시각으로 계속 간다.
엔진(스레드 1)의 새 필드(skill_events 등)는 dict.get으로만 읽어 그 작업 전후 모두 동작한다.
"""
import math

HOLD_SEC = .070       # 잔상이 이전 HP에 머무는 시간
DECAY_SEC = .260      # 잔상이 새 HP까지 따라오는 시간
HEAL_GLOW_SEC = .45   # 회복 무늬가 보이는 시간
SHIELD_PULSE_SEC = .36  # 완전 방어 방패 울림 시간
HITSTOP = {'normal': .035, 'heavy': .065}  # 일반 타격 · 강공/조합 스킬
HITSTOP_CHAIN_CAP = .090  # 연타 한 묶음의 총 정지 상한
CHAIN_GAP = .5        # 앞 정지가 끝나고 이 시간 안에 오는 타격은 같은 연타 묶음이다
NODES = (0.0, .25, .5, .75, 1.0)
VFX_SEC = .5          # 스킬 이펙트 한 번의 재생 시간

# 잔상 색: 충돌 직후 유지 구간은 금색(#FDC749) 번쩍임, 따라오는 구간은 밝은 상아색(#F6EEDC).
TRAIL_HOLD_COLOR = (253, 199, 73)
TRAIL_DECAY_COLOR = (246, 238, 220)

V6 = 'v6/'
SKILL_VFX = ('vfx-flame-burst', 'vfx-jade-pierce', 'vfx-gold-chain', 'vfx-crimson-cleave')
# vfx 이름이 없거나 낯선 스킬 이벤트는 기술 이름의 낱말로 이펙트를 고른다.
VFX_KEYWORDS = (('flame', 'vfx-flame-burst'), ('fire', 'vfx-flame-burst'), ('burn', 'vfx-flame-burst'),
                ('jade', 'vfx-jade-pierce'), ('pierce', 'vfx-jade-pierce'), ('spear', 'vfx-jade-pierce'),
                ('chain', 'vfx-gold-chain'), ('gold', 'vfx-gold-chain'), ('bolt', 'vfx-gold-chain'),
                ('cleave', 'vfx-crimson-cleave'), ('crimson', 'vfx-crimson-cleave'), ('aoe', 'vfx-crimson-cleave'),
                ('slash', 'vfx-crimson-cleave'))
DROP_RARITIES = ('common', 'rare', 'epic', 'legendary')
LOOT_BEAM = V6 + 'v6-legendary-loot-beam.png'
SUMMON_SLOT_FRAME = V6 + 'v6-summon-slot-frame.png'
# 적 의도: 기존 3종은 pixel-v2 원본(16px), v6 신규 5종과 강공은 v6 원본(24px)을 쓴다.
INTENT_LABEL = {'attack': '공격', 'defend': '방어', 'heavy': '강공', 'aoe': '광역',
                'shield': '방어막', 'summon': '소환', 'curse': '저주', 'rest': '숨 고르기'}
V6_INTENTS = ('heavy', 'aoe', 'shield', 'summon', 'curse')
HERO_UNITS = {'dokkaebi_warlord': V6 + 'unit-dokkaebi-warlord.png',
              'flame_shaman': V6 + 'unit-flame-shaman.png',
              'jade_tiger': V6 + 'unit-jade-tiger.png'}


def log_curve(u):
    """기준 곡선 f(u) = ln(1 + 7u) / ln 8. f(0)=0, f(1)=1, f(0.5)≈0.723."""
    u = min(1.0, max(0.0, u))
    return math.log1p(7 * u) / math.log(8)


class MonotoneSpline:
    """노드를 지나는 단조 3차 Hermite 스플라인(Fritsch-Carlson). 양 끝 기울기는 0으로 둔다."""

    def __init__(self, xs, ys):
        self.xs, self.ys = tuple(xs), tuple(ys)
        n = len(self.xs)
        d = [(self.ys[i + 1] - self.ys[i]) / (self.xs[i + 1] - self.xs[i]) for i in range(n - 1)]
        m = [0.0] * n
        for i in range(1, n - 1):
            m[i] = 0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2
        for i, delta in enumerate(d):
            if delta == 0:
                m[i] = m[i + 1] = 0.0
                continue
            a, b = m[i] / delta, m[i + 1] / delta
            if a * a + b * b > 9:  # 단조성 조건 밖이면 두 기울기를 함께 줄인다.
                tau = 3 / math.hypot(a, b)
                m[i], m[i + 1] = tau * a * delta, tau * b * delta
        self.m = tuple(m)

    def __call__(self, x):
        xs, ys, m = self.xs, self.ys, self.m
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        i = max(k for k in range(len(xs) - 1) if xs[k] <= x)
        h = xs[i + 1] - xs[i]
        t = (x - xs[i]) / h
        t2, t3 = t * t, t * t * t
        return ((2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h * m[i]
                + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h * m[i + 1])

    def bake(self, count=33):
        """렌더용 표. 같은 간격의 u에서 구운 값."""
        return tuple(self(k / (count - 1)) for k in range(count))


SPLINE = MonotoneSpline(NODES, [log_curve(u) for u in NODES])


def trail_progress(u):
    """잔상이 목표까지 간 비율(0~1). 단조 증가, 0과 1 밖으로 나가지 않는다."""
    return min(1.0, max(0.0, SPLINE(min(1.0, max(0.0, u)))))


class HpTrail:
    """HP 막대 하나의 잔상 상태. 시각(now)은 호출하는 쪽이 넘긴다(테스트·고정 장면에서 시계를 바꿀 수 있게)."""

    def __init__(self, hp):
        self.hp = self.trail_start = self.target = hp
        self.hit_at = self.heal_at = self.shield_at = None
        self.heal_from = hp

    def trail(self, now):
        if self.hit_at is None:
            return self.hp
        age = now - self.hit_at
        if age < HOLD_SEC:
            return self.trail_start
        u = (age - HOLD_SEC) / DECAY_SEC
        if u >= 1:
            return self.target
        return self.trail_start - (self.trail_start - self.target) * trail_progress(u)

    def trail_active(self, now):
        return self.hit_at is not None and now - self.hit_at < HOLD_SEC + DECAY_SEC

    def hit(self, new_hp, now):
        """피해. 진행 중인 잔상이 있으면 그 위치에서 이어 붙이고 유지 시간을 다시 센다."""
        start = max(self.hp, self.trail(now) if self.trail_active(now) else self.hp)
        self.hp = self.target = max(0, new_hp)
        self.trail_start = start
        self.hit_at = now

    def heal(self, new_hp, now):
        """회복. 잔상을 즉시 끊고 늘어난 구간에 회복 무늬를 켠다."""
        self.heal_from = self.hp
        self.hp = self.trail_start = self.target = new_hp
        self.hit_at = None
        self.heal_at = now

    def block(self, now):
        """완전 방어. HP와 잔상은 그대로 두고 방패 울림만 켠다."""
        self.shield_at = now

    @staticmethod
    def _fade(start, length, now):
        if start is None or not 0 <= now - start < length:
            return 0.0
        return 1 - (now - start) / length

    def state(self, now):
        trail = self.trail(now)
        return dict(hp=self.hp, trail=trail, holding=self.hit_at is not None and 0 <= now - self.hit_at < HOLD_SEC,
                    heal=self._fade(self.heal_at, HEAL_GLOW_SEC, now), heal_from=self.heal_from,
                    shield=self._fade(self.shield_at, SHIELD_PULSE_SEC, now))


class Hitstop:
    """정지 구간 목록. 연타 묶음의 총 정지는 HITSTOP_CHAIN_CAP을 넘지 않는다."""

    def __init__(self):
        self.windows = []
        self.chain_end = -math.inf
        self.chain_used = 0.0

    def add(self, kind='normal', at=0.0, length=None):
        length = HITSTOP.get(kind, HITSTOP['normal']) if length is None else max(0.0, length)
        length = min(length, HITSTOP['heavy'])
        if at - self.chain_end > CHAIN_GAP:
            self.chain_used = 0.0
        at = max(at, self.chain_end)  # 겹치는 정지는 앞 정지 뒤로 붙여 두 번 세지 않는다.
        length = min(length, HITSTOP_CHAIN_CAP - self.chain_used)
        if length <= 1e-9:
            return 0.0
        self.windows.append((at, length))
        self.windows = [w for w in self.windows if w[0] + w[1] > at - 5]
        self.chain_used += length
        self.chain_end = at + length
        return length

    def frozen_between(self, start, end):
        return sum(max(0.0, min(end, a + n) - max(start, a)) for a, n in self.windows)

    def active(self, now):
        return any(a <= now < a + n for a, n in self.windows)

    def pose_now(self, now):
        """포즈용 시각: 정지 구간 안에서는 정지가 시작된 순간에 머문다."""
        for a, n in self.windows:
            if a <= now < a + n:
                return a
        return now

    def pose_age(self, start, now):
        """움직임(돌진·흔들림)의 나이에서 정지된 시간만 뺀다."""
        return (now - start) - self.frozen_between(start, now)


def vfx_name(event):
    """스킬 이벤트(dict)에서 v6 이펙트 이름을 고른다. 고를 수 없으면 None."""
    if not isinstance(event, dict):
        return None
    raw = str(event.get('vfx') or '').strip()
    name = raw.rsplit('/', 1)[-1].removesuffix('.png')
    if name in SKILL_VFX:
        return name
    text = ' '.join(str(event.get(k) or '') for k in ('vfx', 'skill_id', 'element', 'kind', 'label')).lower()
    for word, picked in VFX_KEYWORDS:
        if word in text:
            return picked
    return None


def drop_asset(rarity):
    return V6 + f"drop-{rarity if rarity in DROP_RARITIES else 'common'}.png"


def intent_asset(kind):
    """(파일 이름, 배율). v6 아이콘은 24px라 2배, 기존 16px 아이콘은 3배로 같은 48px이 된다."""
    if kind in V6_INTENTS:
        return V6 + f'intent-{kind}.png', 2
    return f"intent-{kind if kind in ('attack', 'defend') else 'attack'}.png", 3


def intent_label(kind):
    return INTENT_LABEL.get(kind, '행동')


def hero_asset(unit):
    """말·유닛 dict에서 히어로 원형 그림을 찾는다. 원형 ID가 없으면 None(기존 말 그림 사용)."""
    if not isinstance(unit, dict):
        return None
    return HERO_UNITS.get(unit.get('archetype_id') or unit.get('archetype') or unit.get('unit_id'))


class CombatJuice:
    """전투 화면 한 판의 손맛 상태. key(전투 식별자)가 바뀌면 처음부터 시작한다."""

    def __init__(self):
        self.reset()

    def reset(self, key=None):
        self.key = key
        self.bars = {}
        self.pending = []
        self.hitstop = Hitstop()
        self.vfx = []

    def ensure(self, key):
        if key != self.key:
            self.reset(key)

    def bar(self, side, hp):
        trail = self.bars.get(side)
        if trail is None:
            trail = self.bars[side] = HpTrail(hp)
        return trail

    def strike(self, key, side, before, after, at, heavy=False, blocked=False, stop_ms=None):
        """충돌 시각(at)에 side의 HP가 before→after로 바뀐다고 예약한다. 히트스탑도 함께 건다."""
        self.ensure(key)
        self.bar(side, before)
        self.pending.append(dict(at=at, side=side, hp=after, blocked=blocked))
        self.pending.sort(key=lambda p: p['at'])
        if after < before:
            length = None if stop_ms is None else stop_ms / 1000
            return self.hitstop.add('heavy' if heavy else 'normal', at, length)
        return 0.0

    def add_vfx(self, name, side, at, duration=VFX_SEC):
        if name in SKILL_VFX:
            self.vfx.append(dict(name=name, side=side, start=at, duration=duration))

    def skill_events(self, events, side, at, spacing=.12):
        """엔진의 skill_events를 이펙트·히트스탑 일정으로 바꾼다. 엔진이 아직 주지 않으면 아무것도 안 한다."""
        added = []
        for k, event in enumerate(events or ()):
            name = vfx_name(event)
            if not name:
                continue
            start = at + k * spacing
            self.add_vfx(name, side, start)
            ms = event.get('hitstop_ms') if isinstance(event, dict) else None
            if isinstance(ms, (int, float)) and ms > 0:
                self.hitstop.add('heavy', start, ms / 1000)
            added.append(name)
        return added

    def live_vfx(self, now):
        self.vfx = [v for v in self.vfx if now < v['start'] + v['duration']]
        return [dict(v, t=(now - v['start']) / v['duration']) for v in self.vfx if now >= v['start']]

    def sync(self, key, side, actual, now):
        """화면 한 프레임: 시각이 된 예약을 적용하고, 예약 없이 바뀐 HP(다른 경로의 피해·회복)도 따라간다."""
        self.ensure(key)
        trail = self.bar(side, actual)
        due = [p for p in self.pending if p['side'] == side and p['at'] <= now]
        for p in due:
            self.pending.remove(p)
            self._apply(trail, p['hp'], p['at'], p['blocked'])
        waiting = any(p['side'] == side for p in self.pending)
        if not waiting and trail.hp != actual:
            self._apply(trail, actual, now, False)
        return trail.state(now)

    @staticmethod
    def _apply(trail, hp, at, blocked):
        if hp < trail.hp:
            trail.hit(hp, at)
        elif hp > trail.hp:
            trail.heal(hp, at)
        elif blocked:
            trail.block(at)

    def settle_time(self, side):
        """side의 잔상이 끝나는 시각(마지막 예약 포함). 처치 장면 안에 끝나는지 확인할 때 쓴다."""
        trail = self.bars.get(side)
        last = max([p['at'] for p in self.pending if p['side'] == side] +
                   ([trail.hit_at] if trail and trail.hit_at is not None else []), default=None)
        return None if last is None else last + HOLD_SEC + DECAY_SEC
