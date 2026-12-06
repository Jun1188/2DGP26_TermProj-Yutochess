"""효과음과 게임마스터 조잘거림을 재생한다. 소리 장치나 파일이 없으면 조용히 넘어간다."""
from pathlib import Path
import unicodedata

ROOT = Path(__file__).resolve().parent / 'assets'
# voice/manifest.json의 재생 규격: 한 대사에 한 음색, 글자마다 한 음절, 공백·문장부호는 쉰다.
BABBLE_SEQUENCE = (1, 4, 2, 6, 3, 7, 5, 8)
BABBLE_INTERVAL = {'a': .064, 'b': .070, 'c': .076, 'm': .064}
# 기본 음색 m = 밝은 A와 남자 음절을 섞은 시안. 파일이 아직 없으면 A로 대신한다.
BANK_FALLBACK = {'m': 'a'}
SFX_GAIN = 40
VOICE_GAIN = 48
BGM_GAIN = 36
# 게임 시작부터 반복 재생할 BGM(사용자 요청 2026-12-06). 앞의 이름이 있으면 그것을 쓴다.
BGM_FILES = ('bgm/bgm-main-loop.ogg', 'bgm/bgm-main-loop.wav', 'bgm/bgm-main-loop.mp3')


class Sound:
    def __init__(self, enabled=True, bank='m'):
        self.enabled = enabled
        self.bank = bank
        self.cache = {}
        self.step = 0
        self.music = None

    def start_bgm(self):
        """BGM을 무한 반복한다. 파일이나 소리 장치가 없으면 조용히 넘어간다."""
        if not self.enabled or self.music is not None:
            return
        path = next((ROOT / name for name in BGM_FILES if (ROOT / name).exists()), None)
        if path is None:
            return
        try:
            from pico2d import load_music
            self.music = load_music(str(path))
            self.music.set_volume(BGM_GAIN)
            self.music.repeat_play()
        except Exception:
            self.music = None

    def _load(self, relative):
        if relative in self.cache:
            return self.cache[relative]
        wav = None
        path = ROOT / relative
        if self.enabled and path.exists():
            try:
                from pico2d import load_wav
                wav = load_wav(str(path))
            except Exception:
                wav = None
        self.cache[relative] = wav
        return wav

    def _play(self, wav, gain):
        if wav is None:
            return
        try:
            wav.set_volume(gain)
            wav.play()
        except Exception:
            pass

    def play(self, name):
        if self.enabled:
            self._play(self._load(f'sfx/{name}.wav'), SFX_GAIN)

    def voice(self, name):
        """웃음·경고 같은 한 번 재생 음성. 사용자 청취 결과에 따라 기존 합성음(sfx)을 쓴다."""
        if not self.enabled:
            return
        wav = self._load(f'sfx/{name}.wav') or self._load(f'voice/{name}-1.wav')
        self._play(wav, VOICE_GAIN)

    @property
    def interval(self):
        return BABBLE_INTERVAL.get(self.bank, .07)

    @staticmethod
    def voiced(char):
        return not (char.isspace() or unicodedata.category(char).startswith('P'))

    def babble(self, char):
        """대사 한 글자에 한 음절. 공백과 문장부호에서는 쉰다."""
        if not self.enabled or not self.voiced(char):
            return
        number = BABBLE_SEQUENCE[self.step % len(BABBLE_SEQUENCE)]
        self.step += 1
        wav = None
        bank = self.bank
        while wav is None and bank:
            wav = (self._load(f'voice/gm-babble-{bank}-{number}.wav')
                   or self._load(f'sfx/gm-babble-{bank}-{number}.wav'))
            bank = BANK_FALLBACK.get(bank)
        self._play(wav, VOICE_GAIN)
