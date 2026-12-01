from engine import Game
from scenes import load_scene

def scene(key='normal:gain', *, pieces=None):
    game = Game()
    # 여러 말이 필요한 검사는 1마리 기본 시작과 분리해 출전 수를 지정한다.
    if pieces is not None:
        game.rules['startingPieces'] = pieces
    return load_scene(game, key)

def ready(game, hand='do'):
    game.draw_hand(); game.reveal_hand()
    ordered = sorted(game.state['hand'], key=lambda uid: not game.sticks[game.item(uid)['type']].get('marked', False))
    for uid in ordered[:4]: game.select(uid)
    game.toss(hand)
    game.confirm_toss()
    return game
