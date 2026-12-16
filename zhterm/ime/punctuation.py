# -*- coding: utf-8 -*-
"""中文模式的符號輸入（比照 Windows 11 微軟注音實測結果）。

  Ctrl + 符號鍵       → 中文符號（CTRL_SYMBOLS），放進組字區
  不按 Ctrl 的符號鍵  → 半形符號（全形模式時為全形）；組字區有內容時依序放進組字區，空的時直接輸出
  ` + 符號鍵          → 對應的全形符號（特殊輸入）
設定 chinese_punctuation_without_ctrl 開啟時，不按 Ctrl 的標點也轉成中文標點（舊版行為，見 Punctuator）。
"""

# 中文模式 Ctrl + 符號鍵（Shift 符號為 Ctrl+Shift）。
# 微軟注音實測：Ctrl+, . ; ' [ ] → ，。；、【】、Ctrl+Shift+[ ] ; / 1 → ｛｝：？！
# 另外加上微軟注音沒有輸出的 Ctrl+Shift+` 9 0 , . → ～（）《》。
# 其他 Ctrl+符號（Ctrl+- Ctrl+/ Ctrl+\ 等）微軟注音不處理，照常交給程式（例如 Ctrl+_ 復原）。
CTRL_SYMBOLS = {
    ',': '，', '.': '。', ';': '；', "'": '、', '[': '【', ']': '】',
    '{': '｛', '}': '｝', ':': '：', '?': '？', '!': '！',
    '~': '～', '(': '（', ')': '）', '<': '《', '>': '》',
}

# 舊版行為（chinese_punctuation_without_ctrl）：不按 Ctrl 的標點也轉成中文標點
ZHUYIN = {
    '<': '，', '>': '。', '?': '？', ':': '：', '"': '；', "'": '、',
    '[': '「', ']': '」', '{': '『', '}': '』', '!': '！', '(': '（', ')': '）', '~': '～',
}

LETTER_BASED = {
    ',': '，', '.': '。', '?': '？', '!': '！', ':': '：', ';': '；', '\\': '、',
    '[': '「', ']': '」', '{': '『', '}': '』', '(': '（', ')': '）', '<': '《', '>': '》', '~': '～',
}

# ` + 符號 → 全形符號；未列出的符號使用一般全形字元（U+FF01–FF5E）
SYMBOL_OVERRIDES = {
    "'": '、', ',': '，', '.': '。', ';': '；',
    '[': '「', ']': '」', '{': '『', '}': '』', '<': '《', '>': '》',
}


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
    """中文模式 Ctrl + 符號鍵 → 中文符號；不是中文符號鍵回傳 None（交給程式）"""
    return CTRL_SYMBOLS.get(ch)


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
