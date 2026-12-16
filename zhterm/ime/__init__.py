# -*- coding: utf-8 -*-
"""輸入法引擎：載入詞庫並建立各輸入法方案（不依賴 GTK）"""

import os

from .dictionary import BopomofoDictionary, CangjieDictionary, PinyinTable, UserModel  # noqa: F401
from .zhuyin import ZhuyinScheme
from .pinyin import PinyinScheme
from .cangjie import CangjieScheme

SCHEMES = {
    'zhuyin': '注音',
    'pinyin': '拼音',
    'cangjie': '倉頡',
}
SCHEME_ORDER = ['zhuyin', 'pinyin', 'cangjie']


def default_data_dir():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data')


def default_options():
    return {'page_size': 9, 'max_syllables': 20, 'associated': False, 'chinese_punct': False}


class Engine(object):
    """延遲載入詞庫：用到哪個輸入法才載入哪份資料"""

    def __init__(self, data_dir=None):
        self.data_dir = data_dir or default_data_dir()
        self.bopomofo = None
        self.pinyin = None
        self.cangjie = None

    def _path(self, name):
        return os.path.join(self.data_dir, name)

    def ensure(self, scheme_id):
        if scheme_id in ('zhuyin', 'pinyin') and self.bopomofo is None:
            self.bopomofo = BopomofoDictionary.load(self._path('bopomofo.txt'))
        if scheme_id == 'pinyin' and self.pinyin is None:
            self.pinyin = PinyinTable.load(self._path('pinyin.json'))
        if scheme_id == 'cangjie' and self.cangjie is None:
            self.cangjie = CangjieDictionary.load(self._path('cangjie.txt'))

    def create(self, scheme_id, user, options):
        self.ensure(scheme_id)
        if scheme_id == 'zhuyin':
            return ZhuyinScheme(self.bopomofo, user, options)
        if scheme_id == 'pinyin':
            return PinyinScheme(self.bopomofo, self.pinyin, user, options)
        if scheme_id == 'cangjie':
            return CangjieScheme(self.cangjie, user, options)
        raise ValueError('未知的輸入法：' + scheme_id)
