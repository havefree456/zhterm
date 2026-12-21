# -*- coding: utf-8 -*-
"""詞庫與整句轉換（純 Python，不依賴 GTK，相容 Python 3.6）"""

import bisect
import io
import json
import re
from collections import namedtuple

TONE_RE = re.compile('[ˊˇˋ˙]')
EMPTY = ()


def read_text(path):
    with io.open(path, encoding='utf-8') as f:
        return f.read()


class _Cache(object):
    """簡單的 FIFO 快取（Python 3.6 的 dict 保留插入順序）"""

    def __init__(self, limit):
        self.limit = limit
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value):
        if len(self.data) >= self.limit:
            self.data.pop(next(iter(self.data)))
        self.data[key] = value


class BopomofoDictionary(object):
    """注音詞庫：reading（例如 "ㄓㄨㄥ-ㄨㄣˊ"）→ ((詞, 分數), ...)，分數高到低。

    為了節省記憶體，只保留每行未解析的內容，查詢時才解析並放入快取。
    """

    def __init__(self, text):
        index = {}
        for line in text.split('\n'):
            tab = line.find('\t')
            if tab > 0:
                index[line[:tab]] = line[tab + 1:].rstrip('\r')
        self.index = index
        self._cache = _Cache(20000)
        self._toneless = None
        self._by_first = None
        self._toneless_cache = None
        self._assoc = None

    @classmethod
    def load(cls, path):
        return cls(read_text(path))

    def associated(self, text, reading, limit=100):
        """關聯詞：以 text（讀音 reading）開頭的較長詞，分數高到低。
        回傳 [(完整詞, 完整讀音)]"""
        if not text:
            return []
        if self._assoc is None:
            self._build_assoc()
        prefix = reading + '-'
        out = []
        for phrase, key in self._assoc.get(text[0], ()):
            if len(phrase) > len(text) and phrase.startswith(text) and key.startswith(prefix):
                out.append((phrase, key))
                if len(out) >= limit:
                    break
        return out

    def _build_assoc(self):
        assoc = {}
        for key, raw in self.index.items():
            if '-' not in key:
                continue
            n = key.count('-') + 1
            parts = raw.split('\t')
            for i in range(0, len(parts) - 1, 2):
                phrase = parts[i]
                if len(phrase) == n:  # 只收字數與音節數相同的詞，才能補上讀音
                    assoc.setdefault(phrase[0], []).append((float(parts[i + 1]), phrase, key))
        self._assoc = {}
        for ch, lst in assoc.items():
            lst.sort(key=lambda e: -e[0])
            self._assoc[ch] = [(p, k) for (_s, p, k) in lst]

    def get(self, reading):
        lst = self._cache.get(reading)
        if lst is not None:
            return lst
        raw = self.index.get(reading)
        if raw is None:
            return EMPTY
        parts = raw.split('\t')
        lst = tuple((parts[i], float(parts[i + 1])) for i in range(0, len(parts) - 1, 2))
        self._cache.set(reading, lst)
        return lst

    def has(self, reading):
        return reading in self.index

    def keys(self):
        return self.index.keys()

    def get_toneless(self, tk):
        """無聲調查詢（拼音用），例如 "ㄓㄨㄥ-ㄨㄣ" """
        if self._toneless is None:
            self._build_toneless()
        lst = self._toneless_cache.get(tk)
        if lst is not None:
            return lst
        keys = self._toneless.get(tk)
        if not keys:
            return EMPTY
        if len(keys) == 1:
            lst = self.get(keys[0])
        else:
            merged = {}
            for k in keys:
                for text, score in self.get(k):
                    old = merged.get(text)
                    if old is None or score > old:
                        merged[text] = score
            lst = tuple(sorted(merged.items(), key=lambda e: -e[1]))
        self._toneless_cache.set(tk, lst)
        return lst

    def get_toneless_by_first(self, syllable):
        """第一個音節為 syllable 的所有無聲調讀音（簡拼查詢用）"""
        if self._toneless is None:
            self._build_toneless()
        return self._by_first.get(syllable, EMPTY)

    def _build_toneless(self):
        toneless = {}
        by_first = {}
        for key in self.index:
            tk = TONE_RE.sub('', key)
            keys = toneless.get(tk)
            if keys is not None:
                keys.append(key)
                continue
            toneless[tk] = [key]
            dash = tk.find('-')
            first = tk if dash < 0 else tk[:dash]
            by_first.setdefault(first, []).append(tk)
        self._toneless = toneless
        self._by_first = by_first
        self._toneless_cache = _Cache(20000)


class CangjieDictionary(object):
    """倉頡字表：code → [字]（依常用度），支援前綴與萬用字元（*）查詢。

    資料檔每行「字<TAB>倉頡碼」，整份依常用度由高到低排序（行號即排名）。
    """

    def __init__(self, text):
        self.by_code = {}
        self.rank = {}
        i = 0
        for line in text.split('\n'):
            line = line.rstrip('\r')
            tab = line.find('\t')
            if tab < 0:
                continue
            ch = line[:tab]
            code = line[tab + 1:]
            if ch not in self.rank:
                self.rank[ch] = i
                i += 1
            self.by_code.setdefault(code, []).append(ch)
        self.codes = sorted(self.by_code)

    @classmethod
    def load(cls, path):
        return cls(read_text(path))

    def exact(self, code):
        return self.by_code.get(code, EMPTY)

    def prefix(self, code, limit=200):
        """以 code 為前綴（不含完全相同）的字，依常用度排序"""
        out = []
        k = bisect.bisect_left(self.codes, code)
        while k < len(self.codes) and self.codes[k].startswith(code):
            if self.codes[k] != code:
                out.extend(self.by_code[self.codes[k]])
            k += 1
        out.sort(key=self.rank.__getitem__)
        return out[:limit]

    def wildcard(self, pattern, limit=200):
        """萬用字元查詢：* 代表任意多個碼"""
        regex = re.compile('^' + '[a-z]*'.join(re.escape(p) for p in pattern.split('*')) + '$')
        out = []
        for code in self.codes:
            if regex.match(code):
                out.extend(self.by_code[code])
        out.sort(key=self.rank.__getitem__)
        return out[:limit]


Segment = namedtuple('Segment', 'text start end options kind')


class PinyinTable(object):
    """拼音音節表：無聲調拼音 → 無聲調注音"""

    def __init__(self, table):
        if isinstance(table, str):
            table = json.loads(table)
        self.full = dict(table)
        # ü 的替代拼法：jv qv xv yv → ju qu xu yu、lve nve → lue nue
        for py, opts in list(self.full.items()):
            if re.match('^[jqxy]u', py):
                self.full.setdefault(re.sub('^([jqxy])u', r'\1v', py), opts)
            if re.match('^[ln]ue$', py):
                self.full.setdefault(py.replace('ue', 've'), opts)
        self.max_len = max(len(k) for k in self.full)
        # 前綴 → 所有以此開頭的音節對應的注音（用 dict 保持順序穩定）
        self.prefixes = {}
        for py, opts in self.full.items():
            for k in range(1, len(py)):
                d = self.prefixes.setdefault(py[:k], {})
                for o in opts:
                    d[o] = True

    @classmethod
    def load(cls, path):
        return cls(read_text(path))

    def segment(self, text):
        """將拼音切成音節，回傳 [Segment]。kind：full 完整音節、partial 未打完、raw 無法解析。
        切分原則：未完成音節最少 → 音節數最少 → 前面的音節盡量長。"""
        result = []
        offset = 0
        for chunk in text.split("'"):
            if chunk:
                self._segment_chunk(chunk, offset, result)
            offset += len(chunk) + 1
        return result

    def _segment_chunk(self, s, base, out):
        n = len(s)
        best = [None] * (n + 1)
        nxt = [None] * (n + 1)
        best[n] = (0, 0)
        for i in range(n - 1, -1, -1):
            best_cost = None
            best_j = -1
            best_kind = 'raw'
            for j in range(min(n, i + self.max_len), i, -1):
                sub = s[i:j]
                if sub in self.full:
                    kind = 'full'
                elif sub in self.prefixes:
                    kind = 'partial'
                else:
                    continue
                rest = best[j]
                cost = (rest[0] + (1 if kind == 'partial' else 0), rest[1] + 1)
                if best_cost is None or cost < best_cost:
                    best_cost, best_j, best_kind = cost, j, kind
            if best_cost is None:
                rest = best[i + 1]
                best_cost, best_j, best_kind = (rest[0] + 100, rest[1] + 1), i + 1, 'raw'
            best[i] = best_cost
            nxt[i] = (best_j, best_kind)
        i = 0
        while i < n:
            j, kind = nxt[i]
            sub = s[i:j]
            if kind == 'full':
                options = list(self.full[sub])
            elif kind == 'partial':
                options = list(self.prefixes[sub])
            else:
                options = []
            out.append(Segment(sub, base + i, base + j, options, kind))
            i = j


def walk(n, lookup, max_span):
    """最佳路徑（整句轉換）：找出分數總和最高的詞組切分。

    lookup(i, j) 回傳 (詞, 分數) 或 None。
    回傳 [(start, end, 詞)]；無法走完時回傳 None。
    """
    neg = float('-inf')
    best = [neg] * (n + 1)
    back = [None] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(max(0, j - max_span), j):
            if best[i] == neg:
                continue
            e = lookup(i, j)
            if e is None:
                continue
            s = best[i] + e[1]
            if s > best[j]:
                best[j] = s
                back[j] = (i, j, e[0])
    if best[n] == neg:
        return None
    segs = []
    j = n
    while j > 0:
        segs.append(back[j])
        j = back[j][0]
    segs.reverse()
    return segs


LEARNED_MARGIN = 0.01


def split_score(i, j, lookup, max_span):
    """第 i 到 j 個讀音「不當成一個詞」（拆成較短的詞）時的最高分；無法拆開時回傳 None"""
    neg = float('-inf')
    best = {i: 0.0}
    for b in range(i + 1, j + 1):
        top = neg
        for a in range(max(i, b - max_span), b):
            if (a, b) == (i, j) or best.get(a, neg) == neg:
                continue
            e = lookup(a, b)
            if e is not None and best[a] + e[1] > top:
                top = best[a] + e[1]
        best[b] = top
    return None if best[j] == neg else best[j]


def learned_score(entry, preferred, i, j, lookup, max_span):
    """學過的多字詞：分數至少比同一段讀音的其他切法高一點，整句轉換才會選它。
    例如學過「乘法」（ㄔㄥˊ-ㄈㄚˇ）後，要贏過「成」＋「法」兩個單字（否則學再多次也還是「成法」）；
    與前後文組成其他詞的比較則不受影響。"""
    if entry is None or j - i < 2 or entry[0] not in preferred:
        return entry
    alt = split_score(i, j, lookup, max_span)
    if alt is not None and alt >= entry[1]:
        return (entry[0], alt + LEARNED_MARGIN)
    return entry


def sanitize_user_dict(data):
    """清理選字記錄，僅保留字串鍵與非空字串清單。"""
    if not isinstance(data, dict):
        return {}
    out = {}
    for k, v in data.items():
        if isinstance(k, str) and isinstance(v, list):
            items = [x for x in v if isinstance(x, str)]
            if items:
                out[k] = items[:5]
    return out


class UserModel(object):
    """選字學習：記錄使用者對某個讀音／字碼選過的字詞（最近使用者優先）"""

    def __init__(self, data=None, on_change=None):
        self.data = sanitize_user_dict(data)
        self.on_change = on_change or (lambda data: None)
        self.enabled = True
        # 尚未存檔的變更（同時開了好幾個 zhterm 時，存檔前要與檔案內容合併）
        self.dirty = set()
        self.cleared = False

    def preferred(self, key):
        if not self.enabled:
            return EMPTY
        return self.data.get(key, EMPTY)

    def pick(self, key, text):
        if not self.enabled:
            return
        lst = [t for t in self.data.get(key, []) if t != text]
        lst.insert(0, text)
        self.data[key] = lst[:5]
        self.dirty.add(key)
        self.on_change(self.data)

    def clear(self):
        self.data = {}
        self.dirty = set()
        self.cleared = True
        self.on_change(self.data)

    def merge_from(self, saved):
        """與檔案中的記錄（其他 zhterm 也會寫入）合併：這個 zhterm 尚未存檔的讀音以這裡為主
        （最近選的在前，接著是檔案中的其他字詞），其他讀音沿用檔案內容"""
        merged = {} if self.cleared else sanitize_user_dict(saved)
        for key in self.dirty:
            mine = self.data.get(key, [])
            merged[key] = (mine + [t for t in merged.get(key, []) if t not in mine])[:5]
        self.data = merged

    def mark_saved(self):
        self.dirty = set()
        self.cleared = False


def apply_preference(entries, preferred):
    """學過的字詞排在最前面。entries: ((詞, 分數), ...)"""
    if not preferred or not entries:
        return entries
    front = []
    pset = set()
    for p in preferred:
        for e in entries:
            if e[0] == p:
                front.append(e)
                pset.add(p)
                break
    if not front:
        return entries
    return tuple(front) + tuple(e for e in entries if e[0] not in pset)


def top_entry(entries, preferred):
    """整句轉換用的詞：有學習記錄時以學過的詞取代第一名（分數沿用第一名）"""
    if not entries:
        return None
    for p in preferred:
        for e in entries:
            if e[0] == p:
                return e if e is entries[0] else (e[0], entries[0][1])
    return entries[0]
