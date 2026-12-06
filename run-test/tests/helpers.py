from engine import Game
from scenes import load_scene

def scene(key='normal:gain', *, pieces=None):
    game = Game()
    # 여러 말이 필요한 검사는 1마리 기본 시작과 분리해 출전 수를 지정한다.
    if pieces is not None:
        game.rules['startingPieces'] = pieces
    return load_scene(game, key)

def v4_baseline(game):
    """규칙 v2~v4 검사용: v5 윷·숫자 족보 배율과 조합 족보를 끄고 숫자 족보를 v4처럼 B에 더한다.

    이동·운반·칸·전투처럼 v5와 무관한 규칙을 예전 기대값으로 검사하려고 쓴다.
    v5 점수 규칙 자체는 test_v5_rules가 검사한다.
    """
    v5 = game.rules['scoringV5']
    v5.update(yutLowerAdd={}, yutUpperX={}, numLowerRoundB={}, numUpperX={},
              numLowerB=dict(game.rules['scoringV4']['numberComboB']), comboHands=[])
    return game

def v4_scene(key='normal:gain', *, pieces=None):
    game = Game()
    if pieces is not None:
        game.rules['startingPieces'] = pieces
    return load_scene(v4_baseline(game), key)

def ready(game, hand='do'):
    game.draw_hand(); game.reveal_hand()
    ordered = sorted(game.state['hand'], key=lambda uid: not game.sticks[game.item(uid)['type']].get('marked', False))
    for uid in ordered[:4]: game.select(uid)
    game.toss(hand)
    game.confirm_toss()
    return game
