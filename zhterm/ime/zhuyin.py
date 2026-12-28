# -*- coding: utf-8 -*-
"""注音輸入（標準／大千鍵盤排列），整句智慧選字，操作方式比照微軟注音

  1ㄅ 2ㄉ 3ˇ 4ˋ 5ㄓ 6ˊ 7˙ 8ㄚ 9ㄞ 0ㄢ -ㄦ
  qㄆ wㄊ eㄍ rㄐ tㄔ yㄗ uㄧ iㄛ oㄟ pㄣ
  aㄇ sㄋ dㄎ fㄑ gㄕ hㄘ jㄨ kㄜ lㄠ ;ㄤ
  zㄈ xㄌ cㄏ vㄒ bㄖ nㄙ mㄩ ,ㄝ .ㄡ /ㄥ
  空白鍵：一聲

組字區：
  ↓ 或 空白鍵（沒有注音符號時）  開啟候選字視窗
  ↑                         不開視窗，直接換成下一個候選字
  ← → Home End              移動游標；候選字是游標後面那個字（游標在最後時為最後一個字）
  Enter                     送出；Esc 清除整個組字區
候選字視窗：
  ↓ ↑ 移動、空白鍵／PageDown 下一頁、PageUp 上一頁、Tab 或 → 展開成表格、
  數字鍵或 Enter 選字（選字後游標移到下一個字）、Esc 關閉；最後一個候選是注音本身
關聯詞（設定開啟時）：選字後顯示接續的詞，Shift + 數字選取、空白鍵下一頁
符號、數字：依序放進組字區（見 base.py）；組字區中以 LIT 開頭的項目為原樣輸出的字元
"""

from .dictionary import walk, apply_preference, learned_score, top_entry
from .candidates import CandidateList, last_char_of
from .punctuation import Punctuator
from .base import SchemeBase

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
SHIFT_DIGITS = '!@#$%^&*('   # 美式鍵盤的 Shift+1 … Shift+9
LIT = '\x1f'                 # 組字區中原樣輸出的字元（符號、數字、英文）


def is_literal(syllable):
    return syllable.startswith(LIT)


class ZhuyinScheme(SchemeBase):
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
        self.pins = []          # [(start, end, text, 延後學習的 key 或 None)]
        self.partial = {'i': '', 'm': '', 'f': ''}
        self.cand = None        # 轉換候選字視窗
        self.assoc = None       # 關聯詞視窗

    def partial_text(self):
        return self.partial['i'] + self.partial['m'] + self.partial['f']

    def is_composing(self):
        return bool(self.syllables) or self.partial_text() != ''

    def has_window(self):
        return self.cand is not None or self.assoc is not None

    def has_candidate_window(self):
        return self.cand is not None

    def handle(self, inp):
        """inp: ('char', ch, last_char) 或 ('key', name)。回傳 dict（commit / bell / passthrough）"""
        if inp[0] == 'char':
            return self._char(inp[1], inp[2] if len(inp) > 2 else '')
        return self._key(inp[1])

    # ------------------------------------------------------------------
    def _char(self, ch, last_char):
        # 中文模式只輸入中文：大寫字母（Caps Lock 或 Shift）一律當成小寫的注音鍵
        if len(ch) == 1 and 'A' <= ch <= 'Z':
            ch = ch.lower()

        if self.assoc is not None:
            if ch in SHIFT_DIGITS:
                item = self.assoc.pick(SHIFT_DIGITS.index(ch))
                if item:
                    return self._select_assoc(item)
                return {}
            if ch == ' ':
                self.assoc.next_page()
                return {}
            self.assoc = None   # 其他按鍵：關閉關聯詞並照常處理

        if self.cand is not None:
            if ch in DIGITS:
                item = self.cand.pick(int(ch) - 1)
                if item:
                    self._select(item)
                return {}
            if ch == ' ':
                self.cand.next_page()
                return {}
            self.cand = None   # 其他按鍵：關閉候選窗並照常處理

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
                    if self.cand is None:          # 游標處是符號等沒有候選字的字元：當成空白
                        return self.insert_literal(' ')
                    return {}
                return self.type_literal(' ')
            return {'bell': '請先輸入注音符號（數字請用數字鍵盤，或按 Shift 切換英文）'}

        # 其他字元（標點、符號）：半形；組字區有內容時依序放進組字區
        if self.options.get('chinese_punct'):   # 舊版標點才需要前一個字（判斷 3.14 這類數字）
            last_char = last_char_of(self._text_before_cursor()) or last_char
        return self.type_literal(self.symbol_text(ch, last_char))

    def _key(self, name):
        if not self.is_composing():
            return {'passthrough': True}

        if self.assoc is not None:
            if name == 'Escape':
                self.assoc = None
                return {}
            if name == 'Tab':
                if self.assoc.expanded:
                    self.assoc.next_page()
                else:
                    self.assoc.expanded = True
                return {}
            if self.assoc.expanded:
                if name == 'Down':
                    self.assoc.move_row(1)
                    return {}
                if name == 'Up':
                    self.assoc.move_row(-1)
                    return {}
            if name == 'PageDown':
                self.assoc.next_page()
                return {}
            if name == 'PageUp':
                self.assoc.prev_page()
                return {}
            self.assoc = None

        c = self.cand
        if c is not None:
            if name == 'Down':
                c.move_row(1) if c.expanded else c.move(1)
            elif name == 'Up':
                c.move_row(-1) if c.expanded else c.move(-1)
            elif name in ('Right', 'Tab'):
                if c.expanded:
                    c.move(1)
                else:
                    c.expanded = True
            elif name == 'Left':
                c.move(-1) if c.expanded else c.prev_page()
            elif name == 'PageDown':
                c.next_page()
            elif name == 'PageUp':
                c.prev_page()
            elif name == 'Enter':
                item = c.current()
                if item:
                    self._select(item)
            elif name in ('Escape', 'Backspace'):
                self.cand = None
            else:
                self.cand = None
                return self._key(name)
            return {}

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
        if name == 'Up':
            if not p and n:
                self._cycle_candidate()
            return {}
        if name == 'Enter':
            return {'commit': self.flush()}
        if name == 'Escape':
            self.reset()   # 微軟注音：Esc 清除整個組字區
            return {}
        if name == 'Tab':
            return {'commit': self.flush(), 'passthrough': True}
        return {}

    # ------------------------------------------------------------------
    def _complete_syllable(self, reading):
        if not self.dict.has(reading):
            return {'bell': '查無此讀音：' + reading}
        self._insert_at(self.cursor, reading)
        self.cursor += 1
        self.partial = {'i': '', 'm': '', 'f': ''}
        return self._check_limit()

    def _insert_literal(self, text):
        """把字元依序放進組字區（游標處）；沒打完的注音會被刪掉（微軟注音的行為）"""
        self.partial = {'i': '', 'm': '', 'f': ''}
        self.cand = None
        self.assoc = None
        out = ''
        for ch in text:
            self._insert_at(self.cursor, LIT + ch)
            self.cursor += 1
            out += self._check_limit().get('commit', '')
        return {'commit': out} if out else {}

    def leave_chinese(self):
        """切換成英文：刪掉沒打完的注音，已組好的字留在組字區"""
        self.partial = {'i': '', 'm': '', 'f': ''}
        self.cand = None
        self.assoc = None
        return ''

    def _text_before_cursor(self):
        return ''.join(t for (s, e, t) in self._walk() if e <= self.cursor)

    def _check_limit(self):
        # 組字區太長時，自動送出最前面的詞
        limit = self._limit()
        out = ''
        while len(self.syllables) > limit:
            segs = self._walk()
            if not segs:
                break
            first = segs[0]
            k = first[1]
            self._learn_pins(lambda p: p[1] <= k)
            del self.syllables[:k]
            self.pins = [(s - k, e - k, t, l) for (s, e, t, l) in self.pins if s >= k]
            self.cursor = max(0, self.cursor - k)
            out += first[2]
        return {'commit': out} if out else {}

    def _insert_at(self, k, reading):
        self.syllables.insert(k, reading)
        self.pins = [((s + 1, e + 1, t, l) if s >= k else (s, e, t, l))
                     for (s, e, t, l) in self.pins if not (s < k < e)]

    def _remove_at(self, k):
        del self.syllables[k]
        self.pins = [((s - 1, e - 1, t, l) if s > k else (s, e, t, l))
                     for (s, e, t, l) in self.pins if not (s <= k < e)]

    @staticmethod
    def _pref_key(key):
        return 'zhuyin:' + key

    def _lookup(self, i, j):
        span = self.syllables[i:j]
        if any(is_literal(s) for s in span):
            return (span[0][1:], 0.0) if j - i == 1 else None
        for (s, e, t, _l) in self.pins:
            if s == i and e == j:
                return (t, 0.0)
            if s < j and i < e:
                return None
        key = '-'.join(self.syllables[i:j])
        entries = self.dict.get(key)
        if not entries:
            return (key, -100.0) if j - i == 1 else None
        preferred = self.user.preferred(self._pref_key(key))
        return learned_score(top_entry(entries, preferred), preferred, i, j, self._lookup, MAX_SPAN)

    def _walk(self):
        return walk(len(self.syllables), self._lookup, MAX_SPAN) or []

    def _target(self):
        """候選字的目標：游標後面那個字；游標在最後時為最後一個字"""
        n = len(self.syllables)
        return self.cursor if self.cursor < n else n - 1

    def _candidate_items(self):
        n = len(self.syllables)
        if not n:
            return []
        items = []
        if self.cursor < n:
            # 游標在中間：從游標開始的詞（長的在前）
            s = self.cursor
            spans = [(s, s + length) for length in range(min(MAX_SPAN, n - s), 0, -1)]
        else:
            # 游標在最後：以最後一個字結尾的詞（長的在前）
            spans = [(n - length, n) for length in range(min(MAX_SPAN, n), 0, -1)]
        for (s, e) in spans:
            if any(is_literal(x) for x in self.syllables[s:e]):
                continue
            key = '-'.join(self.syllables[s:e])
            entries = apply_preference(self.dict.get(key), self.user.preferred(self._pref_key(key)))
            for text, _score in entries:
                items.append({'text': text, 'start': s, 'end': e, 'key': key})
        # 最後一個候選字：注音本身
        t = self._target()
        reading = self.syllables[t]
        if is_literal(reading):
            return items
        if not any(i['text'] == reading and i['end'] - i['start'] == 1 for i in items):
            items.append({'text': reading, 'start': t, 'end': t + 1, 'key': reading, 'reading': True})
        return items

    def _open_candidates(self):
        items = self._candidate_items()
        self.cand = CandidateList(items, self.options['page_size']) if items else None

    def _replace_pin(self, start, end, text, learn_key=None):
        self.pins = [p for p in self.pins if not (p[0] < end and start < p[1])]
        self.pins.append((start, end, text, learn_key))

    def _select(self, item, advance=True):
        """從候選窗選字"""
        self._replace_pin(item['start'], item['end'], item['text'])
        if not item.get('reading'):
            self.user.pick(self._pref_key(item['key']), item['text'])
        self.cand = None
        if advance and self.cursor < len(self.syllables):
            self.cursor = item['end']   # 選字後游標移到所選的字詞後面
        if (self.options.get('associated') and not item.get('reading')
                and item['end'] == len(self.syllables)):
            self._open_assoc(item)

    def _cycle_candidate(self):
        """↑：不開候選窗，直接換成下一個候選字"""
        items = self._candidate_items()
        if not items:
            return
        t = self._target()
        current = next((seg for seg in self._walk() if seg[0] <= t < seg[1]), None)
        idx = -1
        if current is not None:
            cs, ce, ct = current
            for i, it in enumerate(items):
                if (it['start'], it['end'], it['text']) == current:
                    idx = i
                    break
            if idx < 0 and len(ct) == ce - cs:
                # 游標落在多字詞中間時，先比對目前單字，避免第一下 ↑ 無反應
                for i, it in enumerate(items):
                    if cs <= it['start'] and it['end'] <= ce and ct[it['start'] - cs:it['end'] - cs] == it['text']:
                        idx = i
                        break
        nxt = items[(idx + 1) % len(items)]
        # 連按 ↑ 會經過很多候選字，送出時才學習最後選定的字
        learn = None if nxt.get('reading') else self._pref_key(nxt['key'])
        self._replace_pin(nxt['start'], nxt['end'], nxt['text'], learn)

    def _open_assoc(self, item):
        items = []
        n_sel = item['end'] - item['start']
        for phrase, key in self.dict.associated(item['text'], item['key']):
            rest = key.split('-')[n_sel:]
            items.append({'text': phrase[len(item['text']):], 'phrase': phrase, 'key': key,
                          'start': item['start'], 'sel_end': item['end'], 'rest': rest})
        self.assoc = CandidateList(items, self.options['page_size'], kind='assoc') if items else None

    def _select_assoc(self, item):
        s, e, rest = item['start'], item['sel_end'], item['rest']
        for k, syl in enumerate(rest):
            self._insert_at(e + k, syl)
        end = e + len(rest)
        self._replace_pin(s, end, item['phrase'])
        self.user.pick(self._pref_key(item['key']), item['phrase'])
        if self.cursor >= e:
            self.cursor += len(rest)
        self.assoc = None
        return self._check_limit()

    def _learn_pins(self, predicate=lambda p: True):
        for p in self.pins:
            if p[3] and predicate(p):
                self.user.pick(p[3], p[2])

    def _split_preedit(self):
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
        return before, self.partial_text(), after

    def flush(self):
        """送出目前組字結果（整句轉換），並清空組字區"""
        before, p, after = self._split_preedit()
        text = before + p + after
        self._learn_pins()
        self.reset()
        return text

    def view(self):
        before, p, after = self._split_preedit()
        window = self.cand if self.cand is not None else self.assoc
        return {
            'preedit': before + p + after,
            'caret': None if self.cursor == len(self.syllables) else len(before + p),
            'candidates': window.view() if window is not None else None,
        }
