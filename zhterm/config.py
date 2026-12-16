# -*- coding: utf-8 -*-
"""設定檔：~/.config/zhterm/zhterm.conf（INI 格式，可省略）"""

import configparser
import io
import json
import os

DEFAULT_CONFIG = u"""\
# zhterm 設定檔（複製到 ~/.config/zhterm/zhterm.conf 後修改）

[terminal]
# 字型與大小
font = Monospace 12
# 視窗大小（欄 × 列）
columns = 100
rows = 30
# 捲動緩衝行數
scrollback = 10000
# 要執行的 shell（留空則使用 $SHELL）
shell =
# 顏色
background = #1e1e1e
foreground = #d4d4d4
# 使用系統（GTK／ibus）的輸入功能。預設關閉：它的 Ctrl+Shift+U、Ctrl+Shift+E（Unicode／表情符號輸入）
# 會吃掉之後的按鍵，讓程式收不到快捷鍵。需要死鍵（dead key）或 Compose 鍵輸入歐洲語言字母時才開啟。
system_input_method = false

[ime]
# 啟動時的輸入模式：off（英）、zhuyin、pinyin、cangjie
startup_mode = off
# 單按 Shift 切換中／英（比照微軟注音）
shift_toggle = true
# Ctrl+Shift+Space 切換輸入法的順序（第一個為預設的中文輸入法）
cycle_order = zhuyin, pinyin, cangjie
# 注音選字後顯示關聯詞（Shift+數字選取）
associated_phrases = false
# 中文模式下使用全形標點
full_width_punctuation = true
# 每頁候選字數（3–9）
candidates_per_page = 9
# 記住選過的字詞
learning = true
# 注音組字區最多字數
zhuyin_max_length = 20
# 中文模式下數字鍵盤一律輸出數字（不受 NumLock 影響）
numpad_digits = true
"""

SCHEME_IDS = ('zhuyin', 'pinyin', 'cangjie')


def config_dir():
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, 'zhterm')


def data_home():
    base = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return os.path.join(base, 'zhterm')


class Config(object):
    def __init__(self, path=None):
        self.path = path or os.path.join(config_dir(), 'zhterm.conf')
        # 不使用行尾註解：顏色值以 # 開頭（例如 #1e1e1e），會被誤判成註解
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string(DEFAULT_CONFIG)
        if os.path.exists(self.path):
            with io.open(self.path, encoding='utf-8') as f:
                cp.read_file(f)
        t = cp['terminal']
        i = cp['ime']
        self.font = t.get('font', 'Monospace 12').strip() or 'Monospace 12'
        self.columns = _int(t.get('columns'), 100, 20, 1000)
        self.rows = _int(t.get('rows'), 30, 5, 500)
        self.scrollback = _int(t.get('scrollback'), 10000, 0, 1000000)
        self.shell = (t.get('shell') or '').strip()
        self.background = (t.get('background') or '#1e1e1e').strip()
        self.foreground = (t.get('foreground') or '#d4d4d4').strip()
        self.system_input_method = _bool(t, 'system_input_method', False)

        mode = (i.get('startup_mode') or 'off').strip()
        self.startup_mode = mode if mode in SCHEME_IDS else 'off'
        order = []
        for x in (i.get('cycle_order') or '').replace(',', ' ').split():
            if x in SCHEME_IDS and x not in order:   # 舊設定中的 off 直接略過
                order.append(x)
        self.cycle_order = order or ['zhuyin', 'pinyin', 'cangjie']
        self.shift_toggle = _bool(i, 'shift_toggle', True)
        self.associated = _bool(i, 'associated_phrases', False)
        self.full_width = _bool(i, 'full_width_punctuation', True)
        self.page_size = _int(i.get('candidates_per_page'), 9, 3, 9)
        self.learning = _bool(i, 'learning', True)
        self.max_syllables = _int(i.get('zhuyin_max_length'), 20, 4, 60)
        self.numpad_digits = _bool(i, 'numpad_digits', True)

    def ime_options(self):
        return {'page_size': self.page_size, 'full_width': self.full_width,
                'max_syllables': self.max_syllables, 'associated': self.associated}


def _int(value, default, lo, hi):
    try:
        return min(hi, max(lo, int(str(value).strip())))
    except (TypeError, ValueError):
        return default


def _bool(section, key, default):
    try:
        return section.getboolean(key, default)
    except ValueError:
        return default


class UserDictStore(object):
    """選字學習記錄：~/.local/share/zhterm/userdict.json"""

    def __init__(self, path=None):
        self.path = path or os.path.join(data_home(), 'userdict.json')

    def load(self):
        try:
            with io.open(self.path, encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (IOError, OSError, ValueError):
            return {}

    def save(self, data):
        d = os.path.dirname(self.path)
        if not os.path.isdir(d):
            os.makedirs(d)
        tmp = self.path + '.tmp'
        with io.open(tmp, 'w', encoding='utf-8') as f:
            f.write(json.dumps(data, ensure_ascii=False))
        os.replace(tmp, self.path)
