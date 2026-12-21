# -*- coding: utf-8 -*-
"""終端機字型檢查。

終端機把每個英數字排在固定寬度的格子裡，英數字寬度不一致的字型（比例字型）會擠在一起或分得很開。
Pango 的 is_monospace() 取自 fontconfig 的 spacing 標記，並不可靠：
  - Droid Sans 家族中有一個檔案（DroidSansJapanese.ttf）標成等寬，整個家族就被當成等寬，
    但英數字實際上用的是比例字型 DroidSans.ttf
  - Noto Sans Mono CJK TC、WenQuanYi Micro Hei Mono 等含中文的等寬字型沒有標成等寬
所以實際量英數字的寬度來判斷。
"""

import gi

gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Pango, PangoCairo  # noqa: E402

# 比例字型中寬度差異大的字元（窄：i l . ， 寬：M W m @）
SAMPLE = u' .,:;|!iIl1jft0MWmw@_%#'
TOLERANCE = 0.02   # 字寬差異在 2% 以內視為等寬（字型提示造成的誤差）
MEASURE_SIZE = 20

# 名稱含這些字樣的字型家族即使沒有標成等寬也要實際量（例如 Noto Sans Mono CJK TC、Tlwg Typewriter）
MONO_HINTS = ('mono', 'typewriter', 'typist', 'courier', 'console', 'fixed', 'code', 'term')

_layout = None
_cache = {}


def _measure_layout():
    global _layout
    if _layout is None:
        _layout = Pango.Layout.new(PangoCairo.FontMap.get_default().create_context())
    return _layout


def _is_fixed(desc):
    desc = desc.copy()
    desc.set_size(MEASURE_SIZE * Pango.SCALE)   # 大小不影響結果；固定大小以便快取
    key = desc.to_string()
    if key not in _cache:
        layout = _measure_layout()
        layout.set_font_description(desc)
        widths = []
        for ch in SAMPLE:
            layout.set_text(ch, -1)
            widths.append(layout.get_extents()[1].width)
        widest = max(widths)
        _cache[key] = widest > 0 and widest - min(widths) <= widest * TOLERANCE
    return _cache[key]


def is_fixed_width(font):
    """字型（例如 'Droid Sans 12'）的英數字寬度是否一致"""
    return _is_fixed(Pango.FontDescription.from_string(font))


def family_is_fixed_width(name):
    desc = Pango.FontDescription()
    desc.set_family(name)
    return _is_fixed(desc)


def chooser_filter(family, face, *data):
    """字型選擇視窗只列出英數字寬度一致的字型"""
    name = family.get_name()
    lower = name.lower()
    if not (family.is_monospace() or any(h in lower for h in MONO_HINTS)):
        return False
    return family_is_fixed_width(name)


def font_family(font):
    return Pango.FontDescription.from_string(font).get_family() or font


def proportional_font_notice(font, detail=False):
    """設定的字型不是等寬字型時的提醒文字（detail：zhterm --check 用的完整說明）；沒有問題時回傳 None"""
    if is_fixed_width(font):
        return None
    family = font_family(font)
    if not detail:   # 狀態列：簡短
        return '字型「%s」不是等寬字型，英數字會擠在一起，請在設定（⚙）改用等寬字型' % family
    return ('字型「%s」的英數字寬度不一致（不是等寬字型，或沒有安裝），文字會擠在一起。'
            '請在設定（狀態列的 ⚙）改用等寬字型，例如 Noto Sans Mono CJK TC、DejaVu Sans Mono' % family)
