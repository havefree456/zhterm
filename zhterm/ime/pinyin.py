# -*- coding: utf-8 -*-
"""拼音輸入（無聲調，輸出繁體），比照微軟／搜狗拼音的原生操作

  a–z / A–Z  拼音（ü 可用 v 代替，例如 lv、nve）或原始英文字母（如 git、GitHub）
  '          音節分隔（例如 xi'an）
  空白鍵      選擇反白的候選字（無候選字時直接送出原始英文＋空白）
  1–9        選擇候選字；全部音節選完立即上屏
  - =        上一頁／下一頁
  Enter      送出原始英文字母（與微軟／搜狗拼音相同）
  Shift      切換英文時直接送出已選字＋原始英文字母
  標點符號    單按即輸出中文標點（如 , → ，、? → ？）；數字後的 . , 維持半形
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


def _is_ascii_letter(ch):
    return len(ch) == 1 and ('a' <= ch <= 'z' or 'A' <= ch <= 'Z')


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
        self.parts = []     # 已選好的前半段 [(text, 對應的原始拼音字母)]
        self.segs = []
        self.cand = None
        self._cache = {}

    def is_composing(self):
        return bool(self.raw) or bool(self.parts)

    def has_window(self):
        return self.cand is not None and len(self.cand) > 0

    def symbol_text(self, ch, last_char=''):
        """拼音依原生習慣：單按標點符號即輸出中文標點（不受 chinese_punctuation_without_ctrl 限制）"""
        return self.punct.convert(ch, last_char) or ch

    def _has_raw(self):
        return any(s.kind == 'raw' for s in self.segs)

    def handle(self, inp):
        if inp[0] == 'char':
            return self._char(inp[1], inp[2] if len(inp) > 2 else '')
        return self._key(inp[1])

    # ------------------------------------------------------------------
    def _char(self, ch, last_char):
        if _is_ascii_letter(ch):
            if len(self.raw) >= MAX_RAW:
                return {'bell': '拼音過長，請先選字或按 Enter 送出'}
            nxt = self.raw + ch
            segs = self.table.segment(nxt.lower())
            if len(segs) > MAX_SEGS:
                return {'bell': '拼音過長，請先選字或按 Enter 送出'}
            self.raw = nxt
            self._refresh()
            return {}

        if self.raw:
            if ch == "'":
                if not self.raw.endswith("'"):
                    self.raw += "'"
                self._refresh()
                return {}
            if len(ch) == 1 and ch in DIGITS:
                item = self.cand.pick(int(ch) - 1) if self.cand else None
                return self._select(item) if item else {}
            if ch == ' ':
                if self.cand and len(self.cand) > 0:
                    return self._select(self.cand.current())
                out = ''.join(t for (t, _r) in self.parts) + self._width(self.raw + ' ')
                self.reset()
                return {'commit': out}
            if ch == '-' and self.cand and len(self.cand) > 0:
                self.cand.prev_page()
                return {}
            if ch == '=' and self.cand and len(self.cand) > 0:
                self.cand.next_page()
                return {}
            if ch == '0' and self.cand and len(self.cand) > 0:
                return {}
        elif self.parts and ch == ' ':
            out = ''.join(t for (t, _r) in self.parts)
            self.reset()
            return {'commit': out}

        # 其他字元（標點、符號、數字）：若有未選拼音則先轉換，並與符號一起立即上屏
        prefix = self._convert_pending() if self.is_composing() else ''
        prev = last_char_of(prefix) or last_char
        sym = self._width(self.symbol_text(ch, prev))
        self.reset()
        return {'commit': prefix + sym}

    def _convert_pending(self):
        out = ''.join(t for (t, _r) in self.parts)
        if self.segs and not self._has_raw():
            out += self._sentence(len(self.segs)) or self._width(self.raw)
        elif self.raw:
            out += self._width(self.raw)
        return out

    def _insert_literal(self, text):
        """Ctrl+符號、特殊輸入或非 1–9 數字鍵盤：先轉換前置拼音再與字元一起立即上屏"""
        prefix = self._convert_pending() if self.is_composing() else ''
        self.reset()
        return {'commit': prefix + text}

    def _check_limit(self):
        """組字區太長時，自動送出最前面已選好的部分"""
        out = ''
        while len(self.parts) > 1 and sum(len(t) for (t, _r) in self.parts) > self._limit():
            out += self.parts.pop(0)[0]
        return {'commit': out} if out else {}

    def leave_chinese(self):
        """切換成英文：直接送出已選字＋原始英文字母並清空組字區"""
        if not self.is_composing():
            return ''
        out = ''.join(t for (t, _r) in self.parts) + self._width(self.raw)
        self.reset()
        return out

    def _key(self, name):
        if not self.is_composing():
            return {'passthrough': True}
        if name == 'Backspace':
            if self.raw:
                self.raw = self.raw[:-1]
            elif self.parts:
                _text, raw = self.parts.pop()
                if raw:   # 選好的前半段：還原成拼音字母重新選擇
                    self.raw = raw
            if not self.raw and not self.parts:
                self.reset()
            else:
                self._refresh()
            return {}
        if name == 'Enter':
            # 原生微軟／搜狗拼音：Enter 送出原始英文字母
            out = ''.join(t for (t, _r) in self.parts) + self._width(self.raw)
            self.reset()
            return {'commit': out}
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

    # ------------------------------------------------------------------
    def _refresh(self):
        self._cache = {}
        self.segs = self.table.segment(self.raw.lower())
        items = self._build_candidates() if self.segs else []
        self.cand = CandidateList(items, self.options['page_size']) if items else None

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
        if not any(s.kind == 'raw' for s in segs):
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
        if self._has_raw():
            return []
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
        if not self.raw:
            out = ''.join(t for (t, _r) in self.parts)
            self.reset()
            return {'commit': out}
        self._refresh()
        return self._check_limit()

    def flush(self):
        """送出轉換結果（若含無法切分的原始英文字母則維持原樣）"""
        out = self._convert_pending()
        self.reset()
        return out

    def view(self):
        if self._has_raw():
            raw_display = self.raw
        else:
            raw_display = "'".join(self.raw[s.start:s.end] for s in self.segs)
            if self.raw.endswith("'"):
                raw_display += "'"
        pre = ''.join(t for (t, _r) in self.parts) + raw_display
        return {
            'preedit': pre,
            'caret': None,
            'candidates': self.cand.view() if self.cand is not None and len(self.cand) else None,
        }
