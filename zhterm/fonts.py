# -*- coding: utf-8 -*-
"""終端機字型檢查。

終端機把每個英數字排在固定寬度的格子裡，英數字寬度不一致的字型（比例字型）會擠在一起或分得很開。
Pango 的 is_monospace() 取自 fontconfig 的 spacing 標記，並不可靠：
  - Droid Sans 家族中有一個檔案（DroidSansJapanese.ttf）標成等寬，整個家族就被當成等寬，
    但英數字實際上用的是比例字型 DroidSans.ttf
  - Noto Sans Mono CJK TC、WenQuanYi Micro Hei Mono 等含中文的等寬字型沒有標成等寬
所以實際量英數字的寬度來判斷。
"""

try:
    import gi

    gi.require_version('Pango', '1.0')
    gi.require_version('PangoCairo', '1.0')
    from gi.repository import Pango, PangoCairo  # noqa: E402
except (ImportError, ValueError):
    pass

_CSS_STYLES = ('normal', 'italic', 'oblique')
_CSS_VARIANTS = ('normal', 'small-caps')
_CSS_STRETCHES = (
    'ultra-condensed', 'extra-condensed', 'condensed', 'semi-condensed', 'normal',
    'semi-expanded', 'expanded', 'extra-expanded', 'ultra-expanded',
)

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


def _quote_css_family(family):
    names = []
    for part in family.split(','):
        name = part.strip()
        if not name:
            continue
        escaped = name.replace('\\', '\\\\').replace('"', '\\"').replace('\r', ' ').replace('\n', ' ')
        names.append('"%s"' % escaped)
    return ', '.join(names)


def format_font_css(selector='.zh-font', family=None, size=None, size_absolute=False,
                    style=None, weight=None, stretch=None, variant=None, scale=1024):
    """組成相容 GTK 3.22 的 CSS 字型規則（字型名稱加雙引號，字重四捨五入為 100–900 的整百數）"""
    decls = []
    if family:
        quoted = _quote_css_family(family)
        if quoted:
            decls.append('font-family: %s;' % quoted)
    if style in _CSS_STYLES:
        decls.append('font-style: %s;' % style)
    if variant in _CSS_VARIANTS:
        decls.append('font-variant: %s;' % variant)
    if stretch in _CSS_STRETCHES:
        decls.append('font-stretch: %s;' % stretch)
    if weight is not None:
        rounded = max(100, min(900, ((int(weight) + 50) // 100) * 100))
        decls.append('font-weight: %d;' % rounded)
    if size is not None and size > 0:
        unit = 'px' if size_absolute else 'pt'
        val = ('%.4f' % (size / float(scale))).rstrip('0').rstrip('.')
        decls.append('font-size: %s%s;' % (val, unit))
    if not decls:
        return ''
    return '%s { %s }\n' % (selector, ' '.join(decls))


def font_desc_to_css(desc, selector='.zh-font'):
    """將 Pango.FontDescription 轉成相容 GTK 3.22 的 CSS 規則"""
    mask = desc.get_set_fields()
    family = desc.get_family() if (mask & Pango.FontMask.FAMILY) else None
    size = desc.get_size() if (mask & Pango.FontMask.SIZE) else None
    size_absolute = desc.get_size_is_absolute() if size is not None else False
    style = None
    if mask & Pango.FontMask.STYLE:
        style = {
            Pango.Style.NORMAL: 'normal',
            Pango.Style.ITALIC: 'italic',
            Pango.Style.OBLIQUE: 'oblique',
        }.get(desc.get_style())
    weight = int(desc.get_weight()) if (mask & Pango.FontMask.WEIGHT) else None
    stretch = None
    if mask & Pango.FontMask.STRETCH:
        stretch = {
            Pango.Stretch.ULTRA_CONDENSED: 'ultra-condensed',
            Pango.Stretch.EXTRA_CONDENSED: 'extra-condensed',
            Pango.Stretch.CONDENSED: 'condensed',
            Pango.Stretch.SEMI_CONDENSED: 'semi-condensed',
            Pango.Stretch.NORMAL: 'normal',
            Pango.Stretch.SEMI_EXPANDED: 'semi-expanded',
            Pango.Stretch.EXPANDED: 'expanded',
            Pango.Stretch.EXTRA_EXPANDED: 'extra-expanded',
            Pango.Stretch.ULTRA_EXPANDED: 'ultra-expanded',
        }.get(desc.get_stretch())
    variant = None
    if mask & Pango.FontMask.VARIANT:
        variant = {
            Pango.Variant.NORMAL: 'normal',
            Pango.Variant.SMALL_CAPS: 'small-caps',
        }.get(desc.get_variant())
    return format_font_css(
        selector=selector,
        family=family,
        size=size,
        size_absolute=size_absolute,
        style=style,
        weight=weight,
        stretch=stretch,
        variant=variant,
        scale=Pango.SCALE,
    )
