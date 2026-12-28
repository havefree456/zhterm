# -*- coding: utf-8 -*-
"""倉頡輸入（字碼來源：Unicode Unihan kCangjie），比照傳統微軟倉頡

  a日 b月 c金 d木 e水 f火 g土 h竹 i戈 j十 k大 l中 m一
  n弓 o人 p心 q手 r口 s尸 t廿 u山 v女 w田 x難 y卜 z重

  最多五碼；* 為萬用字元（例如 a*r）
  空白鍵：查詢字碼；只有 1 個字時直接送出，有多個候選字時開啟候選視窗（再按空白鍵翻下一頁）
  候選視窗：1–9／Enter 選字並直接送出；打下一字根會自動送出反白字並起新碼；Backspace 關閉候選窗並保留字碼
  中文模式大寫字母仍當成字根；符號依預設規則（Ctrl+符號 為中文符號，單按為半形）
"""

from .dictionary import apply_preference
from .candidates import CandidateList
from .punctuation import Punctuator
from .base import SchemeBase

RADICALS = '日月金木水火土竹戈十大中一弓人心手口尸廿山女田難卜重'
MAX_CODE = 5
DIGITS = '123456789'
LOWER = 'abcdefghijklmnopqrstuvwxyz'


class CangjieScheme(SchemeBase):
    id = 'cangjie'

    def __init__(self, dic, user, options):
        self.dict = dic
        self.user = user
        self.options = options
        self.punct = Punctuator('letters')
        self.reset()

    def reset(self):
        self.code = ''
        self.cand = None

    def is_composing(self):
        return bool(self.code)

    def has_window(self):
        return self.cand is not None and len(self.cand) > 0

    def handle(self, inp):
        if inp[0] == 'char':
            return self._char(inp[1], inp[2] if len(inp) > 2 else '')
        return self._key(inp[1])

    def _commit_item(self, item):
        if '*' not in self.code:
            self.user.pick('cangjie:' + self.code, item['text'])
        text = item['text']
        self.reset()
        return text

    def _char(self, ch, last_char):
        # 中文模式只輸入中文：大寫字母（Caps Lock 或 Shift）一律當成小寫的倉頡碼
        if len(ch) == 1 and 'A' <= ch <= 'Z':
            ch = ch.lower()

        if self.cand is not None:
            if len(ch) == 1 and ch in DIGITS:
                item = self.cand.pick(int(ch) - 1)
                return {'commit': self._commit_item(item)} if item else {}
            if ch == ' ' or ch == '=':
                self.cand.next_page()
                return {}
            if ch == '-':
                self.cand.prev_page()
                return {}
            if ch == '0':
                return {}
            if len(ch) == 1 and ch in LOWER:
                committed = self._commit_item(self.cand.current())
                self.code = ch
                return {'commit': committed}
            committed = self._commit_item(self.cand.current())
            sym = self._width(self.symbol_text(ch, committed[-1:] or last_char))
            return {'commit': committed + sym}

        if len(ch) == 1 and ch in LOWER:
            if len(self.code.replace('*', '')) >= MAX_CODE:
                return {'bell': '倉頡碼最多五碼'}
            self.code += ch
            return {}

        if self.code:
            if ch == '*':
                if not self.code.endswith('*'):
                    self.code += '*'
                return {}
            if ch == ' ':
                items = self._lookup()
                if not items:
                    return {'bell': '查無此字碼'}
                if len(items) == 1:
                    return {'commit': self._commit_item(items[0])}
                self.cand = CandidateList(items, self.options['page_size'])
                return {}
            return {'bell': '請先按空白鍵組字（或按 Esc 清除）'}

        return {'commit': self._width(self.symbol_text(ch, last_char))}

    def _insert_literal(self, text):
        """Ctrl+符號、特殊輸入或非 1–9 數字鍵盤：有候選窗時先送出反白字，否則清除未完字碼"""
        if self.cand is not None:
            committed = self._commit_item(self.cand.current())
            return {'commit': committed + text}
        self.reset()
        return {'commit': text}

    def leave_chinese(self):
        """切換成英文：清除未完字碼"""
        self.reset()
        return ''

    def _key(self, name):
        if not self.is_composing():
            return {'passthrough': True}
        if name == 'Backspace':
            if self.cand is not None:
                self.cand = None
            else:
                self.code = self.code[:-1]
            return {}
        if name == 'Enter':
            if self.cand is not None:
                return {'commit': self._commit_item(self.cand.current())}
            items = self._lookup()
            if items:
                return {'commit': self._commit_item(items[0])}
            self.reset()
            return {'bell': '查無此字碼'}
        if name == 'Escape':
            self.reset()
            return {}
        if name == 'Tab':
            if self.cand is not None:
                if self.cand.expanded:
                    self.cand.move(1)
                else:
                    self.cand.expanded = True
                return {}
            self.reset()
            return {'passthrough': True}
        if self.cand is not None:
            # 直式候選窗／展開表格：↑↓ 移動反白，←→ 與 PageUp/PageDown 換頁或左右移動
            if name == 'Up':
                self.cand.move_row(-1) if self.cand.expanded else self.cand.move(-1)
            elif name == 'Down':
                self.cand.move_row(1) if self.cand.expanded else self.cand.move(1)
            elif name == 'Left':
                self.cand.move(-1) if self.cand.expanded else self.cand.prev_page()
            elif name == 'Right':
                self.cand.move(1) if self.cand.expanded else self.cand.next_page()
            elif name == 'PageUp':
                self.cand.prev_page()
            elif name == 'PageDown':
                self.cand.next_page()
        return {}

    def _lookup(self):
        code = self.code
        if '*' in code:
            return [{'text': t} for t in self.dict.wildcard(code)]
        exact = apply_preference(tuple((t, 0.0) for t in self.dict.exact(code)),
                                 self.user.preferred('cangjie:' + code))
        return [{'text': t} for (t, _s) in exact]

    def flush(self):
        """有候選窗時送出反白字；僅有字碼未查字時清除"""
        if self.cand is not None:
            return self._commit_item(self.cand.current())
        self.reset()
        return ''

    def view(self):
        pre = ''.join('＊' if c == '*' else RADICALS[ord(c) - 97] for c in self.code)
        return {
            'preedit': pre,
            'caret': None,
            'candidates': self.cand.view() if self.cand is not None and len(self.cand) else None,
        }
