# -*- coding: utf-8 -*-
"""三種輸入法共用的組字區規則（比照微軟注音實測結果）

  - 組字區依序放中文、符號、數字（不會因為打了符號或數字就把前面的中文送出），按 Enter 才送出
  - 不按 Ctrl 的符號為半形（全形模式時為全形）；組字區空的時直接輸出，有內容時依序放進組字區
  - Ctrl + 符號鍵的中文符號一律放進組字區；放入時，沒打完的注音（或倉頡碼）會被刪掉
  - 切換成英文時，沒打完的注音（倉頡碼）刪掉，已組好的字留在組字區，之後打的英文也依序放進組字區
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
