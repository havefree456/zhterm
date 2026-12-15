# -*- coding: utf-8 -*-
"""全形標點對照。

注音模式下 , . / ; - 等鍵是注音符號，所以標點改用 Shift 組合（與小麥注音、微軟注音相同）。
另外 Ctrl+' Ctrl+, Ctrl+. Ctrl+; 在所有輸入法都輸出 、，。；（由終端機程式處理）。
"""

ZHUYIN = {
    '<': '，', '>': '。', '?': '？', ':': '：', '"': '；', "'": '、',
    '[': '「', ']': '」', '{': '『', '}': '』', '!': '！', '(': '（', ')': '）', '~': '～',
}

LETTER_BASED = {
    ',': '，', '.': '。', '?': '？', '!': '！', ':': '：', ';': '；', '\\': '、',
    '[': '「', ']': '」', '{': '『', '}': '』', '(': '（', ')': '）', '<': '《', '>': '》', '~': '～',
}

# Ctrl + 按鍵 → 中文標點（三種輸入法通用）
CTRL_PUNCT = {"'": '、', ',': '，', '.': '。', ';': '；'}


class Punctuator(object):
    def __init__(self, layout):
        self.table = ZHUYIN if layout == 'zhuyin' else LETTER_BASED
        self.quote_layout = layout != 'zhuyin'
        self.double_open = False
        self.single_open = False

    def convert(self, ch, last_char=''):
        """將按鍵轉為全形標點；不是標點則回傳 None。
        last_char：前一個已輸入的字元（用來判斷 3.14、1,000 這類數字）"""
        if ch in ('.', ',') and last_char and last_char in '0123456789':
            return None
        if self.quote_layout:
            if ch == '"':
                self.double_open = not self.double_open
                return '“' if self.double_open else '”'
            if ch == "'":
                self.single_open = not self.single_open
                return '‘' if self.single_open else '’'
        return self.table.get(ch)
