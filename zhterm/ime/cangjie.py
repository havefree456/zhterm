# -*- coding: utf-8 -*-
"""倉頡輸入（字碼來源：Unicode Unihan kCangjie），依常用度排序

  a日 b月 c金 d木 e水 f火 g土 h竹 i戈 j十 k大 l中 m一
  n弓 o人 p心 q手 r口 s尸 t廿 u山 v女 w田 x難 y卜 z重

  最多五碼；* 為萬用字元（例如 a*r）
  空白鍵 / Enter：選擇反白的候選字；1–9：選字；- =：翻頁
"""

from .dictionary import apply_preference
from .candidates import CandidateList, last_char_of
from .punctuation import Punctuator

RADICALS = '日月金木水火土竹戈十大中一弓人心手口尸廿山女田難卜重'
MAX_CODE = 5
MAX_PREFIX = 100
DIGITS = '123456789'
LOWER = 'abcdefghijklmnopqrstuvwxyz'


class CangjieScheme(object):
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

    def handle(self, inp):
        if inp[0] == 'char':
            return self._char(inp[1], inp[2] if len(inp) > 2 else '')
        return self._key(inp[1])

    def _char(self, ch, last_char):
        # 中文模式只輸入中文：大寫字母（Caps Lock 或 Shift）一律當成小寫的倉頡碼
        if len(ch) == 1 and 'A' <= ch <= 'Z':
            ch = ch.lower()
        if len(ch) == 1 and ch in LOWER:
            if len(self.code.replace('*', '')) >= MAX_CODE:
                return {'bell': '倉頡碼最多五碼'}
            self.code += ch
            self._refresh()
            return {}
        if self.is_composing():
            if ch == '*':
                if not self.code.endswith('*'):
                    self.code += '*'
                self._refresh()
                return {}
            if len(ch) == 1 and ch in DIGITS:
                item = self.cand.pick(int(ch) - 1) if self.cand else None
                return self._select(item) if item else {}
            if ch == ' ':
                item = self.cand.current() if self.cand else None
                return self._select(item) if item else {'bell': '查無此字碼'}
            if ch == '-':
                if self.cand:
                    self.cand.prev_page()
                return {}
            if ch == '=':
                if self.cand:
                    self.cand.next_page()
                return {}
            if ch == '0':
                return {}
            pre = self.flush()
            punct = self.punct.convert(ch, last_char_of(pre) or last_char) if self.options['full_width'] else None
            return {'commit': pre + (punct or ch)}
        punct = self.punct.convert(ch, last_char) if self.options['full_width'] else None
        return {'commit': punct or ch}

    def _key(self, name):
        if not self.is_composing():
            return {'passthrough': True}
        if name == 'Backspace':
            self.code = self.code[:-1]
            if self.code:
                self._refresh()
            else:
                self.reset()
            return {}
        if name == 'Enter':
            item = self.cand.current() if self.cand else None
            if item:
                return self._select(item)
            self.reset()
            return {}
        if name == 'Escape':
            self.reset()
            return {}
        if name == 'Tab':
            return {'commit': self.flush(), 'passthrough': True}
        if self.cand:
            # 直式候選窗：↑↓ 移動反白，←→ 與 PageUp/PageDown 換頁
            if name == 'Up':
                self.cand.move(-1)
            elif name == 'Down':
                self.cand.move(1)
            elif name in ('Left', 'PageUp'):
                self.cand.prev_page()
            elif name in ('Right', 'PageDown'):
                self.cand.next_page()
        return {}

    def has_window(self):
        return self.cand is not None and len(self.cand) > 0

    def _lookup(self):
        code = self.code
        if '*' in code:
            return [{'text': t} for t in self.dict.wildcard(code)]
        exact = apply_preference(tuple((t, 0.0) for t in self.dict.exact(code)),
                                 self.user.preferred('cangjie:' + code))
        items = [{'text': t} for (t, _s) in exact]
        if len(code) < MAX_CODE:
            items.extend({'text': t, 'prefix': True} for t in self.dict.prefix(code, MAX_PREFIX))
        return items

    def _refresh(self):
        self.cand = CandidateList(self._lookup(), self.options['page_size'])

    def _select(self, item):
        if '*' not in self.code and not item.get('prefix'):
            self.user.pick('cangjie:' + self.code, item['text'])
        self.reset()
        return {'commit': item['text']}

    def flush(self):
        """送出反白的候選字（沒有候選字則捨棄）"""
        item = self.cand.current() if self.cand else None
        self.reset()
        return item['text'] if item else ''

    def view(self):
        pre = ''.join('＊' if c == '*' else RADICALS[ord(c) - 97] for c in self.code)
        return {
            'preedit': pre,
            'caret': None,
            'candidates': self.cand.view() if self.cand is not None and len(self.cand) else None,
        }
