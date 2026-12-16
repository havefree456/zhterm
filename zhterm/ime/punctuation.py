# -*- coding: utf-8 -*-
"""全形標點與全形字元對照。

注音模式下 , . / ; - 等鍵是注音符號，所以標點改用 Shift 組合（與微軟注音相同）。
Ctrl + 符號、` + 符號鍵會輸出對應的全形符號（微軟注音的行為）。
"""

ZHUYIN = {
    '<': '，', '>': '。', '?': '？', ':': '：', '"': '；', "'": '、',
    '[': '「', ']': '」', '{': '『', '}': '』', '!': '！', '(': '（', ')': '）', '~': '～',
}

LETTER_BASED = {
    ',': '，', '.': '。', '?': '？', '!': '！', ':': '：', ';': '；', '\\': '、',
    '[': '「', ']': '」', '{': '『', '}': '』', '(': '（', ')': '）', '<': '《', '>': '》', '~': '～',
}

# Ctrl + 符號、` + 符號 → 全形符號；未列出的符號使用一般全形字元（U+FF01–FF5E）
SYMBOL_OVERRIDES = {
    "'": '、', ',': '，', '.': '。', ';': '；',
    '[': '「', ']': '」', '{': '『', '}': '』', '<': '《', '>': '》',
}

# 終端機中會送出控制碼的 Ctrl 組合，不轉成全形符號，照常交給程式：
#   Ctrl+[ Ctrl+{ = Esc、Ctrl+\ Ctrl+| = SIGQUIT、Ctrl+] Ctrl+} 、Ctrl+/ Ctrl+_ Ctrl+- = 復原、
#   Ctrl+@ = NUL、Ctrl+^ Ctrl+~、Ctrl+`；Ctrl+= Ctrl++ 為字型縮放
CTRL_EXCLUDED = set('[]{}\\|/_@^`~=+-')

# 相容舊名稱：Ctrl+' Ctrl+, Ctrl+. Ctrl+; → 、，。；
CTRL_PUNCT = {"'": '、', ',': '，', '.': '。', ';': '；'}


def full_width_char(ch):
    """一般全形轉換（全形模式用）：! – ~ → ！ – ～，空白 → 全形空白"""
    if ch == ' ':
        return '　'
    o = ord(ch)
    if 0x21 <= o <= 0x7e:
        return chr(o + 0xfee0)
    return ch


def full_width_text(text):
    return ''.join(full_width_char(c) for c in text)


def symbol_full_width(ch):
    """Ctrl + 符號、` + 符號 對應的全形符號"""
    return SYMBOL_OVERRIDES.get(ch) or full_width_char(ch)


def ctrl_symbol(ch):
    """Ctrl + 符號鍵 → 全形符號；字母、數字與終端機控制鍵回傳 None"""
    if len(ch) != 1 or ch.isalnum() or ch in CTRL_EXCLUDED or not (0x21 <= ord(ch) <= 0x7e):
        return None
    return symbol_full_width(ch)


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
