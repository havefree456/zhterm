# -*- coding: utf-8 -*-
"""三種輸入法共用的介面與基礎工具

  - 注音：比照 Windows 11 微軟注音（組字區依序放中文、符號、數字，按 Enter 送出）
  - 拼音：比照微軟／搜狗拼音（選完即上屏、單按中文標點、Enter／Shift 送出原始英文）
  - 倉頡：比照傳統微軟倉頡（按 Space 查字、無重碼直出、有重碼彈候選窗並可 Space 翻頁）
"""

from .punctuation import full_width_text


class SchemeBase(object):
    full_width = False   # 全形模式（Shift+Space），由視窗設定

    def type_literal(self, text):
        """輸入法用不到的字元（符號、數字鍵盤、英文模式下的字母）"""
        if self.is_composing():
            return self.insert_literal(text)
        return {'commit': self._width(text)}

    def insert_literal(self, text):
        """把字元依序放進組字區（各輸入法實作 _insert_literal）。
        全形模式的轉換在放進組字區或直接輸出時做一次，送出時不再轉換"""
        return self._insert_literal(self._width(text))

    def _width(self, text):
        return full_width_text(text) if self.full_width else text

    def symbol_text(self, ch, last_char=''):
        """不按 Ctrl 的符號：預設為半形；設定 chinese_punctuation_without_ctrl 時轉成中文標點（舊版行為）"""
        if self.options.get('chinese_punct'):
            return self.punct.convert(ch, last_char) or ch
        return ch

    def _limit(self):
        return max(4, int(self.options.get('max_syllables', 20)))

    def has_window(self):
        return False

    def has_candidate_window(self):
        """目前是否開啟可用 1–9（含數字鍵盤）直接選字的候選窗（不含注音關聯詞）"""
        return self.has_window()
