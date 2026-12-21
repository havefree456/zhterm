# -*- coding: utf-8 -*-
"""拼音輸入（無聲調，輸出繁體），支援整句轉換、分段選字、聲母簡拼（例如 zgr → 中國人）

  a–z    拼音（ü 可用 v 代替，例如 lv、nve）
  '      音節分隔（例如 xi'an）
  空白鍵  選擇反白的候選字
  1–9    選擇候選字
  - =    上一頁／下一頁
  Enter  送出組字區
選好的字留在組字區，符號、數字依序放進組字區（見 base.py），按 Enter 才送出
"""

from .dictionary import walk, apply_preference, learned_score
from .candidates import CandidateList, last_char_of
from .punctuation import Punctuator
from .base import SchemeBase

MAX_SPAN = 8
MAX_COMBOS = 3000
MAX_ITEMS = 600
MAX_RAW = 60
MAX_SEGS = 20
DIGITS = '123456789'
LOWER = 'abcdefghijklmnopqrstuvwxyz'


class PinyinScheme(SchemeBase):
    id = 'pinyin'

    def __init__(self, dic, table, user, options):
        self.dict = dic
        self.table = table
        self.user = user
        self.options = options
        self.punct = Punctuator('letters')
        self.reset()

    def reset(self):
        self.raw = ''
        self.parts = []     # 組字區中已選好的部分 [(text, 拼音字母；原樣輸出的字元為 None)]
        self.segs = []
        self.cand = None
        self._cache = {}

    def is_composing(self):
        return bool(self.raw) or bool(self.parts)

    def handle(self, inp):
        if inp[0] == 'char':
            return self._char(inp[1], inp[2] if len(inp) > 2 else '')
        return self._key(inp[1])

    # ------------------------------------------------------------------
    def _char(self, ch, last_char):
        # 中文模式只輸入中文：大寫字母（Caps Lock 或 Shift）一律當成小寫的拼音
        if len(ch) == 1 and 'A' <= ch <= 'Z':
            ch = ch.lower()
        if len(ch) == 1 and ch in LOWER:
            if len(self.raw) >= MAX_RAW:
                return {'bell': '拼音過長，請先選字或按 Enter 送出'}
            nxt = self.raw + ch
            segs = self.table.segment(nxt)
            # 不接受組不成拼音的字母（例如以 i、u、v 開頭），避免把英文字母當成結果送出
            if any(s.kind == 'raw' for s in segs):
                return {'bell': '「%s」不是有效的拼音' % nxt.replace("'", '')}
            if len(segs) > MAX_SEGS:
                return {'bell': '拼音過長，請先選字或按 Enter 送出'}
            self.raw = nxt
            self._refresh()
            return {}

        if self.raw:
            # 有還沒轉換的拼音（候選字視窗開著）：分隔、選字、翻頁
            if ch == "'":
                if not self.raw.endswith("'"):
                    self.raw += "'"
                self._refresh()
                return {}
            if len(ch) == 1 and ch in DIGITS:
                item = self.cand.pick(int(ch) - 1) if self.cand else None
                return self._select(item) if item else {}
            if ch == ' ':
                item = self.cand.current() if self.cand else None
                return self._select(item) if item else {}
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

        # 其他字元（標點、符號、數字）：半形；組字區有內容時依序放進組字區
        if self.options.get('chinese_punct'):   # 舊版標點：先把拼音轉好，才能判斷前一個字
            self._freeze()
            last_char = last_char_of(''.join(t for (t, _r) in self.parts)) or last_char
        return self.type_literal(self.symbol_text(ch, last_char))

    def _insert_literal(self, text):
        """把字元依序放進組字區：還沒轉換的拼音先轉成中文"""
        self._freeze()
        self.parts.extend((ch, None) for ch in text)
        return self._check_limit()

    def _check_limit(self):
        """組字區太長時，自動送出最前面選好的部分"""
        out = ''
        while len(self.parts) > 1 and sum(len(t) for (t, _r) in self.parts) > self._limit():
            out += self.parts.pop(0)[0]
        return {'commit': out} if out else {}

    def leave_chinese(self):
        """切換成英文：還沒轉換的拼音字母當成英文留在組字區"""
        if self.raw:
            self.parts.extend((ch, None) for ch in self.raw.replace("'", ''))   # 逐字保留，Backspace 一次刪一個
            self.raw = ''
            self._refresh()

    def _freeze(self):
        if self.raw:
            text = (self._sentence(len(self.segs)) if self.segs else None) or self.raw
            self.parts.append((text, self.raw))
            self.raw = ''
            self._refresh()

    def _key(self, name):
        if not self.is_composing():
            return {'passthrough': True}
        if name == 'Backspace':
            if self.raw:
                self.raw = self.raw[:-1]
            elif self.parts:
                _text, raw = self.parts.pop()
                if raw:   # 選好的字：還原成拼音字母重新轉換
                    self.raw = raw
            if not self.raw and not self.parts:
                self.reset()
            else:
                self._refresh()
            return {}
        if name == 'Enter':
            # 送出整個組字區（轉換後的中文；不送出英文字母）
            return {'commit': self.flush()}
        if name == 'Escape':
            self.reset()
            return {}
        if name == 'Tab':
            if self.cand and len(self.cand) > 0:
                if self.cand.expanded:
                    self.cand.move(1)
                else:
                    self.cand.expanded = True
                return {}
            return {'commit': self.flush(), 'passthrough': True}
        if self.cand and len(self.cand) > 0:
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

    def has_window(self):
        return self.cand is not None and len(self.cand) > 0

    # ------------------------------------------------------------------
    def _refresh(self):
        self._cache = {}
        self.segs = self.table.segment(self.raw)
        self.cand = CandidateList(self._build_candidates(), self.options['page_size']) if self.segs else None

    def _pref_key(self, i, j):
        segs = self.segs[i:j]
        if any(s.kind != 'full' for s in segs):
            return None
        return 'pinyin:' + "'".join(s.text for s in segs)

    def _span_entries(self, i, j):
        """第 i 到 j 個音節所有可能的詞（分數高到低）"""
        ck = (i, j)
        if ck in self._cache:
            return self._cache[ck]
        segs = self.segs[i:j]
        result = ()
        if any(s.kind == 'raw' for s in segs):
            if j - i == 1:
                result = ((segs[0].text, -100.0),)
        else:
            merged = {}

            def add_all(entries):
                for text, score in entries:
                    old = merged.get(text)
                    if old is None or score > old:
                        merged[text] = score

            combos = 1
            for s in segs:
                combos *= len(s.options)
            if combos <= MAX_COMBOS:
                # 組合數少：直接列舉所有注音組合查表
                def rec(k, key):
                    if k == len(segs):
                        add_all(self.dict.get_toneless(key))
                        return
                    for o in segs[k].options:
                        rec(k + 1, o if k == 0 else key + '-' + o)
                rec(0, '')
            else:
                # 組合數多（簡拼）：依第一個音節取出候選詞，再逐一比對其餘音節
                sets = [set(s.options) for s in segs]
                n = len(segs)
                for first in segs[0].options:
                    for tk in self.dict.get_toneless_by_first(first):
                        if tk.count('-') != n - 1:
                            continue
                        syls = tk.split('-')
                        if all(syls[k] in sets[k] for k in range(1, n)):
                            add_all(self.dict.get_toneless(tk))
            result = tuple(sorted(merged.items(), key=lambda e: -e[1]))
            pk = self._pref_key(i, j)
            if pk:
                result = apply_preference(result, self.user.preferred(pk))
        self._cache[ck] = result
        return result

    def _lookup_top(self, i, j):
        lst = self._span_entries(i, j)
        if not lst:
            return None
        # 學過的詞會被排在最前面；以最高分參與整句計算
        best = max(e[1] for e in lst)
        top = lst[0] if lst[0][1] == best else (lst[0][0], best)
        pk = self._pref_key(i, j)
        preferred = self.user.preferred(pk) if pk else ()
        return learned_score(top, preferred, i, j, self._lookup_top, MAX_SPAN)

    def _sentence(self, n):
        segs = walk(n, self._lookup_top, MAX_SPAN)
        return ''.join(t for (_s, _e, t) in segs) if segs else None

    def _build_candidates(self):
        n = len(self.segs)
        items = []
        seen = set()

        def add(text, count):
            k = (count, text)
            if k in seen:
                return
            seen.add(k)
            items.append({'text': text, 'count': count})

        if n >= 2:
            s = self._sentence(n)
            if s:
                add(s, n)
        length = min(n, MAX_SPAN)
        while length >= 1 and len(items) < MAX_ITEMS:
            for text, _score in self._span_entries(0, length):
                add(text, length)
                if len(items) >= MAX_ITEMS:
                    break
            length -= 1
        return items

    def _select(self, item):
        end = self.segs[item['count'] - 1].end
        while end < len(self.raw) and self.raw[end] == "'":
            end += 1
        pk = self._pref_key(0, item['count']) if item['count'] <= MAX_SPAN else None
        if pk:
            self.user.pick(pk, item['text'])
        self.parts.append((item['text'], self.raw[:end]))
        self.raw = self.raw[end:]
        self._refresh()   # 選好的字留在組字區，按 Enter 才送出
        return self._check_limit()

    def flush(self):
        """送出整句轉換結果"""
        out = ''.join(t for (t, _r) in self.parts)
        if self.segs:
            out += self._sentence(len(self.segs)) or self.raw
        self.reset()
        return out

    def view(self):
        pre = ''.join(t for (t, _r) in self.parts) + "'".join(s.text for s in self.segs)
        if self.raw.endswith("'"):
            pre += "'"
        return {
            'preedit': pre,
            'caret': None,
            'candidates': self.cand.view() if self.cand is not None and len(self.cand) else None,
        }
