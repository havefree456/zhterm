# -*- coding: utf-8 -*-
"""注音輸入（標準／大千鍵盤排列），整句智慧選字

  1ㄅ 2ㄉ 3ˇ 4ˋ 5ㄓ 6ˊ 7˙ 8ㄚ 9ㄞ 0ㄢ -ㄦ
  qㄆ wㄊ eㄍ rㄐ tㄔ yㄗ uㄧ iㄛ oㄟ pㄣ
  aㄇ sㄋ dㄎ fㄑ gㄕ hㄘ jㄨ kㄜ lㄠ ;ㄤ
  zㄈ xㄌ cㄏ vㄒ bㄖ nㄙ mㄩ ,ㄝ .ㄡ /ㄥ
  空白鍵：一聲
"""

from .dictionary import walk, apply_preference, top_entry
from .candidates import CandidateList, last_char_of
from .punctuation import Punctuator

LAYOUT = {
    '1': 'ㄅ', 'q': 'ㄆ', 'a': 'ㄇ', 'z': 'ㄈ',
    '2': 'ㄉ', 'w': 'ㄊ', 's': 'ㄋ', 'x': 'ㄌ',
    'e': 'ㄍ', 'd': 'ㄎ', 'c': 'ㄏ',
    'r': 'ㄐ', 'f': 'ㄑ', 'v': 'ㄒ',
    '5': 'ㄓ', 't': 'ㄔ', 'g': 'ㄕ', 'b': 'ㄖ',
    'y': 'ㄗ', 'h': 'ㄘ', 'n': 'ㄙ',
    'u': 'ㄧ', 'j': 'ㄨ', 'm': 'ㄩ',
    '8': 'ㄚ', 'i': 'ㄛ', 'k': 'ㄜ', ',': 'ㄝ',
    '9': 'ㄞ', 'o': 'ㄟ', 'l': 'ㄠ', '.': 'ㄡ',
    '0': 'ㄢ', 'p': 'ㄣ', ';': 'ㄤ', '/': 'ㄥ',
    '-': 'ㄦ',
}
TONES = {'6': 'ˊ', '3': 'ˇ', '4': 'ˋ', '7': '˙'}
INITIALS = 'ㄅㄆㄇㄈㄉㄊㄋㄌㄍㄎㄏㄐㄑㄒㄓㄔㄕㄖㄗㄘㄙ'
MEDIALS = 'ㄧㄨㄩ'
MAX_SPAN = 8
DIGITS = '123456789'


class ZhuyinScheme(object):
    id = 'zhuyin'

    def __init__(self, dic, user, options):
        self.dict = dic
        self.user = user
        self.options = options
        self.punct = Punctuator('zhuyin')
        self.reset()

    def reset(self):
        self.syllables = []
        self.cursor = 0
        self.pins = []          # [(start, end, text)]
        self.partial = {'i': '', 'm': '', 'f': ''}
        self.cand = None

    def partial_text(self):
        return self.partial['i'] + self.partial['m'] + self.partial['f']

    def is_composing(self):
        return bool(self.syllables) or self.partial_text() != ''

    def handle(self, inp):
        """inp: ('char', ch, last_char) 或 ('key', name)。回傳 dict（commit / bell / passthrough）"""
        if inp[0] == 'char':
            return self._char(inp[1], inp[2] if len(inp) > 2 else '')
        return self._key(inp[1])

    # ------------------------------------------------------------------
    def _char(self, ch, last_char):
        if self.cand is not None:
            if ch in DIGITS:
                item = self.cand.pick(int(ch) - 1)
                if item:
                    self._select(item)
                return {}
            if ch == ' ':
                self.cand.next_page()
                return {}
            self.cand = None  # 其他按鍵：關閉候選窗並照常處理

        comp = LAYOUT.get(ch)
        if comp:
            if comp in INITIALS:
                self.partial['i'] = comp
            elif comp in MEDIALS:
                self.partial['m'] = comp
            else:
                self.partial['f'] = comp
            return {}

        if ch == ' ' or ch in TONES:
            p = self.partial_text()
            if p:
                return self._complete_syllable(p + ('' if ch == ' ' else TONES[ch]))
            if ch == ' ':
                if self.syllables:
                    self._open_candidates()
                    return {}
                return {'commit': ' '}
            return {'bell': '請先輸入注音符號（數字請用數字鍵盤，或按 Shift+Space 切換英文）'}

        # 其他字元（大寫英文、標點、符號）：先送出組字內容，再輸入該字元
        pre = self.flush()
        punct = self.punct.convert(ch, last_char_of(pre) or last_char) if self.options['full_width'] else None
        return {'commit': pre + (punct or ch)}

    def _key(self, name):
        if not self.is_composing():
            return {'passthrough': True}

        if self.cand is not None:
            if name == 'Left':
                self.cand.move(-1)
                return {}
            if name == 'Right':
                self.cand.move(1)
                return {}
            if name in ('Up', 'PageUp'):
                self.cand.prev_page()
                return {}
            if name in ('Down', 'PageDown'):
                self.cand.next_page()
                return {}
            if name == 'Enter':
                item = self.cand.current()
                if item:
                    self._select(item)
                return {}
            if name in ('Escape', 'Backspace'):
                self.cand = None
                return {}
            self.cand = None

        p = self.partial_text()
        n = len(self.syllables)
        if name == 'Backspace':
            if p:
                for slot in ('f', 'm', 'i'):
                    if self.partial[slot]:
                        self.partial[slot] = ''
                        break
            elif self.cursor > 0:
                self._remove_at(self.cursor - 1)
                self.cursor -= 1
            return {}
        if name == 'Delete':
            if not p and self.cursor < n:
                self._remove_at(self.cursor)
            return {}
        if name in ('Left', 'Right'):
            if p:
                return {'bell': '請先完成目前的注音'}
            if name == 'Left' and self.cursor > 0:
                self.cursor -= 1
            if name == 'Right' and self.cursor < n:
                self.cursor += 1
            return {}
        if name == 'Home':
            if not p:
                self.cursor = 0
            return {}
        if name == 'End':
            if not p:
                self.cursor = n
            return {}
        if name == 'Down':
            if not p and n:
                self._open_candidates()
            return {}
        if name == 'Enter':
            return {'commit': self.flush()}
        if name == 'Escape':
            if p:
                self.partial = {'i': '', 'm': '', 'f': ''}
            else:
                self.reset()
            return {}
        return {}

    # ------------------------------------------------------------------
    def _complete_syllable(self, reading):
        if not self.dict.has(reading):
            return {'bell': '查無此讀音：' + reading}
        self._insert_at(self.cursor, reading)
        self.cursor += 1
        self.partial = {'i': '', 'm': '', 'f': ''}

        # 組字區太長時，自動送出最前面的詞
        limit = max(4, int(self.options['max_syllables']))
        if len(self.syllables) > limit:
            first = self._walk()[0]
            k = first[1]
            del self.syllables[:k]
            self.pins = [(s - k, e - k, t) for (s, e, t) in self.pins if s >= k]
            self.cursor = max(0, self.cursor - k)
            return {'commit': first[2]}
        return {}

    def _insert_at(self, k, reading):
        self.syllables.insert(k, reading)
        self.pins = [((s + 1, e + 1, t) if s >= k else (s, e, t))
                     for (s, e, t) in self.pins if not (s < k < e)]

    def _remove_at(self, k):
        del self.syllables[k]
        self.pins = [((s - 1, e - 1, t) if s > k else (s, e, t))
                     for (s, e, t) in self.pins if not (s <= k < e)]

    @staticmethod
    def _pref_key(key):
        return 'zhuyin:' + key

    def _lookup(self, i, j):
        for (s, e, t) in self.pins:
            if s == i and e == j:
                return (t, 0.0)
            if s < j and i < e:
                return None
        key = '-'.join(self.syllables[i:j])
        entries = self.dict.get(key)
        if not entries:
            return (key, -100.0) if j - i == 1 else None
        return top_entry(entries, self.user.preferred(self._pref_key(key)))

    def _walk(self):
        return walk(len(self.syllables), self._lookup, MAX_SPAN) or []

    def _open_candidates(self):
        n = len(self.syllables)
        e = min(n, max(self.cursor, 1))
        items = []
        for length in range(min(MAX_SPAN, e), 0, -1):
            s = e - length
            key = '-'.join(self.syllables[s:e])
            entries = apply_preference(self.dict.get(key), self.user.preferred(self._pref_key(key)))
            for text, _score in entries:
                items.append({'text': text, 'start': s, 'end': e, 'key': key})
        self.cand = CandidateList(items, self.options['page_size']) if items else None

    def _select(self, item):
        self.pins = [(s, e, t) for (s, e, t) in self.pins if not (s < item['end'] and item['start'] < e)]
        self.pins.append((item['start'], item['end'], item['text']))
        self.user.pick(self._pref_key(item['key']), item['text'])
        self.cand = None

    def flush(self):
        """送出目前組字結果（整句轉換），並清空組字區"""
        text = ''.join(t for (_s, _e, t) in self._walk()) + self.partial_text()
        self.reset()
        return text

    def view(self):
        segs = self._walk()
        c = self.cursor
        before = ''
        after = ''
        for (s, e, t) in segs:
            if e <= c:
                before += t
            elif s >= c:
                after += t
            elif len(t) == e - s:   # 游標落在詞中間：依字數切開
                before += t[:c - s]
                after += t[c - s:]
            else:
                before += t
        p = self.partial_text()
        return {
            'preedit': before + p + after,
            'caret': None if c == len(self.syllables) else len(before + p),
            'candidates': self.cand.view() if self.cand is not None else None,
        }
