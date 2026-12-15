# -*- coding: utf-8 -*-
"""分頁候選字清單"""


class CandidateList(object):
    def __init__(self, items, page_size):
        self.items = list(items)
        self.page_size = max(1, int(page_size))
        self.index = 0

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

    def next_page(self):
        pc = self.page_count
        if pc > 1:
            self.index = ((self.page + 1) % pc) * self.page_size

    def prev_page(self):
        pc = self.page_count
        if pc > 1:
            self.index = ((self.page - 1) % pc) * self.page_size

    def view(self):
        return {
            'items': [i['text'] for i in self.page_items()],
            'highlight': self.highlight,
            'page': self.page,
            'page_count': self.page_count,
        }


def last_char_of(s):
    return s[-1] if s else ''
