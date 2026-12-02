"""화면 검토용 고정 장면. 강제 정산은 실제 완주 검증을 대신하지 않는다."""
import time
from copy import deepcopy


def scenes(app):
    g = app.game
    app.splash = 'title'
    yield '01-title'
    app.splash = 'deck'
    yield '02-deck'
    app.splash = None
    app.starter = g.data['starterDecks'][0]['id']
    g.start(starter=app.starter, prepare=True, select_rounds=True)
    yield '03-round-select'
    app.choose_round(0)
    yield '04-risk'
    app.choose_risk('standard')
    yield '05-deck-reveal'
    app.continue_round()
    yield '06-play-draw'
    g.draw_hand()
    app.drawing_until = 0
    yield '07-play-reveal'
    g.reveal_hand()
    yield '08-play-select'
    app._v2_hand_page = 1
    yield '08b-play-select-last-card'
    app._v2_hand_page = 0
    for uid in list(g.state['hand'])[:4]:
        g.select(uid)
    yield '09-play-selected'
    g.toss('geol')
    g.toggle_lock(0)
    yield '10-play-rethrow'
    g.confirm_toss()
    yield '11-play-move'
    before_score = deepcopy(g.state)
    g.state['phase'] = 'RESOLVE'
    app.reduced = False
    app.action_fx = dict(type='score', start=time.monotonic() - .55, duration=1.55,
                         title='점수', value=dict(yut_mult=3, cell_value=40, gain=120,
                                               cell_label='일반 칸', hands=[dict(name='걸', mult=2)]))
    yield '12-score-burn'
    app.action_fx = None
    app._v2_score_motion = None
    app.reduced = True
    g.state = before_score
    g.state['score'] = g.state['target']
    g.finish_turn(False)
    yield '13-reward'
    app.primary()
    yield '14-shop'
    for index in (1, 2):
        g.advance_round()
        app.choose_round(index)
        app.choose_risk('standard')
        app.continue_round()
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        app.primary()
    yield '15-demo-end'
    app.continue_infinite()
    g.advance_round()
    yield '16-infinite-round'
    app.choose_round(0)
    app.choose_risk('standard')
    app.continue_round()
    yield '17-infinite-play'
    g.state['tosses'] = 0
    g.finish_turn(False)
    yield '18-infinite-lose'


def traces(app):
    """실제 폰트로 측정한 그리기 정보. 사용자 테스트에서만 호출한다."""
    result = []
    for name in scenes(app):
        app.render()
        result.append((name, deepcopy(app.ui_v2_trace)))
    return result
