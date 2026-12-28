# -*- coding: utf-8 -*-
"""` 開頭的特殊輸入（與微軟注音相同）

  ` + 符號鍵             → 對應的全形符號（例如 `, → ，）
  ` + U + 十六進位 + 空白  → Unicode 字元（例如 `U4e00 空白 → 一）
  ` + B + 四位十六進位     → Big5 字元（例如 `BA440 → 一）
  Backspace 刪除、Esc 取消
"""

import codecs

from .punctuation import symbol_full_width

HEX = '0123456789abcdefABCDEF'


class SpecialInput(object):
    def __init__(self):
        self.buf = None   # None：未啟用；否則為目前輸入（以 ` 開頭）

    @property
    def active(self):
        return self.buf is not None

    def start(self):
        self.buf = '`'

    def cancel(self):
        self.buf = None

    def handle(self, inp):
        """inp: ('char', ch) 或 ('key', name)；回傳 dict（commit / bell）"""
        kind, value = inp[0], inp[1]
        if kind == 'key':
            if value == 'Escape':
                self.cancel()
            elif value == 'Backspace':
                self.buf = self.buf[:-1] or None
            elif value == 'Enter' and self.buf[:2] == '`U':
                return self._finish_unicode()
            return {}

        ch = value
        mode = self.buf[:2] if len(self.buf) >= 2 else ''
        if self.buf == '`':
            if ch in 'uU':
                self.buf = '`U'
                return {}
            if ch in 'bB':
                self.buf = '`B'
                return {}
            if ch == ' ':
                self.cancel()
                return {'commit': '`'}
            self.cancel()
            return {'commit': symbol_full_width(ch)}
        if mode == '`U':
            if ch == ' ':
                return self._finish_unicode()
            if ch in HEX and len(self.buf) < 8:
                self.buf += ch
                return {}
            return {'bell': 'Unicode 碼只能輸入十六進位數字，按空白鍵送出'}
        if mode == '`B':
            if ch in HEX:
                self.buf += ch
                if len(self.buf) == 6:
                    return self._finish_big5()
                return {}
            return {'bell': 'Big5 碼只能輸入四位十六進位數字'}
        return {}

    def _finish_unicode(self):
        digits = self.buf[2:]
        self.cancel()
        try:
            cp = int(digits, 16)
            if 0x20 <= cp <= 0x10ffff and cp != 0x7f and not (0xd800 <= cp <= 0xdfff):
                return {'commit': chr(cp)}
        except ValueError:
            pass
        return {'bell': '不是有效的 Unicode 碼：' + (digits or '（空白）')}

    def _finish_big5(self):
        digits = self.buf[2:]
        self.cancel()
        try:
            text = codecs.decode(bytes.fromhex(digits), 'big5')
            if text:
                return {'commit': text}
        except (ValueError, UnicodeDecodeError):
            pass
        return {'bell': '不是有效的 Big5 碼：' + digits}

    def view(self):
        return {'preedit': self.buf or '', 'caret': None, 'candidates': None}
