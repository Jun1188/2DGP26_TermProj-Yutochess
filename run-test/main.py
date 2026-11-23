"""Start the normal Yut-to-Chess game."""
import argparse
from engine import load_data


def main():
    parser = argparse.ArgumentParser(description='윷토체스')
    parser.add_argument('--seed', type=int, default=20261109)
    parser.add_argument('--font', help='한글 TTF 경로')
    parser.add_argument('--data', help='1.8 공통 게임 데이터 JSON 경로')
    args = parser.parse_args()
    try:
        data = load_data(args.data)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    from app import App
    App(seed=args.seed, font=args.font, data=data).run()


if __name__ == '__main__':
    main()
