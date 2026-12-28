# -*- coding: utf-8 -*-
"""設定檔：~/.config/zhterm/zhterm.conf（INI 格式，可省略；設定視窗會寫入這個檔案）"""

import configparser
import io
import json
import os
import sys

from .ime.dictionary import sanitize_user_dict

SCHEME_IDS = ('zhuyin', 'pinyin', 'cangjie')
CONFIG_VERSION = 2

# 終端機與輸入法的快速鍵（GTK 加速鍵格式；同一個功能有多組時以空白分隔，留空表示不使用）
SHORTCUTS = [
    # (設定名稱, 說明, 預設值)
    ('copy', '複製', '<Control><Shift>c'),
    ('paste', '貼上', '<Control><Shift>v'),
    ('new_tab', '新分頁', '<Control><Shift>t'),
    ('close_tab', '關閉分頁', '<Control><Shift>w'),
    ('new_window', '新視窗', '<Control><Shift>n'),
    ('next_tab', '下一個分頁', '<Control>Page_Down'),
    ('prev_tab', '上一個分頁', '<Control>Page_Up'),
    ('rename_tab', '重新命名分頁', '<Control><Shift>r'),
    ('zoom_in', '放大字型', '<Control>plus <Control>equal <Control>KP_Add'),
    ('zoom_out', '縮小字型', '<Control>KP_Subtract'),
    ('zoom_reset', '還原字型大小', '<Control>0 <Control>KP_0'),
    ('preferences', '開啟設定', '<Control><Shift>p'),
    ('toggle_width', '切換全形／半形', '<Shift>space'),
    ('cycle_scheme', '切換輸入法（注音／拼音／倉頡）', '<Control><Shift>space'),
]

# 1.3.0 的預設值：Ctrl+Shift+Tab 在一般終端機送出的內容與 Shift+Tab 相同（Claude Code 等用來切換 mode），
# 不應被拿去切換分頁。設定檔中仍是舊預設值時（用 1.3.0 的設定視窗存過），自動改成新的預設值（與 MATE Terminal 相同）
OLD_SHORTCUT_DEFAULTS = {
    'next_tab': '<Control>Tab',
    'prev_tab': '<Control><Shift>Tab',
}

# (區段, 名稱, 型別, 預設值, 說明)；型別：str、int:最小:最大、bool、choice:選項|…、order
OPTIONS = [
    ('terminal', 'font', 'str', 'Monospace 12', '字型與大小（例如 Monospace 12、Noto Sans Mono CJK TC 14）'),
    ('terminal', 'columns', 'int:20:1000', 100, '新視窗的大小（欄 × 列）'),
    ('terminal', 'rows', 'int:5:500', 30, ''),
    ('terminal', 'scrollback', 'int:-1:1000000', 10000, '捲動緩衝行數（-1 為不限）'),
    ('terminal', 'shell', 'str', '', '要執行的 shell（留空則使用 $SHELL）'),
    ('terminal', 'background', 'str', '#1e1e1e', '背景色與文字顏色'),
    ('terminal', 'foreground', 'str', '#d4d4d4', ''),
    ('terminal', 'cursor_shape', 'choice:block|ibeam|underline', 'block', '游標形狀：block（方塊）、ibeam（直線）、underline（底線）'),
    ('terminal', 'cursor_blink', 'choice:system|on|off', 'system', '游標閃爍：system（依系統設定）、on、off'),
    ('terminal', 'audible_bell', 'bool', False, '程式送出響鈴字元時發出聲音'),
    ('terminal', 'scroll_on_output', 'bool', False, '有新輸出時自動捲到最下面'),
    ('terminal', 'scroll_on_keystroke', 'bool', True, '按鍵時自動捲到最下面'),
    ('terminal', 'copy_on_select', 'bool', False, '選取文字時自動複製到剪貼簿'),
    ('terminal', 'always_show_tabs', 'bool', True, '一律顯示分頁列（關閉時只有兩個以上分頁才顯示）'),
    ('terminal', 'confirm_close', 'bool', True, '關閉仍有程式在執行的分頁或視窗前先確認'),
    ('terminal', 'shift_enter_newline', 'bool', True,
     'Shift+Enter 送出 Ctrl+J（換行字元），讓 ChipAgents 等命令列工具換行而不送出。\n'
     '終端機無法分辨 Shift+Enter 與 Enter（MATE Terminal 也一樣）；在 shell 中 Ctrl+J 與 Enter 相同'),
    ('terminal', 'system_input_method', 'bool', False,
     '使用系統（GTK／ibus）的輸入功能。預設關閉：它的 Ctrl+Shift+U、Ctrl+Shift+E（Unicode／表情符號輸入）\n'
     '會吃掉之後的按鍵，讓程式收不到快捷鍵。需要死鍵（dead key）或 Compose 鍵輸入歐洲語言字母時才開啟。'),
    ('ime', 'startup_mode', 'choice:off|zhuyin|pinyin|cangjie', 'off', '啟動時的輸入模式：off（英）、zhuyin、pinyin、cangjie'),
    ('ime', 'shift_toggle', 'bool', True, '單按 Shift 切換中／英（比照微軟注音）'),
    ('ime', 'cycle_order', 'order', 'zhuyin, pinyin, cangjie', '切換輸入法的順序（第一個為預設的中文輸入法）'),
    ('ime', 'associated_phrases', 'bool', False, '注音選字後顯示關聯詞（Shift+數字選取）'),
    ('ime', 'chinese_punctuation_without_ctrl', 'bool', False,
     '不按 Ctrl 的標點也輸出中文標點（例如 Shift+, → ，）。預設關閉，與微軟注音相同：\n'
     '注音與倉頡只有 Ctrl+符號（例如 Ctrl+, → ，）才是中文標點；拼音依原生習慣一律單按輸出中文標點'),
    ('ime', 'candidates_per_page', 'int:3:9', 9, '每頁候選字數（3–9）'),
    ('ime', 'learning', 'bool', True, '記住選過的字詞'),
    ('ime', 'zhuyin_max_length', 'int:4:60', 20, '組字區最多字數（超過時自動送出最前面的字）'),
]
OPTIONS += [('shortcuts', key, 'str', default, label) for (key, label, default) in SHORTCUTS]

# 設定名稱與程式中屬性名稱不同的項目（沿用舊名稱）
ATTR = {
    'associated_phrases': 'associated',
    'candidates_per_page': 'page_size',
    'zhuyin_max_length': 'max_syllables',
}

HEADER = u'# zhterm 設定檔（可以用設定視窗修改；手動修改時，註解要寫在單獨一行）\n'


def attr_name(section, key):
    if section == 'shortcuts':
        return 'shortcut_' + key
    return ATTR.get(key, key)


def config_dir():
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, 'zhterm')


def data_home():
    base = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return os.path.join(base, 'zhterm')


def _parse(kind, raw, default):
    raw = '' if raw is None else str(raw).strip()
    if kind == 'bool':
        low = raw.lower()
        if low in ('1', 'yes', 'true', 'on'):
            return True
        if low in ('0', 'no', 'false', 'off'):
            return False
        return default
    if kind.startswith('int:'):
        _k, lo, hi = kind.split(':')
        try:
            return min(int(hi), max(int(lo), int(raw)))
        except ValueError:
            return default
    if kind.startswith('choice:'):
        return raw if raw in kind[7:].split('|') else default
    if kind == 'order':
        order = []
        for x in raw.replace(',', ' ').split():
            if x in SCHEME_IDS and x not in order:   # 舊設定中的 off 直接略過
                order.append(x)
        return order or list(SCHEME_IDS)
    return raw


def _format(kind, value):
    if kind == 'bool':
        return 'true' if value else 'false'
    if kind == 'order':
        return ', '.join(value)
    return str(value)


class Config(object):
    def __init__(self, path=None):
        self.path = path or os.path.join(config_dir(), 'zhterm.conf')
        self.load_error = None
        # 不使用行尾註解：顏色值以 # 開頭（例如 #1e1e1e），會被誤判成註解
        cp = configparser.ConfigParser(interpolation=None)
        if os.path.exists(self.path):
            try:
                with io.open(self.path, encoding='utf-8') as f:
                    cp.read_file(f)
            except (IOError, OSError, UnicodeDecodeError, configparser.Error) as err:
                self.load_error = str(err)
                sys.stderr.write('zhterm: 無法讀取設定檔 %s（改用預設值）：%s\n' % (self.path, err))
                cp = configparser.ConfigParser(interpolation=None)
        for section, key, kind, default, _doc in OPTIONS:
            raw = cp.get(section, key, fallback=None) if cp.has_section(section) else None
            value = _parse(kind, default if raw is None else raw, _parse(kind, default, None))
            if section == 'terminal' and key == 'font' and not value:
                value = default
            setattr(self, attr_name(section, key), value)
        version = 1
        if cp.has_section('meta'):
            try:
                version = int(cp.get('meta', 'config_version', fallback='1'))
            except ValueError:
                version = 1
        if version < 2:
            defaults = dict((key, default) for (key, _label, default) in SHORTCUTS)
            for key, old in OLD_SHORTCUT_DEFAULTS.items():
                if getattr(self, 'shortcut_' + key) == old:
                    setattr(self, 'shortcut_' + key, defaults[key])

    def ime_options(self):
        return {'page_size': self.page_size, 'max_syllables': self.max_syllables, 'associated': self.associated,
                'chinese_punct': self.chinese_punctuation_without_ctrl}

    def shortcuts(self):
        """{功能: [加速鍵字串, ...]}"""
        return {key: getattr(self, 'shortcut_' + key).split() for (key, _l, _d) in SHORTCUTS}

    def to_ini(self):
        out = [HEADER]
        section = None
        for sec, key, kind, _default, doc in OPTIONS:
            if sec != section:
                section = sec
                out.append(u'\n[%s]\n' % sec)
                if sec == 'shortcuts':
                    out.append(u'# 快速鍵（GTK 格式，例如 <Control><Shift>c；多組以空白分隔；留空表示不使用）\n')
            if doc and sec != 'shortcuts':
                out.extend(u'# %s\n' % line for line in doc.split('\n'))
            elif sec == 'shortcuts':
                out.append(u'# %s\n' % doc)
            out.append(u'%s = %s\n' % (key, _format(kind, getattr(self, attr_name(sec, key)))))
        out.append(u'\n[meta]\nconfig_version = %d\n' % CONFIG_VERSION)
        return u''.join(out)

    def save(self):
        _atomic_write(self.path, self.to_ini())


def _atomic_write(path, content):
    """以獨立暫存檔寫入後取代目標檔案，避免多進程同時存檔互蓋。"""
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = '%s.%d.tmp' % (path, os.getpid())
    try:
        with io.open(tmp, 'w', encoding='utf-8') as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise


def default_config_text():
    """預設設定檔內容（zhterm.conf.example）"""
    return Config(os.path.join(os.sep, 'nonexistent', 'zhterm.conf')).to_ini()


class UserDictStore(object):
    """選字學習記錄：~/.local/share/zhterm/userdict.json"""

    def __init__(self, path=None):
        self.path = path or os.path.join(data_home(), 'userdict.json')

    def load(self):
        try:
            with io.open(self.path, encoding='utf-8') as f:
                data = json.load(f)
            return sanitize_user_dict(data)
        except (IOError, OSError, ValueError):
            return {}

    def save(self, data):
        _atomic_write(self.path, json.dumps(data, ensure_ascii=False))

    def mtime(self):
        """檔案的修改時間（偵測其他 zhterm 是否更新過）；檔案不存在時回傳 None"""
        try:
            return os.stat(self.path).st_mtime
        except OSError:
            return None
