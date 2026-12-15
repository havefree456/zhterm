# -*- coding: utf-8 -*-
"""分頁候選字清單（直式候選窗；可展開成表格檢視，與微軟注音相同）"""

EXPANDED_ROWS = 5


class CandidateList(object):
    def __init__(self, items, page_size, kind='normal'):
        self.items = list(items)
        self.page_size = max(1, int(page_size))
        self.index = 0
        self.expanded = False   # 表格檢視：一次顯示多頁，每頁一列
        self.kind = kind        # normal：轉換候選字；assoc：關聯詞

    def __len__(self):
        return len(self.items)

    @property
    def page(self):
        return self.index // self.page_size

    @property
    def page_count(self):
        return max(1, -(-len(self.items) // self.page_size))

    def page_items(self):
        s = self.page * self.page_size
        return self.items[s:s + self.page_size]

    @property
    def highlight(self):
        """目前反白項目在本頁中的位置"""
        return self.index - self.page * self.page_size

    def current(self):
        return self.items[self.index] if 0 <= self.index < len(self.items) else None

    def pick(self, k):
        """依本頁編號（0 起算）取得項目"""
        if k < 0 or k >= self.page_size:
            return None
        i = self.page * self.page_size + k
        return self.items[i] if i < len(self.items) else None

    def move(self, delta):
        n = len(self.items)
        if n:
            self.index = (self.index + delta) % n

    def move_row(self, delta):
        """表格檢視中上下移動一列（一頁）"""
        n = len(self.items)
        if n:
            self.index = min(n - 1, max(0, self.index + delta * self.page_size))

    def next_page(self):
        pc = self.page_count
        if pc > 1:
            self.index = ((self.page + 1) % pc) * self.page_size

    def prev_page(self):
        pc = self.page_count
        if pc > 1:
            self.index = ((self.page - 1) % pc) * self.page_size

    def view(self):
        v = {
            'items': [i['text'] for i in self.page_items()],
            'highlight': self.highlight,
            'page': self.page,
            'page_count': self.page_count,
            'expanded': self.expanded,
            'kind': self.kind,
        }
        if self.expanded:
            rows = []
            for p in range(self.page, min(self.page_count, self.page + EXPANDED_ROWS)):
                s = p * self.page_size
                rows.append([i['text'] for i in self.items[s:s + self.page_size]])
            v['rows'] = rows
        return v


def last_char_of(s):
    return s[-1] if s else ''
