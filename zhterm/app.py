# -*- coding: utf-8 -*-
"""zhterm 主程式：GTK 3 + VTE 終端機，內建中文輸入法

按鍵處理流程：
  在 VTE 處理按鍵之前攔截 key-press-event。
  切換鍵比照微軟注音：單按 Shift 切換中／英、Shift+Space 切換全形／半形，
  另以 Ctrl+Shift+Space 切換注音／拼音／倉頡。
  英文模式只處理切換鍵與程式快速鍵（全形時另把英數字轉成全形），其餘照常交給 VTE。
  除了輸入法的切換鍵與中文模式的 Ctrl+符號，只保留不會讓程式少收到快捷鍵的終端機快速鍵（見 _app_shortcut）；
  另外關閉 GTK／ibus 的輸入功能，避免 Ctrl+Shift+U／E 吃掉之後的按鍵。
  中文模式下按鍵送進輸入法，組好的文字用 feed_child 送給 shell。
  組字內容與候選字以浮動標籤顯示在游標位置。
"""

import argparse
import os
import pwd
import sys

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('Vte', '2.91')
gi.require_version('Pango', '1.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Vte  # noqa: E402

from . import __version__  # noqa: E402
from .config import Config, UserDictStore  # noqa: E402
from .ime import Engine, SCHEMES, UserModel  # noqa: E402
from .ime.punctuation import ctrl_symbol, full_width_char, full_width_text  # noqa: E402
from .ime.special import SpecialInput  # noqa: E402

APP_ID = 'org.zhterm.Zhterm'
CARET = '▏'

# 系統輸入功能（GTK／ibus）：預設關閉，避免它的 Ctrl+Shift+U／Ctrl+Shift+E 吃掉按鍵。
# 只影響 zhterm 本身；終端機裡執行的程式仍使用原本的 GTK_IM_MODULE。
_IM_ENV = {'overridden': False, 'original': None}


def disable_system_input_method():
    if not _IM_ENV['overridden']:
        _IM_ENV['original'] = os.environ.get('GTK_IM_MODULE')
        _IM_ENV['overridden'] = True
    os.environ['GTK_IM_MODULE'] = 'gtk-im-context-none'


def child_environment():
    """額外給終端機中程式的環境變數"""
    envv = ['ZHTERM=1', 'COLORTERM=truecolor', 'TERM_PROGRAM=zhterm']
    if _IM_ENV['overridden']:
        # VTE 只能覆寫、不能刪除環境變數；GTK 把空值視同未設定
        envv.append('GTK_IM_MODULE=' + (_IM_ENV['original'] or ''))
    return envv

# 非組字時交給 VTE、組字時交給輸入法的特殊鍵
SPECIAL_KEYS = {
    'BackSpace': 'Backspace', 'Return': 'Enter', 'KP_Enter': 'Enter', 'Escape': 'Escape',
    'Left': 'Left', 'Right': 'Right', 'Up': 'Up', 'Down': 'Down',
    'Home': 'Home', 'End': 'End', 'Page_Up': 'PageUp', 'Page_Down': 'PageDown', 'Delete': 'Delete',
}

# 數字鍵盤：NumLock 開或關都對應到數字
NUMPAD = {
    'KP_0': '0', 'KP_1': '1', 'KP_2': '2', 'KP_3': '3', 'KP_4': '4',
    'KP_5': '5', 'KP_6': '6', 'KP_7': '7', 'KP_8': '8', 'KP_9': '9',
    'KP_Decimal': '.', 'KP_Separator': '.', 'KP_Add': '+', 'KP_Subtract': '-',
    'KP_Multiply': '*', 'KP_Divide': '/',
    'KP_Insert': '0', 'KP_End': '1', 'KP_Down': '2', 'KP_Next': '3', 'KP_Page_Down': '3',
    'KP_Left': '4', 'KP_Begin': '5', 'KP_Right': '6', 'KP_Home': '7', 'KP_Up': '8',
    'KP_Prior': '9', 'KP_Page_Up': '9', 'KP_Delete': '.',
}

SHIFT_KEYS = ('Shift_L', 'Shift_R')
SHIFT_TAP_MS = 1000   # 按住 Shift 超過這個時間才放開，不算「單按」

# Tango 調色盤（與 GNOME Terminal 預設相近）
PALETTE = [
    '#2e3436', '#cc0000', '#4e9a06', '#c4a000', '#3465a4', '#75507b', '#06989a', '#d3d7cf',
    '#555753', '#ef2929', '#8ae234', '#fce94f', '#729fcf', '#ad7fa8', '#34e2e2', '#eeeeec',
]
CURSOR_ZH = '#ffb000'

CSS = """
.zh-preedit { background-color: %(bg)s; color: #ffffff; padding: 0; border-bottom: 2px solid #ffb000; }
.zh-cand { background-color: #252526; color: #d4d4d4; border: 1px solid #5a5a5a;
           border-radius: 3px; padding: 2px 6px; }
.zh-status { background-color: #2d2d2d; color: #cccccc; padding: 2px 8px; }
.zh-mode { color: #ffffff; padding: 0 8px; border-radius: 3px; background-color: #555555; }
.zh-mode.zh-on { background-color: #b36b00; }
"""

HIGHLIGHT = '<span background="#094771" foreground="#ffffff">%s</span>'
DIM = '<span foreground="#8a8a8a">%s</span>'


def rgba(spec):
    c = Gdk.RGBA()
    if not c.parse(spec):
        c.parse('#ffffff')
    return c


def esc(text):
    return GLib.markup_escape_text(text)


def mode_label(mode, full_width=False):
    label = '英' if mode == 'off' else '中·' + SCHEMES[mode]
    return label + ('・全形' if full_width else '')


def candidate_markup(cands):
    """候選字視窗內容：直式清單；表格檢視時每頁一列；關聯詞加上說明"""
    lines = []
    if cands.get('kind') == 'assoc':
        lines.append(DIM % '關聯詞（Shift+數字）')
    if cands.get('expanded'):
        for r, row in enumerate(cands['rows']):
            cells = []
            for i, t in enumerate(row):
                cell = '%d.%s' % (i + 1, esc(t))
                if r == 0 and i == cands['highlight']:
                    cell = HIGHLIGHT % cell
                cells.append(cell)
            line = '  '.join(cells)
            lines.append(line if r == 0 else DIM % line)
    else:
        for i, t in enumerate(cands['items']):
            line = ' %d  %s ' % (i + 1, esc(t))
            lines.append(HIGHLIGHT % line if i == cands['highlight'] else line)
    if cands['page_count'] > 1:
        lines.append(DIM % ('%d/%d' % (cands['page'] + 1, cands['page_count'])))
    return '\n'.join(lines)


class TermPage(Gtk.Overlay):
    """一個分頁：VTE 終端機 + 捲軸 + 浮動的組字／候選字標籤"""

    def __init__(self, window, cfg):
        Gtk.Overlay.__init__(self)
        self.window = window
        term = self.term = Vte.Terminal()
        term.set_scrollback_lines(cfg.scrollback)
        term.set_font(Pango.FontDescription.from_string(cfg.font))
        term.set_colors(rgba(cfg.foreground), rgba(cfg.background), [rgba(c) for c in PALETTE])
        term.set_mouse_autohide(True)
        term.set_size(cfg.columns, cfg.rows)
        if hasattr(term, 'set_cjk_ambiguous_width'):
            term.set_cjk_ambiguous_width(1)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        box.pack_start(term, True, True, 0)
        box.pack_start(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=term.get_vadjustment()),
                       False, False, 0)
        self.add(box)

        self.preedit_label = Gtk.Label(xalign=0)
        self.preedit_box = self._floating(self.preedit_label, 'zh-preedit')
        self.cand_label = Gtk.Label(xalign=0)
        self.cand_box = self._floating(self.cand_label, 'zh-cand')

        self.title = 'zhterm'
        self.pid = None

    def _floating(self, label, css_class):
        box = Gtk.Box()
        box.get_style_context().add_class(css_class)
        box.add(label)
        box.set_halign(Gtk.Align.START)
        box.set_valign(Gtk.Align.START)
        box.set_no_show_all(True)
        label.show()
        self.add_overlay(box)
        self.set_overlay_pass_through(box, True)
        return box

    def spawn(self, argv, cwd):
        envv = child_environment()
        flags = GLib.SpawnFlags.SEARCH_PATH
        try:
            if hasattr(self.term, 'spawn_sync'):
                ok, pid = self.term.spawn_sync(Vte.PtyFlags.DEFAULT, cwd, argv, envv, flags, None, None, None)
                self.pid = pid
            else:
                self.term.spawn_async(Vte.PtyFlags.DEFAULT, cwd, argv, envv, flags, None, None, -1, None, None, None)
        except GLib.Error as err:
            self.term.feed(('無法執行 %s：%s\r\n' % (' '.join(argv), err.message)).encode('utf-8'))

    # ------------------------------------------------------------------
    def hide_ime(self):
        self.preedit_box.hide()
        self.cand_box.hide()

    def show_ime(self, preedit, cands):
        term = self.term
        font = term.get_font()
        fd = esc(font.to_string()) if font is not None else 'Monospace 12'

        self.preedit_label.set_markup('<span font_desc="%s">%s</span>' % (fd, esc(preedit)))
        if cands:
            self.cand_label.set_markup('<span font_desc="%s">%s</span>' % (fd, candidate_markup(cands)))

        # 游標位置（列需扣掉捲動量）
        col, row = term.get_cursor_position()
        top = int(round(term.get_vadjustment().get_value()))
        cw, ch = term.get_char_width(), term.get_char_height()
        origin = term.translate_coordinates(self, 0, 0) or (0, 0)
        ctx = term.get_style_context()
        pad = ctx.get_padding(ctx.get_state())
        x = origin[0] + pad.left + col * cw
        y = origin[1] + pad.top + (row - top) * ch
        width = self.get_allocated_width()
        height = self.get_allocated_height()

        # 中文字型的行高通常比終端機一列高：讓組字標籤在該列垂直置中，候選框放在標籤下方
        self.preedit_box.show()
        _pmin, pnat = self.preedit_box.get_preferred_size()
        py = max(0, y - max(0, (pnat.height - ch) // 2))
        self.preedit_box.set_margin_start(max(0, x))
        self.preedit_box.set_margin_top(py)

        if cands:
            self.cand_box.show()
            _min, nat = self.cand_box.get_preferred_size()
            cy = py + pnat.height + 2
            if cy + nat.height > height:
                cy = py - nat.height - 2
            cx = min(x, width - nat.width - 2)
            self.cand_box.set_margin_start(max(0, cx))
            self.cand_box.set_margin_top(max(0, cy))
        else:
            self.cand_box.hide()


class ZhTermWindow(Gtk.ApplicationWindow):
    def __init__(self, app, argv=None, cwd=None):
        Gtk.ApplicationWindow.__init__(self, application=app, title='zhterm')
        self.app = app
        self.cfg = app.cfg
        self.mode = 'off'
        # 單按 Shift 從英文切回中文時使用的輸入法
        self.last_scheme = self.cfg.startup_mode if self.cfg.startup_mode != 'off' else self.cfg.cycle_order[0]
        self.full_width = False
        self.special = SpecialInput()
        self.schemes = {}
        self.last_char = ''
        self.compose_page = None
        self._shift_tap = None
        self._render_pending = False

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(vbox)
        self.notebook = Gtk.Notebook(scrollable=True, show_border=False)
        self.notebook.connect('switch-page', self._on_switch_page)
        vbox.pack_start(self.notebook, True, True, 0)

        status = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        status.get_style_context().add_class('zh-status')
        self.message = Gtk.Label(xalign=0)
        self.message.set_ellipsize(Pango.EllipsizeMode.END)
        self.mode_label = Gtk.Label()
        self.mode_label.get_style_context().add_class('zh-mode')
        mode_event = Gtk.EventBox()
        mode_event.add(self.mode_label)
        mode_event.connect('button-press-event', lambda w, e: self._popup_menu(e) or True)
        status.pack_start(self.message, True, True, 0)
        status.pack_end(mode_event, False, False, 0)
        vbox.pack_end(status, False, False, 0)
        self._message_timer = None

        self.add_tab(argv, cwd)
        self.set_mode(self.cfg.startup_mode)

    # ------------------------------------------------------------------
    # 分頁
    # ------------------------------------------------------------------
    def add_tab(self, argv=None, cwd=None):
        page = TermPage(self, self.cfg)
        term = page.term
        term.connect('key-press-event', self._on_key, page)
        term.connect('key-release-event', self._on_key_release, page)
        term.connect('button-press-event', self._on_button)
        term.connect('scroll-event', self._on_scroll)
        term.connect('child-exited', self._on_child_exited, page)
        term.connect('window-title-changed', self._on_title, page)
        for sig in ('cursor-moved', 'contents-changed', 'size-allocate'):
            term.connect(sig, lambda *a: self._queue_render())
        term.get_vadjustment().connect('value-changed', lambda *a: self._queue_render())

        idx = self.notebook.append_page(page, Gtk.Label(label='zhterm'))
        self.notebook.set_tab_reorderable(page, True)
        page.show_all()
        page.hide_ime()
        self.notebook.set_show_tabs(self.notebook.get_n_pages() > 1)
        self.notebook.set_current_page(idx)
        page.spawn(argv or [self._shell()], cwd or os.getcwd())
        self._apply_cursor_color(page)
        term.grab_focus()
        return page

    def _shell(self):
        if self.cfg.shell:
            return self.cfg.shell
        shell = os.environ.get('SHELL')
        if not shell:
            try:
                shell = pwd.getpwuid(os.getuid()).pw_shell
            except KeyError:
                shell = None
        return shell or '/bin/sh'

    def current_page(self):
        n = self.notebook.get_current_page()
        return self.notebook.get_nth_page(n) if n >= 0 else None

    def close_tab(self, page):
        if self.compose_page is page:
            self._discard_composition()
        n = self.notebook.page_num(page)
        if n >= 0:
            self.notebook.remove_page(n)
        if self.notebook.get_n_pages() == 0:
            self.destroy()
            return
        self.notebook.set_show_tabs(self.notebook.get_n_pages() > 1)

    def _on_child_exited(self, term, status, page):
        self.close_tab(page)

    def _on_title(self, term, page):
        title = term.get_window_title() or 'zhterm'
        page.title = title
        self.notebook.set_tab_label_text(page, title if len(title) <= 30 else title[:29] + '…')
        if page is self.current_page():
            self.set_title(title)

    def _on_switch_page(self, notebook, page, num):
        # 切換分頁時，把組字內容送回原本的分頁
        if self.compose_page is not None and self.compose_page is not page:
            self._commit_pending(self.compose_page)
        self.set_title(getattr(page, 'title', 'zhterm'))
        self._queue_render()

    # ------------------------------------------------------------------
    # 輸入模式
    # ------------------------------------------------------------------
    @property
    def scheme(self):
        return None if self.mode == 'off' else self.schemes.get(self.mode)

    def _ensure_scheme(self, mode):
        if mode not in self.schemes:
            self.schemes[mode] = self.app.engine.create(mode, self.app.user, self.app.ime_options)
        return self.schemes[mode]

    def set_mode(self, mode, page=None):
        page = page or self.current_page()
        if mode != self.mode and page is not None:
            self._commit_pending(page, raw=(mode == 'off'))
        if mode != 'off':
            self._ensure_scheme(mode)
            self.last_scheme = mode
        self.mode = mode
        self._update_mode_label()
        for i in range(self.notebook.get_n_pages()):
            self._apply_cursor_color(self.notebook.get_nth_page(i))
        self._queue_render()

    def _update_mode_label(self):
        self.mode_label.set_text(mode_label(self.mode, self.full_width))
        ctx = self.mode_label.get_style_context()
        if self.mode == 'off':
            ctx.remove_class('zh-on')
        else:
            ctx.add_class('zh-on')
        tips = []
        if self.cfg.shift_toggle:
            tips.append('單按 Shift：切換中／英')
        tips.append('Shift+Space：切換全形／半形')
        tips.append('Ctrl+Shift+Space：切換輸入法（%s）' % '→'.join(SCHEMES[m] for m in self.cfg.cycle_order))
        self.mode_label.set_tooltip_text('\n'.join(tips))

    def toggle_chinese(self, page=None):
        """單按 Shift：切換中／英（回到上次使用的中文輸入法）"""
        self.set_mode(self.last_scheme if self.mode == 'off' else 'off', page)
        self.flash('切換到 ' + mode_label(self.mode, self.full_width))

    def cycle_scheme(self, page=None):
        """Ctrl+Shift+Space：依序切換注音／拼音／倉頡"""
        order = self.cfg.cycle_order
        current = self.mode if self.mode != 'off' else self.last_scheme
        nxt = order[(order.index(current) + 1) % len(order)] if current in order else order[0]
        self.set_mode(nxt, page)
        self.flash('切換到 ' + mode_label(nxt, self.full_width))

    def toggle_width(self, page=None):
        """Shift+Space：切換全形／半形"""
        page = page or self.current_page()
        if page is not None:
            self._commit_pending(page)
        self.full_width = not self.full_width
        self._update_mode_label()
        self.flash('全形' if self.full_width else '半形')

    def _apply_cursor_color(self, page):
        page.term.set_color_cursor(None if self.mode == 'off' else rgba(CURSOR_ZH))

    # ------------------------------------------------------------------
    # 按鍵
    # ------------------------------------------------------------------
    def _on_key(self, term, event, page):
        state = event.state
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(state & Gdk.ModifierType.MOD1_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        sup = bool(state & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK))
        name = Gdk.keyval_name(event.keyval) or ''

        # 單按 Shift（按下後沒有按其他鍵就放開）切換中／英：在 key-release 判斷
        if name in SHIFT_KEYS:
            self._shift_tap = event.time if not (ctrl or alt or sup) else None
            return False
        self._shift_tap = None

        if self._app_shortcut(page, name, event.keyval, ctrl, shift, alt):
            return True

        if name == 'space' and shift and not (alt or sup):
            if ctrl:
                self.cycle_scheme(page)    # Ctrl+Shift+Space：切換注音／拼音／倉頡
            else:
                self.toggle_width(page)    # Shift+Space：切換全形／半形
            return True

        uc = Gdk.keyval_to_unicode(event.keyval)
        ch = chr(uc) if uc else ''
        modified = ctrl or alt or sup

        scheme = self.scheme
        if scheme is None:
            # 英文模式：全形時把可見的英數字與符號轉成全形，其餘交給 VTE
            if self.full_width and not modified and ' ' <= ch <= '~':
                self._send(page, full_width_char(ch), convert=False)
                return True
            self._track_passthrough(ch, name, modified)
            return False

        if self.compose_page is not None and self.compose_page is not page:
            self._commit_pending(self.compose_page)

        # ` 開頭的特殊輸入（全形符號、Unicode、Big5）
        if self.special.active:
            return self._special_key(page, ch, name, modified)

        # Ctrl + 符號 → 全形符號（例如 Ctrl+, → ，；終端機控制鍵除外）
        if ctrl and not (alt or sup):
            sym = ctrl_symbol(ch)
            if sym:
                self._send(page, scheme.flush() + sym, convert=False)
                return True

        # 數字鍵盤一律輸出數字（不受 NumLock 影響）
        if self.cfg.numpad_digits and name in NUMPAD and not modified:
            self._send(page, scheme.flush() + NUMPAD[name])
            return True

        # 其他 Ctrl / Alt 組合鍵：先送出組字內容，再交給 shell
        if modified:
            if scheme.is_composing():
                self._send(page, scheme.flush())
            self.last_char = ''
            return False

        if name in SPECIAL_KEYS or name in ('Tab', 'ISO_Left_Tab'):
            if not scheme.is_composing():
                self.last_char = ''
                return False
            return self._apply(page, scheme.handle(('key', SPECIAL_KEYS.get(name, 'Tab'))))

        if ch:
            if ch == '`' and not scheme.has_window():
                if scheme.is_composing():
                    self._send(page, scheme.flush())
                self.special.start()
                self.compose_page = page
                self._queue_render()
                return True
            if ' ' <= ch <= '~':
                return self._apply(page, scheme.handle(('char', ch, self.last_char)))
            if scheme.is_composing():
                self._send(page, scheme.flush())
            self.last_char = ch
        return False

    def _on_key_release(self, term, event, page):
        name = Gdk.keyval_name(event.keyval) or ''
        if name in SHIFT_KEYS and self._shift_tap is not None:
            elapsed = (event.time - self._shift_tap) & 0xffffffff
            self._shift_tap = None
            if self.cfg.shift_toggle and elapsed <= SHIFT_TAP_MS:
                self.toggle_chinese(page)
        return False

    def _special_key(self, page, ch, name, modified):
        sp = self.special
        if name in ('Escape', 'BackSpace', 'Return', 'KP_Enter'):
            res = sp.handle(('key', SPECIAL_KEYS[name]))
        elif ch and ' ' <= ch <= '~' and not modified:
            res = sp.handle(('char', ch))
        else:
            sp.cancel()
            self.compose_page = None
            self._queue_render()
            return False
        if res.get('bell'):
            self.flash(res['bell'])
        if res.get('commit'):
            self._send(page, res['commit'], convert=False)
        self.compose_page = page if sp.active else None
        self._queue_render()
        return True

    def _track_passthrough(self, ch, name, modified):
        if ch and not modified and ch >= ' ':
            self.last_char = ch
        elif name in SPECIAL_KEYS or modified:
            self.last_char = ''

    def _apply(self, page, res):
        if res.get('bell'):
            self.flash(res['bell'])
        if res.get('commit'):
            self._send(page, res['commit'])
        else:
            self.compose_page = page if self.scheme and self.scheme.is_composing() else None
            self._queue_render()
        return not res.get('passthrough')

    def _send(self, page, text, convert=True):
        """送文字給 shell；全形模式下把英數字與符號轉成全形"""
        if text:
            if convert and self.full_width:
                text = full_width_text(text)
            data = text.encode('utf-8')
            term = page.term
            try:
                term.feed_child_binary(data)
            except TypeError:
                term.feed_child(text, len(data))
            adj = term.get_vadjustment()
            adj.set_value(adj.get_upper() - adj.get_page_size())
            self.last_char = text[-1]
        scheme = self.scheme
        composing = (scheme is not None and scheme.is_composing()) or self.special.active
        self.compose_page = page if composing else None
        self._queue_render()

    def _commit_pending(self, page, raw=False):
        if self.special.active:
            self.special.cancel()
        scheme = self.scheme
        if scheme is None or not scheme.is_composing():
            self._queue_render()
            return
        text = scheme.flush_raw() if raw and hasattr(scheme, 'flush_raw') else scheme.flush()
        self._send(page, text)

    def _discard_composition(self):
        if self.scheme is not None:
            self.scheme.reset()
        self.special.cancel()
        self.compose_page = None
        self._queue_render()

    def _app_shortcut(self, page, name, keyval, ctrl, shift, alt):
        """終端機本身的快速鍵。

        只使用「程式本來就收不到差別」的組合：VTE 對 Ctrl+Shift+字母送出的內容與 Ctrl+字母相同、
        Ctrl+= Ctrl++ Ctrl+0 送出的是一般的 = + 0、Ctrl+Tab 與 Tab 相同。
        會送出特殊內容的組合（Ctrl+- = Ctrl+_ 復原、Ctrl+PageUp/PageDown 等）一律交給程式。
        """
        if alt or not ctrl:
            return False
        term = page.term
        lower = Gdk.keyval_name(Gdk.keyval_to_lower(keyval)) or ''
        if name in ('Tab', 'ISO_Left_Tab', 'KP_Tab') and self.notebook.get_n_pages() > 1:
            if shift or name == 'ISO_Left_Tab':
                self._switch_tab(-1)            # Ctrl+Shift+Tab：上一個分頁
            else:
                self._switch_tab(1)             # Ctrl+Tab：下一個分頁
        elif shift and lower == 'c':
            self._copy(term)
        elif shift and lower == 'v':
            self._commit_pending(page)
            term.paste_clipboard()
        elif shift and lower == 't':
            self.add_tab(cwd=self._cwd_of(page))
        elif shift and lower == 'w':
            self.close_tab(page)
        elif shift and lower == 'n':
            self.app.new_window(cwd=self._cwd_of(page))
        elif name in ('plus', 'equal', 'KP_Add'):
            self._zoom(term, 1.1)
        elif name == 'KP_Subtract':
            self._zoom(term, 1 / 1.1)
        elif name in ('0', 'KP_0', 'KP_Insert') and not shift:
            self._zoom(term, None)
        else:
            return False
        self._queue_render()
        return True

    def _switch_tab(self, step):
        n = self.notebook.get_n_pages()
        self.notebook.set_current_page((self.notebook.get_current_page() + step) % n)

    @staticmethod
    def _zoom(term, factor):
        term.set_font_scale(1.0 if factor is None else min(5.0, max(0.3, term.get_font_scale() * factor)))

    def _on_scroll(self, term, event):
        self._shift_tap = None   # 按著 Shift 捲動不算單按 Shift
        if not event.state & Gdk.ModifierType.CONTROL_MASK:
            return False
        # Ctrl+滑鼠滾輪：放大／縮小字型
        direction = event.direction
        if direction == Gdk.ScrollDirection.SMOOTH:
            ok, dx, dy = event.get_scroll_deltas()
            if not ok or dy == 0:
                return True
            direction = Gdk.ScrollDirection.UP if dy < 0 else Gdk.ScrollDirection.DOWN
        if direction == Gdk.ScrollDirection.UP:
            self._zoom(term, 1.1)
        elif direction == Gdk.ScrollDirection.DOWN:
            self._zoom(term, 1 / 1.1)
        self._queue_render()
        return True

    @staticmethod
    def _copy(term):
        if hasattr(term, 'copy_clipboard_format'):
            term.copy_clipboard_format(Vte.Format.TEXT)
        else:
            term.copy_clipboard()

    @staticmethod
    def _cwd_of(page):
        pid = page.pid
        if pid:
            try:
                return os.readlink('/proc/%d/cwd' % pid)
            except OSError:
                pass
        uri = page.term.get_current_directory_uri()
        if uri:
            try:
                return GLib.filename_from_uri(uri)[0]
            except GLib.Error:
                pass
        return None

    # ------------------------------------------------------------------
    # 右鍵選單
    # ------------------------------------------------------------------
    def _on_button(self, term, event):
        self._shift_tap = None   # Shift+點選（延伸選取）不算單按 Shift
        if event.button == 3:
            self._popup_menu(event)
            return True
        return False

    def _popup_menu(self, event):
        page = self.current_page()
        menu = Gtk.Menu()

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.set_sensitive(sensitive)
            mi.connect('activate', lambda *a: cb())
            menu.append(mi)

        item('複製', lambda: self._copy(page.term), page.term.get_has_selection())
        item('貼上', lambda: page.term.paste_clipboard())
        menu.append(Gtk.SeparatorMenuItem())
        for m in ['zhuyin', 'pinyin', 'cangjie', 'off']:
            label = ('● ' if m == self.mode else '　 ') + ('英' if m == 'off' else '中（%s）' % SCHEMES[m])
            item(label, lambda m=m: self.set_mode(m, page))
        item(('● ' if self.full_width else '　 ') + '全形（Shift+Space）', lambda: self.toggle_width(page))
        menu.append(Gtk.SeparatorMenuItem())
        item('新分頁（Ctrl+Shift+T）', lambda: self.add_tab(cwd=self._cwd_of(page)))
        item('新視窗（Ctrl+Shift+N）', lambda: self.app.new_window(cwd=self._cwd_of(page)))
        item('清除選字學習記錄', self.app.clear_learning)
        menu.show_all()
        menu.attach_to_widget(self, None)
        if hasattr(menu, 'popup_at_pointer'):
            menu.popup_at_pointer(event)
        else:
            menu.popup(None, None, None, None, event.button, event.time)

    # ------------------------------------------------------------------
    # 畫面
    # ------------------------------------------------------------------
    def flash(self, text, seconds=3):
        self.message.set_text(text)
        if self._message_timer:
            GLib.source_remove(self._message_timer)
        self._message_timer = GLib.timeout_add_seconds(seconds, self._clear_message)

    def _clear_message(self):
        self.message.set_text('')
        self._message_timer = None
        return False

    def _queue_render(self):
        if not self._render_pending:
            self._render_pending = True
            GLib.idle_add(self._render)

    def _render(self):
        self._render_pending = False
        for i in range(self.notebook.get_n_pages()):
            p = self.notebook.get_nth_page(i)
            if p is not self.compose_page:
                p.hide_ime()
        scheme = self.scheme
        page = self.compose_page
        if page is not None and self.special.active:
            page.show_ime(self.special.buf, None)
            return False
        if scheme is None or page is None or not scheme.is_composing():
            if page is not None:
                page.hide_ime()
            return False
        v = scheme.view()
        pre = v['preedit']
        if v.get('caret') is not None:
            pre = pre[:v['caret']] + CARET + pre[v['caret']:]
        page.show_ime(pre, v['candidates'])
        return False


class ZhTermApp(Gtk.Application):
    def __init__(self, argv=None, cwd=None):
        Gtk.Application.__init__(self, application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.cfg = Config()
        if not self.cfg.system_input_method:
            disable_system_input_method()   # 必須在建立終端機之前
        self.engine = Engine()
        self.store = UserDictStore()
        self.user = UserModel(self.store.load(), self._schedule_save)
        self.user.enabled = self.cfg.learning
        self.ime_options = self.cfg.ime_options()
        self._argv = argv
        self._cwd = cwd
        self._save_timer = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property('gtk-application-prefer-dark-theme', True)
        provider = Gtk.CssProvider()
        provider.load_from_data((CSS % {'bg': self.cfg.background}).encode('utf-8'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        self.new_window(self._argv, self._cwd)
        # 視窗出現後再預先載入第一個中文輸入法的詞庫，避免第一次切換時等待
        first = next((m for m in self.cfg.cycle_order if m != 'off'), None)
        if first:
            GLib.idle_add(lambda: self.engine.ensure(first) and False)

    def new_window(self, argv=None, cwd=None):
        win = ZhTermWindow(self, argv, cwd)
        win.show_all()
        return win

    def clear_learning(self):
        self.user.clear()
        for win in self.get_windows():
            if isinstance(win, ZhTermWindow):
                win.flash('已清除選字學習記錄')

    def _schedule_save(self, data):
        if self._save_timer:
            GLib.source_remove(self._save_timer)
        self._save_timer = GLib.timeout_add_seconds(1, self._save)

    def _save(self):
        self._save_timer = None
        try:
            self.store.save(self.user.data)
        except (IOError, OSError) as err:
            sys.stderr.write('zhterm: 無法儲存選字記錄：%s\n' % err)
        return False

    def do_shutdown(self):
        if self._save_timer:
            GLib.source_remove(self._save_timer)
            self._save()
        Gtk.Application.do_shutdown(self)


def check():
    """顯示執行環境資訊（make check 也會用到）"""
    print('zhterm %s' % __version__)
    print('Python %s' % sys.version.split()[0])
    print('GTK %d.%d.%d' % (Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version()))
    print('VTE %d.%d.%d' % (Vte.get_major_version(), Vte.get_minor_version(), Vte.get_micro_version()))
    eng = Engine()
    for sid in ('zhuyin', 'pinyin', 'cangjie'):
        eng.ensure(sid)
    print('詞庫：%s（OK）' % eng.data_dir)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='zhterm', description='內建中文輸入法（注音／拼音／倉頡）的終端機')
    parser.add_argument('-e', '--command', nargs=argparse.REMAINDER, help='執行指定的指令（取代 shell）')
    parser.add_argument('-w', '--working-directory', help='起始目錄')
    parser.add_argument('--check', action='store_true', help='檢查執行環境後離開')
    parser.add_argument('--version', action='version', version='zhterm ' + __version__)
    args = parser.parse_args(argv)
    if args.check:
        return check()
    GLib.set_prgname('zhterm')
    GLib.set_application_name('中文終端機')
    app = ZhTermApp(args.command or None, args.working_directory)
    return app.run([sys.argv[0]])
