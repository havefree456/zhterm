# -*- coding: utf-8 -*-
"""zhterm 主程式：GTK 3 + VTE 終端機，內建中文輸入法

按鍵處理流程：
  在 VTE 處理按鍵之前攔截 key-press-event。
  切換鍵比照微軟注音：單按 Shift 切換中／英、Shift+Space 切換全形／半形，
  另以 Ctrl+Shift+Space 切換注音／拼音／倉頡（快速鍵可在設定中修改）。
  中文模式下按鍵送進輸入法；組字區（含符號、數字）顯示在視窗下方的狀態列，按 Enter 才送給程式。
  切換成英文時，組字區留在狀態列，之後打的英文也依序放進組字區（比照微軟注音），按 Enter 送出。
  除了輸入法的按鍵與設定中的快速鍵，其他按鍵組合都照常交給程式。
  另外關閉 GTK／ibus 的輸入功能，避免 Ctrl+Shift+U／E 吃掉之後的按鍵。
"""

import argparse
import os
import pwd
import shlex
import sys

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('Vte', '2.91')
gi.require_version('Pango', '1.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Vte  # noqa: E402

try:
    gi.require_version('GdkX11', '3.0')
    from gi.repository import GdkX11  # noqa: E402
except (ImportError, ValueError):   # 沒有 X11（例如只有 Wayland）
    GdkX11 = None

from . import __version__  # noqa: E402
from .config import Config, UserDictStore  # noqa: E402
from .fonts import font_desc_to_css, proportional_font_notice  # noqa: E402
from .ime import Engine, SCHEMES, UserModel  # noqa: E402
from .ime.punctuation import ctrl_symbol, full_width_char, full_width_text  # noqa: E402
from .ime.special import SpecialInput  # noqa: E402
from .keystate import MODIFIER_KEYS, SHIFT_KEYS, ShiftKeyTracker  # noqa: E402
from .shellcheck import csh_locale_problem  # noqa: E402
from .proc import find_running_program, terminate_session  # noqa: E402

APP_ID = 'org.zhterm.Zhterm'
CARET = '▏'

DEBUG = {'keys': False}

# 系統輸入功能（GTK／ibus）：預設關閉，避免它的 Ctrl+Shift+U／Ctrl+Shift+E 吃掉按鍵。
# 只影響 zhterm 本身；終端機裡執行的程式仍使用原本的 GTK_IM_MODULE。
_IM_ENV = {'overridden': False, 'original': None}


def debug(text):
    sys.stderr.write('[zhterm] %s\n' % text)
    sys.stderr.flush()


def describe_key(event):
    mods = []
    for flag, label in ((Gdk.ModifierType.SHIFT_MASK, 'Shift'), (Gdk.ModifierType.CONTROL_MASK, 'Ctrl'),
                        (Gdk.ModifierType.MOD1_MASK, 'Alt'), (Gdk.ModifierType.SUPER_MASK, 'Super'),
                        (Gdk.ModifierType.LOCK_MASK, 'CapsLock')):
        if event.state & flag:
            mods.append(label)
    return '%s（keyval=0x%x 硬體碼=%d 修飾鍵=%s）' % (Gdk.keyval_name(event.keyval), event.keyval,
                                                event.hardware_keycode, '+'.join(mods) or '無')


def disable_system_input_method():
    if not _IM_ENV['overridden']:
        _IM_ENV['original'] = os.environ.get('GTK_IM_MODULE')
        _IM_ENV['overridden'] = True
    os.environ['GTK_IM_MODULE'] = 'gtk-im-context-none'


def child_environment(window_id=None, im_unset=False):
    """額外給終端機中程式的環境變數（與 MATE Terminal、xterm 相同）

    WINDOWID：終端機視窗的 X 視窗編號。有些程式直接向 X 查詢鍵盤狀態（例如偵測只按 Shift+Ctrl），
    再用 WINDOWID 確認焦點在自己的終端機上；沒有這個變數時，這類快捷鍵不會生效。
    """
    envv = ['ZHTERM=1', 'COLORTERM=truecolor']
    if window_id:
        envv.append('WINDOWID=%d' % window_id)
    if _IM_ENV['overridden']:
        if _IM_ENV['original'] is not None:
            envv.append('GTK_IM_MODULE=' + _IM_ENV['original'])
        elif not im_unset:
            # 無法用 env -u 刪除時，設成空值（GTK 把空值視同未設定），不讓程式繼承 zhterm 的設定
            envv.append('GTK_IM_MODULE=')
    return envv


def child_argv(argv, cwd=None):
    """zhterm 本身關閉了 GTK 輸入功能；原本沒有設定 GTK_IM_MODULE 時，執行的程式也不帶這個變數。

    透過 env -u 執行；找不到程式時不經過 env，讓終端機顯示「無法執行」的錯誤訊息
    （否則 env 會直接結束，分頁或視窗一閃就關掉）。回傳 (argv, 是否已用 env -u 刪除)。
    """
    argv = list(argv)
    if not (argv and _IM_ENV['overridden'] and _IM_ENV['original'] is None and os.path.exists('/usr/bin/env')):
        return argv, False
    cmd = argv[0]
    if '/' in cmd:
        # 相對路徑以分頁的起始目錄為準（與直接執行時相同）
        base = cwd
        if not base:
            try:
                base = os.getcwd()
            except OSError:
                base = os.path.expanduser('~')
        prog = cmd if os.path.isabs(cmd) else os.path.join(base, cmd)
        if not (os.path.isfile(prog) and os.access(prog, os.X_OK)):
            prog = None
    else:
        prog = GLib.find_program_in_path(cmd)
    if not prog or '=' in prog:   # env 會把含 = 的參數當成變數設定
        return argv, False
    return ['/usr/bin/env', '-u', 'GTK_IM_MODULE', prog] + argv[1:], True


# 非組字時交給 VTE、組字時交給輸入法的特殊鍵
SPECIAL_KEYS = {
    'BackSpace': 'Backspace', 'Return': 'Enter', 'KP_Enter': 'Enter', 'Escape': 'Escape',
    'Left': 'Left', 'Right': 'Right', 'Up': 'Up', 'Down': 'Down',
    'Home': 'Home', 'End': 'End', 'Page_Up': 'PageUp', 'Page_Down': 'PageDown', 'Delete': 'Delete',
    # 數字鍵盤（NumLock 關閉時）的方向鍵與編輯鍵，與一般按鍵相同
    'KP_Left': 'Left', 'KP_Right': 'Right', 'KP_Up': 'Up', 'KP_Down': 'Down',
    'KP_Home': 'Home', 'KP_End': 'End', 'KP_Prior': 'PageUp', 'KP_Page_Up': 'PageUp',
    'KP_Next': 'PageDown', 'KP_Page_Down': 'PageDown', 'KP_Delete': 'Delete',
}

# 數字鍵盤的數字與運算符號（NumLock 開啟時）：中文模式下輸出數字與符號，不交給輸入法（與微軟注音相同）。
# NumLock 關閉時的 KP_End 等是方向鍵（見 SPECIAL_KEYS），中、英文模式相同
NUMPAD = {
    'KP_0': '0', 'KP_1': '1', 'KP_2': '2', 'KP_3': '3', 'KP_4': '4',
    'KP_5': '5', 'KP_6': '6', 'KP_7': '7', 'KP_8': '8', 'KP_9': '9',
    'KP_Decimal': '.', 'KP_Separator': '.', 'KP_Add': '+', 'KP_Subtract': '-',
    'KP_Multiply': '*', 'KP_Divide': '/',
}

# 組字中按下時先送出組字內容、再交給程式的按鍵（另含 F1–F12）
FLUSH_KEYS = ('Insert', 'KP_Insert', 'KP_Begin')


def _flushes_composition(name):
    return name in FLUSH_KEYS or (name.startswith('F') and name[1:].isdigit())

# Tango 調色盤（與 GNOME Terminal 預設相近）
PALETTE = [
    '#2e3436', '#cc0000', '#4e9a06', '#c4a000', '#3465a4', '#75507b', '#06989a', '#d3d7cf',
    '#555753', '#ef2929', '#8ae234', '#fce94f', '#729fcf', '#ad7fa8', '#34e2e2', '#eeeeec',
]
CURSOR_ZH = '#ffb000'

CSS = b"""
.zh-table { background-color: #252526; color: #d4d4d4; border: 1px solid #5a5a5a;
            border-radius: 3px; padding: 2px 6px; }
.zh-status { background-color: #2d2d2d; color: #cccccc; padding: 2px 8px; }
.zh-status button { padding: 0 4px; min-height: 0; min-width: 0; }
.zh-mode { color: #ffffff; padding: 0 8px; border-radius: 3px; background-color: #555555; }
.zh-mode.zh-on { background-color: #b36b00; }
.zh-tab-close { padding: 0; min-height: 0; min-width: 0; }
"""

PREEDIT = '<span foreground="#ffffff" underline="single">%s</span>'
HIGHLIGHT = '<span background="#094771" foreground="#ffffff">%s</span>'
DIM = '<span foreground="#8a8a8a">%s</span>'
ZWSP = '​'   # 空的狀態列標籤也保持一行高，避免狀態列高度變動造成終端機大小改變

CURSOR_SHAPES = {'block': Vte.CursorShape.BLOCK, 'ibeam': Vte.CursorShape.IBEAM,
                 'underline': Vte.CursorShape.UNDERLINE}
CURSOR_BLINK = {'system': Vte.CursorBlinkMode.SYSTEM, 'on': Vte.CursorBlinkMode.ON,
                'off': Vte.CursorBlinkMode.OFF}

SHORTCUT_MODS = (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK |
                 Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK)


def rgba(spec, fallback='#ffffff'):
    c = Gdk.RGBA()
    if not c.parse(spec):
        if not c.parse(fallback):
            c.parse('#ffffff')
    return c


def _parse_shell_argv(shell_cmd):
    """解析 shell 指令並展開開頭的 ~"""
    try:
        argv = shlex.split(shell_cmd)
    except ValueError:
        argv = [shell_cmd]
    if argv:
        argv[0] = os.path.expanduser(argv[0])
    return argv


def esc(text):
    return GLib.markup_escape_text(text)


def mode_label(mode, full_width=False):
    label = '英' if mode == 'off' else '中·' + SCHEMES[mode]
    return label + ('・全形' if full_width else '')


# ----------------------------------------------------------------------
# 快速鍵
# ----------------------------------------------------------------------
def _normalize_keyval(keyval):
    name = Gdk.keyval_name(keyval) or ''
    if name in ('ISO_Left_Tab', 'KP_Tab'):
        return Gdk.KEY_Tab
    return keyval


def _event_mods(state):
    mods = state & SHORTCUT_MODS
    if state & Gdk.ModifierType.MOD4_MASK:
        mods |= Gdk.ModifierType.SUPER_MASK
    return mods


def parse_shortcuts(cfg):
    """[(keyval, 修飾鍵, 功能)]"""
    table = []
    for action, accels in cfg.shortcuts().items():
        for accel in accels:
            key, mods = Gtk.accelerator_parse(accel)
            if key:
                table.append((Gdk.keyval_to_lower(_normalize_keyval(key)), mods & SHORTCUT_MODS, action))
    return table


def match_shortcut(table, event):
    keyval = _normalize_keyval(event.keyval)
    lower = Gdk.keyval_to_lower(keyval)
    mods = _event_mods(event.state)
    for key, m, action in table:
        if key == lower and m == mods:
            return action
    if mods & Gdk.ModifierType.SHIFT_MASK and _is_symbol(keyval):
        # Shift 產生的符號（例如 Ctrl+Shift+= 產生 plus）可以用不含 Shift 的寫法（<Control>plus）；
        # 只適用於可見符號，Tab 等功能鍵不適用（否則 Ctrl+Shift+Tab 可能被當成 Ctrl+Tab 的快捷鍵）
        rest = mods & ~Gdk.ModifierType.SHIFT_MASK
        for key, m, action in table:
            if key == keyval and m == rest:
                return action
    return None


def _is_symbol(keyval):
    """可見的符號（不是字母、數字、空白或 Tab 等功能鍵）"""
    uc = Gdk.keyval_to_unicode(keyval)
    return 0x20 < uc < 0x7f and not chr(uc).isalnum()


def accel_label(key, mods):
    """快速鍵的顯示名稱；數字鍵盤的按鍵加上「數字鍵盤」（GTK 預設與一般按鍵同名）"""
    label = Gtk.accelerator_get_label(key, mods)
    if (Gdk.keyval_name(key) or '').startswith('KP_'):
        part = Gtk.accelerator_get_label(key, 0)
        if label.endswith(part):
            label = label[:len(label) - len(part)] + '數字鍵盤' + part
    return label


def shortcut_label(accels):
    labels = []
    for accel in accels:
        key, mods = Gtk.accelerator_parse(accel)
        if key:
            labels.append(accel_label(key, mods))
    return '、'.join(labels)


def _event_time_ms(event):
    t = getattr(event, 'time', 0)
    return t if t else int(GLib.get_monotonic_time() // 1000) & 0xffffffff


def popup_menu(menu, widget, event):
    def cleanup(*a):
        def do_clean():
            if menu.get_attach_widget() is not None:
                menu.detach()
            menu.destroy()
            return False
        GLib.idle_add(do_clean)
    menu.connect('selection-done', cleanup)
    menu.show_all()
    menu.attach_to_widget(widget, None)
    if hasattr(menu, 'popup_at_pointer'):
        menu.popup_at_pointer(event)
    else:
        menu.popup(None, None, None, None, event.button, event.time)


def menu_item(menu, label, callback, sensitive=True):
    mi = Gtk.MenuItem(label=label)
    mi.set_sensitive(sensitive)
    mi.connect('activate', lambda *a: callback())
    menu.append(mi)
    return mi


# ----------------------------------------------------------------------
# 候選字顯示
# ----------------------------------------------------------------------
def candidate_inline_markup(cands):
    """狀態列中的候選字：橫排"""
    parts = []
    is_assoc = cands.get('kind') == 'assoc'
    if is_assoc:
        parts.append(DIM % '關聯詞（Shift+數字）')
    for i, t in enumerate(cands['items']):
        cell = '%d.%s' % (i + 1, esc(t))
        parts.append(HIGHLIGHT % cell if (not is_assoc and i == cands['highlight']) else cell)
    if cands['page_count'] > 1:
        parts.append(DIM % ('%d/%d' % (cands['page'] + 1, cands['page_count'])))
    if not cands.get('expanded') and cands['page_count'] > 1:
        parts.append(DIM % '（Tab 展開）')
    return '  '.join(parts)


def candidate_table_markup(cands):
    """表格檢視：每頁一列"""
    lines = []
    is_assoc = cands.get('kind') == 'assoc'
    for r, row in enumerate(cands['rows']):
        cells = []
        for i, t in enumerate(row):
            cell = '%d.%s' % (i + 1, esc(t))
            if not is_assoc and r == 0 and i == cands['highlight']:
                cell = HIGHLIGHT % cell
            cells.append(cell)
        line = '  '.join(cells)
        lines.append(line if r == 0 else DIM % line)
    return '\n'.join(lines)


def preedit_markup(view):
    text = view['preedit']
    caret = view.get('caret')
    if caret is None:
        return PREEDIT % esc(text) + CARET
    return PREEDIT % esc(text[:caret]) + CARET + PREEDIT % esc(text[caret:])


# ----------------------------------------------------------------------
def _schedule_reap(pid):
    """關閉分頁後非同步回收子程序，避免成為 zombie。

    透過 idle_add 延後執行，確保 Vte.Terminal 已先釋放內部 child_watch。
    """
    if not pid or pid <= 0:
        return

    def try_reap():
        try:
            done, _status = os.waitpid(pid, os.WNOHANG)
        except OSError:
            return False
        if done == 0 and hasattr(GLib, 'child_watch_add'):
            try:
                GLib.child_watch_add(GLib.PRIORITY_DEFAULT, pid, lambda *a: None)
            except (TypeError, ValueError):
                pass
        return False

    GLib.idle_add(try_reap)


class TermPage(Gtk.Overlay):
    """一個分頁：VTE 終端機 + 捲軸 + 候選字表格（浮在終端機左下角，不會改變終端機大小）"""

    _counter = 0

    def __init__(self, window, cfg):
        Gtk.Overlay.__init__(self)
        TermPage._counter += 1
        self.window = window
        self.number = TermPage._counter
        term = self.term = Vte.Terminal()
        term.set_mouse_autohide(True)
        term.set_size(cfg.columns, cfg.rows)
        if hasattr(term, 'set_cjk_ambiguous_width'):
            term.set_cjk_ambiguous_width(1)
        self.apply_settings(cfg)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        box.pack_start(term, True, True, 0)
        box.pack_start(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=term.get_vadjustment()),
                       False, False, 0)
        self.add(box)

        self.table_label = Gtk.Label(xalign=0)
        self.table_label.get_style_context().add_class('zh-font')
        self.table_box = Gtk.Box()
        self.table_box.get_style_context().add_class('zh-table')
        self.table_box.add(self.table_label)
        self.table_box.set_halign(Gtk.Align.START)
        self.table_box.set_valign(Gtk.Align.END)
        self.table_box.set_margin_start(4)
        self.table_box.set_margin_bottom(4)
        self.table_box.set_no_show_all(True)
        self.table_label.show()
        self.add_overlay(self.table_box)
        self.set_overlay_pass_through(self.table_box, True)

        self.auto_title = '終端機 %d' % self.number
        self.custom_title = None
        self.pid = None
        self._is_command = False
        self._exited = False
        self._cleaned = False
        self._term_signals = []
        self.tab_label = None

    @property
    def title(self):
        return self.custom_title or self.auto_title

    def apply_settings(self, cfg):
        term = self.term
        term.set_font(Pango.FontDescription.from_string(cfg.font))
        term.set_colors(rgba(cfg.foreground, '#d4d4d4'), rgba(cfg.background, '#1e1e1e'), [rgba(c) for c in PALETTE])
        term.set_scrollback_lines(cfg.scrollback)
        term.set_cursor_shape(CURSOR_SHAPES.get(cfg.cursor_shape, Vte.CursorShape.BLOCK))
        term.set_cursor_blink_mode(CURSOR_BLINK.get(cfg.cursor_blink, Vte.CursorBlinkMode.SYSTEM))
        term.set_audible_bell(cfg.audible_bell)
        term.set_scroll_on_output(cfg.scroll_on_output)
        term.set_scroll_on_keystroke(cfg.scroll_on_keystroke)

    def spawn(self, argv, cwd, is_command=False):
        self._is_command = bool(is_command)
        argv, im_unset = child_argv(argv, cwd)
        envv = child_environment(self.window.x11_id(), im_unset)
        flags = GLib.SpawnFlags.SEARCH_PATH
        try:
            if hasattr(self.term, 'spawn_sync'):
                ok, pid = self.term.spawn_sync(Vte.PtyFlags.DEFAULT, cwd, argv, envv, flags, None, None, None)
                self.pid = pid
            else:
                def on_spawn(term, pid, err, *user_data):
                    if err is not None:
                        if not self._cleaned:
                            term.feed(('無法執行 %s：%s\r\n' % (' '.join(argv), err.message)).encode('utf-8'))
                        return
                    self.pid = pid
                    if self._cleaned and pid and pid > 0:
                        terminate_session(pid)
                        _schedule_reap(pid)

                try:
                    self.term.spawn_async(Vte.PtyFlags.DEFAULT, cwd, argv, envv, flags,
                                          None, None, -1, None, on_spawn, None)
                except TypeError:
                    self.term.spawn_async(Vte.PtyFlags.DEFAULT, cwd, argv, envv, flags,
                                          None, None, -1, None, on_spawn)
        except GLib.Error as err:
            self.term.feed(('無法執行 %s：%s\r\n' % (' '.join(argv), err.message)).encode('utf-8'))

    def mark_exited(self):
        self._exited = True

    def _fg_pgrp(self):
        pty = self.term.get_pty()
        if pty is None:
            return None
        try:
            return os.tcgetpgrp(pty.get_fd())
        except OSError:
            return None

    def running_program(self):
        """分頁中仍在執行的程式名稱（沒有則回傳 None）"""
        if self._exited or self._cleaned or not self.pid:
            return None
        return find_running_program(self.pid, fg_pgrp=self._fg_pgrp(), is_command=self._is_command)

    def show_table(self, markup):
        self.table_label.set_markup(markup)
        self.table_box.show()

    def hide_table(self):
        self.table_box.hide()

    def cleanup(self, terminate=True, destroy=True):
        """終止分頁內程序、釋放 PTY 與斷開循環參考。"""
        if self._cleaned:
            return
        self._cleaned = True
        pid = self.pid
        exited = self._exited
        if terminate and not exited and pid:
            terminate_session(pid, self._fg_pgrp())
        for hid in self._term_signals:
            if self.term.handler_is_connected(hid):
                self.term.disconnect(hid)
        self._term_signals = []
        if hasattr(self.term, 'set_pty'):
            self.term.set_pty(None)
        if self.tab_label is not None:
            self.tab_label.cleanup(destroy=destroy)
            self.tab_label = None
        self.window = None
        if destroy:
            self.destroy()
        if terminate and not exited and pid:
            _schedule_reap(pid)


class TabLabel(Gtk.EventBox):
    """分頁標籤：名稱 + 關閉按鈕；按兩下重新命名、按右鍵開選單、按中鍵關閉"""

    def __init__(self, window, page):
        Gtk.EventBox.__init__(self)
        self.set_visible_window(False)
        self.window = window
        self.page = page
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.label = Gtk.Label(label=page.title)
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.label.set_width_chars(10)       # 會自動省略的標籤，GTK 預設只給最小寬度
        self.label.set_max_width_chars(24)
        close = Gtk.Button.new_from_icon_name('window-close-symbolic', Gtk.IconSize.MENU)
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_focus_on_click(False)
        close.get_style_context().add_class('zh-tab-close')
        close.set_tooltip_text('關閉分頁')
        self._close_btn = close
        self._close_hid = close.connect('clicked', self._on_close)
        box.pack_start(self.label, True, True, 0)
        box.pack_start(close, False, False, 0)
        self.add(box)
        self.set_tooltip_text('按兩下可重新命名')
        self._btn_hid = self.connect('button-press-event', self._on_button)
        self.show_all()

    def update(self):
        if self.window is None or self.page is None:
            return
        self.label.set_text(self.page.title)

    def _on_close(self, *a):
        if self.window is None or self.page is None:
            return
        self.window.request_close_tab(self.page)

    def _on_button(self, widget, event):
        if self.window is None or self.page is None:
            return False
        if event.type == Gdk.EventType._2BUTTON_PRESS and event.button == 1:
            self.window.rename_tab(self.page)
            return True
        if event.type == Gdk.EventType.BUTTON_PRESS:
            if event.button == 2:
                self.window.request_close_tab(self.page)
                return True
            if event.button == 3:
                self.window.popup_tab_menu(self.page, event)
                return True
        return False

    def cleanup(self, destroy=True):
        if self._close_btn is not None and self._close_hid:
            if self._close_btn.handler_is_connected(self._close_hid):
                self._close_btn.disconnect(self._close_hid)
        self._close_hid = None
        if self._btn_hid and self.handler_is_connected(self._btn_hid):
            self.disconnect(self._btn_hid)
        self._btn_hid = None
        self._close_btn = None
        self.window = None
        self.page = None
        if destroy:
            self.destroy()


class ZhTermWindow(Gtk.ApplicationWindow):
    def __init__(self, app, argv=None, cwd=None):
        Gtk.ApplicationWindow.__init__(self, application=app, title='zhterm')
        self.app = app
        self.cfg = app.cfg
        self.mode = 'off'
        start_mode = (self.cfg.startup_mode
                      if self.cfg.startup_mode == 'off' or self.cfg.startup_mode in self.cfg.cycle_order
                      else self.cfg.cycle_order[0])
        # 單按 Shift 從英文切回中文時使用的輸入法
        self.last_scheme = start_mode if start_mode != 'off' else self.cfg.cycle_order[0]
        self.full_width = False
        self.special = SpecialInput()
        self.schemes = {}
        self.last_char = ''
        self.compose_page = None
        self._shift = ShiftKeyTracker(
            schedule=GLib.timeout_add,
            cancel=GLib.source_remove,
            on_toggle=self._on_shift_toggle,
            on_replay=self._replay_deferred,
            on_debug=lambda msg: debug(msg) if DEBUG['keys'] else None,
        )
        self._replaying = False
        self._render_pending = 0
        self._closing = False
        self.ime_target = None   # 重新命名分頁時：輸入法組好的字送進這個輸入框，而不是終端機
        self.ime_target_page = None
        self._ime_popover = None

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(vbox)
        self.notebook = Gtk.Notebook(scrollable=True, show_border=False)
        self.notebook.set_can_focus(False)
        self.notebook.connect('switch-page', self._on_switch_page)
        add_btn = Gtk.Button.new_from_icon_name('list-add-symbolic', Gtk.IconSize.MENU)
        add_btn.set_relief(Gtk.ReliefStyle.NONE)
        add_btn.set_focus_on_click(False)
        add_btn.set_tooltip_text('新分頁（%s）' % shortcut_label(self.cfg.shortcuts()['new_tab']))
        add_btn.connect('clicked', lambda *a: self.add_tab(cwd=self._cwd_of(self.current_page())))
        add_btn.show()
        self.add_btn = add_btn
        self.notebook.set_action_widget(add_btn, Gtk.PackType.END)
        vbox.pack_start(self.notebook, True, True, 0)

        # 狀態列：組字區 | 候選字 | 訊息 | 設定 | 輸入模式
        status = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        status.get_style_context().add_class('zh-status')
        self.preedit_label = Gtk.Label(xalign=0)
        self.cand_label = Gtk.Label(xalign=0)
        self.cand_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.message = Gtk.Label(xalign=1)
        self.message.set_ellipsize(Pango.EllipsizeMode.START)
        self.mode_label = Gtk.Label()
        self.mode_label.get_style_context().add_class('zh-mode')
        for label in (self.preedit_label, self.cand_label, self.message, self.mode_label):
            label.get_style_context().add_class('zh-font')
        mode_event = Gtk.EventBox()
        mode_event.add(self.mode_label)
        mode_event.connect(
            'button-press-event',
            lambda w, e: (self._popup_menu(e) or True) if e.type == Gdk.EventType.BUTTON_PRESS else True,
        )
        settings_btn = Gtk.Button.new_from_icon_name('emblem-system-symbolic', Gtk.IconSize.MENU)
        settings_btn.set_relief(Gtk.ReliefStyle.NONE)
        settings_btn.set_focus_on_click(False)
        settings_btn.connect('clicked', lambda *a: self.app.open_settings(self))
        self.settings_btn = settings_btn
        status.pack_start(self.preedit_label, False, False, 0)
        status.pack_start(self.cand_label, True, True, 0)
        status.pack_start(self.message, False, False, 0)
        status.pack_end(mode_event, False, False, 0)
        status.pack_end(settings_btn, False, False, 0)
        vbox.pack_end(status, False, False, 0)
        self._message_timer = None

        self.connect('delete-event', self._on_delete)
        # 失去焦點時，按鍵的放開事件可能送到別的視窗：清除按鍵狀態與待確認計時
        self.connect('focus-out-event', lambda *a: self._shift.reset())
        # 取得焦點時載入其他 zhterm 新學到的字詞
        self.connect('focus-in-event', lambda *a: self.app.reload_learning() or False)
        self.connect('key-release-event', self._on_window_key_release)
        self.connect('destroy', self._on_destroy)
        self.realize()   # 先建立 X 視窗，才能把 WINDOWID 告訴分頁中的程式
        self.apply_config()
        self.add_tab(argv, cwd)
        self.set_mode(start_mode)
        notices = []
        notice_secs = 15
        if self.cfg.load_error and not app.config_warned:
            app.config_warned = True
            notices.append('設定檔讀取失敗，已改用預設值：%s' % self.cfg.load_error)
        if not app.font_warned:
            # 比例字型（例如 Droid Sans）在終端機中英數字會擠在一起（每次啟動只提醒一次）
            app.font_warned = True
            problem = proportional_font_notice(self.cfg.font)
            if problem:
                notices.append(problem)
                notice_secs = 30
        if not argv and not app.locale_warned:
            # csh／tcsh 的設定檔把語系設成 C 時，中文會變成亂碼：提醒修改方式（每次啟動只提醒一次）
            app.locale_warned = True
            problem = csh_locale_problem(self._shell_argv()[0])
            if problem:
                notices.append(problem)
                notice_secs = 30
        if notices:
            # 視窗大小決定後再顯示：顯示前就放進狀態列的長訊息會把新視窗撐寬
            GLib.idle_add(self._startup_notice, '；'.join(notices), notice_secs)

    def _startup_notice(self, text, seconds):
        self.flash(text, seconds)
        return False

    def x11_id(self):
        """視窗的 X 視窗編號（給程式的 WINDOWID）；不是 X11 時回傳 None"""
        gdk_window = self.get_window()
        if GdkX11 is not None and gdk_window is not None and isinstance(gdk_window, GdkX11.X11Window):
            return gdk_window.get_xid()
        return None

    def apply_config(self):
        """套用設定（設定視窗按下確定後也會呼叫）"""
        cfg = self.cfg
        if self.last_scheme not in cfg.cycle_order:   # 設定中取消勾選了上次使用的輸入法
            comp = self._composer()
            if comp is not None and comp.is_composing():
                self._commit_pending(self.compose_page or self.current_page())
            if self.mode != 'off':
                self.set_mode(cfg.cycle_order[0])
            else:
                self.last_scheme = cfg.cycle_order[0]
        self.settings_btn.set_tooltip_text('設定（%s）' % (shortcut_label(cfg.shortcuts()['preferences']) or '右鍵選單'))
        nt = shortcut_label(cfg.shortcuts()['new_tab'])
        self.add_btn.set_tooltip_text('新分頁（%s）' % nt if nt else '新分頁')
        for i in range(self.notebook.get_n_pages()):
            self.notebook.get_nth_page(i).apply_settings(cfg)
        self._update_tabs_visible()
        self._update_mode_label()
        self._queue_render()

    # ------------------------------------------------------------------
    # 分頁
    # ------------------------------------------------------------------
    def add_tab(self, argv=None, cwd=None):
        page = TermPage(self, self.cfg)
        term = page.term
        page._term_signals = [
            term.connect('key-press-event', self._on_key, page),
            term.connect('key-release-event', self._on_key_release, page),
            term.connect('button-press-event', self._on_button),
            term.connect('scroll-event', self._on_scroll),
            term.connect('child-exited', self._on_child_exited, page),
            term.connect('window-title-changed', self._on_title, page),
            term.connect('selection-changed', self._on_selection_changed),
        ]

        page.tab_label = TabLabel(self, page)
        idx = self.notebook.append_page(page, page.tab_label)
        self.notebook.set_tab_reorderable(page, True)
        page.show_all()
        page.hide_table()
        self._update_tabs_visible()
        self.notebook.set_current_page(idx)
        if not cwd:
            try:
                cwd = os.getcwd()
            except OSError:
                cwd = None
            if not cwd or not os.path.isdir(cwd):
                cwd = os.path.expanduser('~')
        page.spawn(argv or self._shell_argv(), cwd, is_command=bool(argv))
        self._apply_cursor_color(page)
        term.grab_focus()
        return page

    def _update_tabs_visible(self):
        self.notebook.set_show_tabs(
            self.cfg.always_show_tabs or self.notebook.get_n_pages() > 1 or self._ime_popover is not None
        )

    def _shell_argv(self):
        """設定中的 Shell 可以帶參數（例如 /bin/bash -l）"""
        if self.cfg.shell:
            argv = _parse_shell_argv(self.cfg.shell)
            if argv:
                return argv
        shell = os.environ.get('SHELL')
        if not shell:
            try:
                shell = pwd.getpwuid(os.getuid()).pw_shell
            except KeyError:
                shell = None
        return [shell or '/bin/sh']

    def current_page(self):
        n = self.notebook.get_current_page()
        return self.notebook.get_nth_page(n) if n >= 0 else None

    def pages(self):
        return [self.notebook.get_nth_page(i) for i in range(self.notebook.get_n_pages())]

    def _page_alive(self, page):
        return not self._closing and page is not None and self.notebook.page_num(page) >= 0

    def request_close_tab(self, page):
        """使用者要求關閉分頁：仍有程式在執行時先確認"""
        if not self._page_alive(page):
            return
        prog = page.running_program() if self.cfg.confirm_close else None
        if prog and not self._confirm('要關閉這個分頁嗎？', '分頁中的「%s」仍在執行，關閉後會被結束。' % prog):
            return
        if self._page_alive(page):
            self.close_tab(page)

    def close_tab(self, page):
        self._shift.cancel_for_page(page)
        pop = None
        if self.ime_target_page is page:   # 改名框開著時分頁被關閉：關閉改名框並恢復送給終端機
            pop = self._ime_popover
            self._ime_popover = None
            self.ime_target = None
            self.ime_target_page = None
        if self.compose_page is page:
            self._discard_composition()
        n = self.notebook.page_num(page)
        if n >= 0:
            self.notebook.remove_page(n)
        if pop is not None:
            pop.popdown() if hasattr(pop, 'popdown') else pop.hide()
            pop.destroy()
        page.cleanup(terminate=not page._exited, destroy=True)
        if self.notebook.get_n_pages() == 0:
            self._closing = True
            self.destroy()
            return
        self._update_tabs_visible()
        cur = self.current_page()
        if cur is not None and self.ime_target is None:
            cur.term.grab_focus()

    def _on_destroy(self, *args):
        self._closing = True
        self._ime_popover = None
        self.ime_target = None
        self.ime_target_page = None
        self._shift.reset()
        for page in list(self.pages()):
            page.cleanup(terminate=not page._exited, destroy=False)
        if self._message_timer:
            GLib.source_remove(self._message_timer)
            self._message_timer = None
        if self._render_pending:
            GLib.source_remove(self._render_pending)
            self._render_pending = 0

    def _on_window_key_release(self, widget, event):
        name = Gdk.keyval_name(event.keyval) or ''
        if name not in SHIFT_KEYS:
            self._shift.discard_keycode(event.hardware_keycode)
        return False

    def _on_delete(self, *args):
        if self._closing or not self.cfg.confirm_close:
            return False
        running = [p.running_program() for p in self.pages()]
        running = [r for r in running if r]
        if running and not self._confirm('要關閉視窗嗎？', '仍有程式在執行（%s），關閉後會被結束。' % '、'.join(running)):
            return True
        return False

    def _confirm(self, title, detail):
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.NONE, text=title)
        dlg.format_secondary_text(detail)
        dlg.add_button('取消', Gtk.ResponseType.CANCEL)
        dlg.add_button('關閉', Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.CANCEL)
        ok = dlg.run() == Gtk.ResponseType.OK
        dlg.destroy()
        return ok

    def _on_child_exited(self, term, status, page):
        page.mark_exited()
        self.close_tab(page)

    def _on_title(self, term, page):
        title = term.get_window_title()
        if title:
            page.auto_title = title
        self._update_title(page)

    def _update_title(self, page):
        if page.tab_label is not None:
            page.tab_label.update()
        if page is self.current_page():
            self.set_title(page.title)

    def _on_switch_page(self, notebook, page, num):
        # 切換分頁時，把組字內容送回原本的分頁
        if self.compose_page is not None and self.compose_page is not page:
            self._commit_pending(self.compose_page)
        self.set_title(getattr(page, 'title', 'zhterm'))
        self._queue_render()
        if self.ime_target is None:
            GLib.idle_add(self._focus_page_term, page)

    def _focus_page_term(self, page):
        if not self._closing and self.ime_target is None and self.current_page() is page:
            page.term.grab_focus()
        return False

    def _switch_tab(self, step):
        n = self.notebook.get_n_pages()
        self.notebook.set_current_page((self.notebook.get_current_page() + step) % n)

    def rename_tab(self, page):
        """重新命名分頁（留空則恢復自動名稱：程式設定的標題）"""
        if not self._page_alive(page):
            return
        if self._ime_popover is not None:
            old = self._ime_popover
            old.popdown() if hasattr(old, 'popdown') else old.hide()
        self.notebook.set_show_tabs(True)
        pop = Gtk.Popover.new(page.tab_label)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        hint = Gtk.Label(label='分頁名稱（留空則使用程式設定的標題）', xalign=0)
        entry = Gtk.Entry()
        entry.set_text(page.custom_title or '')
        entry.set_placeholder_text(page.auto_title)
        entry.set_width_chars(28)
        box.pack_start(hint, False, False, 0)
        box.pack_start(entry, False, False, 0)
        pop.add(box)

        def apply(*a):
            name = entry.get_text().strip()
            page.custom_title = name or None
            self._update_title(page)
            pop.popdown() if hasattr(pop, 'popdown') else pop.hide()

        def closed(*a):
            if not self._closing and self.ime_target is None:
                self._update_tabs_visible()
                # 焦點回到目前顯示的分頁（從其他分頁的右鍵選單改名時，被改名的分頁不是目前的分頁）
                current = self.current_page()
                (current or page).term.grab_focus()

        # 輸入框也可以用 zhterm 的輸入法打中文（系統輸入功能已關閉）
        def key_press(widget, event):
            return self._on_key(widget, event, page)

        def key_release(widget, event):
            return self._on_key_release(widget, event, page)

        def closed_with_ime(*a):
            self._shift.cancel_for_widget(entry)
            if self._ime_popover is pop:
                self._ime_popover = None
            if self.ime_target is entry:
                self._discard_composition()
                self.ime_target = None
                self.ime_target_page = None
            if self._page_alive(page):
                closed()
            GLib.idle_add(lambda: (pop.destroy(), False)[1])

        entry.connect('key-press-event', key_press)
        entry.connect('key-release-event', key_release)
        entry.connect('activate', apply)
        pop.connect('closed', closed_with_ime)
        self._commit_pending(self.compose_page or page)
        self.ime_target = entry
        self.ime_target_page = page
        self._ime_popover = pop
        pop.show_all()
        entry.grab_focus()

    def popup_tab_menu(self, page, event):
        if not self._page_alive(page):
            return
        menu = Gtk.Menu()
        menu_item(menu, '重新命名分頁…', lambda: self._page_alive(page) and self.rename_tab(page))
        menu_item(menu, '新分頁',
                  lambda: self.add_tab(cwd=self._cwd_of(page if self._page_alive(page) else self.current_page())))
        menu_item(menu, '關閉分頁', lambda: self._page_alive(page) and self.request_close_tab(page))
        popup_menu(menu, self, event)

    # ------------------------------------------------------------------
    # 輸入模式
    # ------------------------------------------------------------------
    @property
    def scheme(self):
        return None if self.mode == 'off' else self.schemes.get(self.mode)

    def _pending(self):
        """英文模式下仍留在組字區的內容（切換成英文前組好的字）"""
        if self.mode != 'off':
            return None
        s = self.schemes.get(self.last_scheme)
        return s if s is not None and s.is_composing() else None

    def _composer(self):
        """目前擁有組字區的輸入法"""
        return self.scheme if self.scheme is not None else self._pending()

    def _ensure_scheme(self, mode):
        if mode not in self.schemes:
            s = self.app.engine.create(mode, self.app.user, self.app.ime_options)
            s.full_width = self.full_width
            self.schemes[mode] = s
        return self.schemes[mode]

    def set_mode(self, mode, page=None):
        page = page or self.current_page()
        if mode != self.mode:
            self.special.cancel()
            if mode == 'off':
                # 切換成英文：注音刪掉未完注音、保留已組字；拼音直接送出原始英文；倉頡清除未完字碼
                if self.scheme is not None:
                    committed = self.scheme.leave_chinese()
                    if committed:
                        self._send(self.compose_page or page, committed)
            else:
                comp = self._composer()
                if comp is not None and comp.id != mode and comp.is_composing():
                    self._commit_pending(self.compose_page or page)
            if mode != 'off':
                self._ensure_scheme(mode)
                self.last_scheme = mode
        self.mode = mode
        if self._is_composing():
            if self.compose_page is None:
                self.compose_page = page
        else:
            self.compose_page = None
        self._update_mode_label()
        for p in self.pages():
            self._apply_cursor_color(p)
        self._queue_render()

    def _update_mode_label(self):
        self.mode_label.set_text(mode_label(self.mode, self.full_width))
        ctx = self.mode_label.get_style_context()
        if self.mode == 'off':
            ctx.remove_class('zh-on')
        else:
            ctx.add_class('zh-on')
        sc = self.cfg.shortcuts()
        tips = []
        if self.cfg.shift_toggle:
            tips.append('單按 Shift：切換中／英')
        if sc['toggle_width']:
            tips.append('%s：切換全形／半形' % shortcut_label(sc['toggle_width']))
        if sc['cycle_scheme']:
            tips.append('%s：切換輸入法（%s）' % (shortcut_label(sc['cycle_scheme']),
                                            '→'.join(SCHEMES[m] for m in self.cfg.cycle_order)))
        tips.append('按一下：選擇輸入法')
        self.mode_label.set_tooltip_text('\n'.join(tips))

    def toggle_chinese(self, page=None):
        """單按 Shift：切換中／英（回到上次使用的中文輸入法）"""
        self.set_mode(self.last_scheme if self.mode == 'off' else 'off', page)
        if DEBUG['keys']:
            debug('單按 Shift：切換到 ' + self.mode)
        self.flash('切換到 ' + mode_label(self.mode, self.full_width))

    def cycle_scheme(self, page=None):
        """依序切換注音／拼音／倉頡"""
        order = self.cfg.cycle_order
        current = self.mode if self.mode != 'off' else self.last_scheme
        nxt = order[(order.index(current) + 1) % len(order)] if current in order else order[0]
        self.set_mode(nxt, page)
        self.flash('切換到 ' + mode_label(nxt, self.full_width))

    def toggle_width(self, page=None):
        """切換全形／半形"""
        self.full_width = not self.full_width
        for s in self.schemes.values():
            s.full_width = self.full_width
        self._update_mode_label()
        self.flash('全形' if self.full_width else '半形')

    def _apply_cursor_color(self, page):
        page.term.set_color_cursor(None if self.mode == 'off' else rgba(CURSOR_ZH))

    # ------------------------------------------------------------------
    # 按鍵
    # ------------------------------------------------------------------
    def _on_key(self, widget, event, page):
        name = Gdk.keyval_name(event.keyval) or ''
        if not self._replaying:
            state = event.state
            shifted = bool(state & Gdk.ModifierType.SHIFT_MASK)
            other_mod = bool(state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK |
                                      Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK |
                                      Gdk.ModifierType.MOD4_MASK))
            if self._shift.on_key_press(
                    name, event.hardware_keycode, _event_time_ms(event),
                    shifted, other_mod, widget, page, event.copy, self.cfg.shift_toggle):
                return True
        handled = self._handle_key(widget, event, page)
        if DEBUG['keys']:
            debug('按下 %s → %s（模式：%s）' % (describe_key(event), 'zhterm 處理' if handled else '交給 VTE／程式', self.mode))
        return handled

    def _handle_key(self, widget, event, page):
        state = event.state
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(state & Gdk.ModifierType.MOD1_MASK)
        sup = bool(state & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK | Gdk.ModifierType.MOD4_MASK))
        name = Gdk.keyval_name(event.keyval) or ''

        if name in SHIFT_KEYS or name in MODIFIER_KEYS:
            return False

        uc = Gdk.keyval_to_unicode(event.keyval)
        ch = chr(uc) if uc else ''
        shifted = bool(state & Gdk.ModifierType.SHIFT_MASK)
        modified = ctrl or alt or sup

        if self.compose_page is not None and self.compose_page is not page:
            self._commit_pending(self.compose_page)

        scheme = self.scheme
        # 中文模式 Ctrl + 符號 → 中文符號，放進組字區（比照微軟注音，例如 Ctrl+, → ，、Ctrl+[ → 【）
        if not self.special.active and scheme is not None and ctrl and not (alt or sup):
            sym = ctrl_symbol(ch)
            if sym:
                return self._apply(page, scheme.insert_literal(sym))

        # 終端機與輸入法的快速鍵（可在設定中修改）
        action = match_shortcut(self.app.shortcut_table, event)
        if action and self.ime_target is not None and action not in ('toggle_width', 'cycle_scheme'):
            action = None   # 在重新命名的輸入框中只處理輸入法的快速鍵
        if action:
            if action in ('next_tab', 'prev_tab') and self.notebook.get_n_pages() < 2:
                action = None
            else:
                if self.special.active and action not in ('copy', 'zoom_in', 'zoom_out', 'zoom_reset', 'toggle_width'):
                    self.special.cancel()
                if self._run_action(action, page):
                    return True

        # ` 開頭的特殊輸入（全形符號、Unicode、Big5）
        if self.special.active:
            return self._special_key(page, ch, name, modified)

        # Shift+Enter → Ctrl+J（換行字元）：終端機送出的 Shift+Enter 與 Enter 相同（都是 CR），
        # ChipAgents 等命令列工具用 Ctrl+J 換行而不送出。組字中照常由輸入法處理（Enter 送出組字內容）
        if (name in ('Return', 'KP_Enter') and state & Gdk.ModifierType.SHIFT_MASK and not modified
                and self.cfg.shift_enter_newline and self.ime_target is None and not self._is_composing()):
            self._send(page, '\n')
            self.last_char = ''
            return True

        if scheme is None:
            pend = self._pending()
            if pend is not None:
                return self._english_compose_key(page, pend, ch, name, modified)
            # 英文模式：全形時把可見的英數字與符號轉成全形，其餘交給 VTE
            if self.full_width and not modified and ' ' <= ch <= '~':
                self._send(page, full_width_char(ch), convert=False)
                return True
            self._track_passthrough(ch, name, modified)
            return False

        # 數字鍵盤：候選窗開啟時 1–9 可直接選字；其餘情況輸出數字與符號
        if name in NUMPAD and not modified:
            val = NUMPAD[name]
            if val in '123456789' and scheme.has_candidate_window():
                return self._apply(page, scheme.handle(('char', val, self.last_char)))
            return self._apply(page, scheme.type_literal(val))

        # 其他 Ctrl / Alt 組合鍵：先送出組字內容，再交給程式
        if modified:
            if scheme.is_composing():
                self._send(page, scheme.flush())
            self.last_char = ''
            return False

        # Shift+Tab：先送出組字內容再交給程式（讓 CLI 工具在候選窗開啟時也能切換 mode）
        if (name == 'ISO_Left_Tab' or (name == 'Tab' and shifted)) and not modified:
            if scheme.is_composing():
                self._send(page, scheme.flush())
            self.last_char = ''
            return False

        # 未開候選窗時的 Shift+PageUp/PageDown/Home/End 交給 VTE 捲動終端機
        if (shifted and not scheme.has_window()
                and SPECIAL_KEYS.get(name) in ('PageUp', 'PageDown', 'Home', 'End')):
            return False

        if name in SPECIAL_KEYS or name in ('Tab', 'ISO_Left_Tab'):
            if not scheme.is_composing():
                self.last_char = ''
                return False
            return self._apply(page, scheme.handle(('key', SPECIAL_KEYS.get(name, 'Tab'))))

        if ch:
            if ch == '`' and not scheme.has_window():
                self.special.start()
                self.compose_page = page
                self._queue_render()
                return True
            if ' ' <= ch <= '~':
                return self._apply(page, scheme.handle(('char', ch, self.last_char)))
            if ch >= ' ' and ch != '\x7f':   # 其他可見字元（例如 Compose 輸入的字母）
                return self._apply(page, scheme.type_literal(ch))
        if scheme.is_composing() and _flushes_composition(name):
            self._send(page, scheme.flush())
            self.last_char = ''
        return False

    def _english_compose_key(self, page, pend, ch, name, modified):
        """英文模式下組字區仍有內容：英文依序放進組字區，Enter 送出（比照微軟注音）"""
        if modified:
            self._send(page, pend.flush())
            self.last_char = ''
            return False
        if name in ('Tab', 'ISO_Left_Tab'):
            self._send(page, pend.flush())
            return False
        if name in NUMPAD:
            return self._apply(page, pend.type_literal(NUMPAD[name]))
        if name in SPECIAL_KEYS:   # 含數字鍵盤的 Enter
            key = SPECIAL_KEYS[name]
            if key in ('Up', 'Down', 'PageUp', 'PageDown'):
                self._send(page, pend.flush())
                self.last_char = ''
                return False
            return self._apply(page, pend.handle(('key', key)))
        if ch >= ' ' and ch != '\x7f':
            return self._apply(page, pend.type_literal(ch))
        if _flushes_composition(name):
            self._send(page, pend.flush())
            self.last_char = ''
        return False

    def _on_key_release(self, widget, event, page):
        name = Gdk.keyval_name(event.keyval) or ''
        if DEBUG['keys']:
            debug('放開 %s（單按 Shift 計時：%s）' % (describe_key(event), self._shift.shift_tap))
        self._shift.on_key_release(name, event.hardware_keycode, _event_time_ms(event), page, self.cfg.shift_toggle)
        return False

    def _on_shift_toggle(self, page):
        if not self._closing:
            self.toggle_chinese(page)

    def _replay_deferred(self, widget, page, event, shifted, key_name):
        if self._closing:
            return
        if shifted:
            if key_name == 'Tab':
                event.key.keyval = Gdk.KEY_ISO_Left_Tab
            event.key.state = event.key.state | Gdk.ModifierType.SHIFT_MASK
            if DEBUG['keys']:
                debug('遠端桌面送出的 Shift+%s：已還原 Shift 修飾鍵' % key_name)
        self._replaying = True
        try:
            if widget.get_realized():
                widget.event(event)
        finally:
            self._replaying = False

    def _run_action(self, action, page):
        term = page.term
        if action in ('next_tab', 'prev_tab'):
            if self.notebook.get_n_pages() < 2:
                return False   # 只有一個分頁：照常交給程式
            self._switch_tab(1 if action == 'next_tab' else -1)
        elif action == 'copy':
            self._copy(term)
        elif action == 'paste':
            self._commit_pending(page)
            term.paste_clipboard()
        elif action == 'new_tab':
            self.add_tab(cwd=self._cwd_of(page))
        elif action == 'close_tab':
            self.request_close_tab(page)
        elif action == 'new_window':
            self.app.new_window(cwd=self._cwd_of(page))
        elif action == 'rename_tab':
            self.rename_tab(page)
        elif action == 'zoom_in':
            self._zoom(term, 1.1)
        elif action == 'zoom_out':
            self._zoom(term, 1 / 1.1)
        elif action == 'zoom_reset':
            self._zoom(term, None)
        elif action == 'preferences':
            self.app.open_settings(self)
        elif action == 'toggle_width':
            self.toggle_width(page)
        elif action == 'cycle_scheme':
            self.cycle_scheme(page)
        else:
            return False
        self._queue_render()
        return True

    def _special_key(self, page, ch, name, modified):
        sp = self.special
        if name in ('Escape', 'BackSpace', 'Return', 'KP_Enter') and not modified:
            res = sp.handle(('key', SPECIAL_KEYS[name]))
        elif name in NUMPAD and not modified:
            res = sp.handle(('char', NUMPAD[name]))
        elif ch and ' ' <= ch <= '~' and not modified:
            res = sp.handle(('char', ch))
        else:
            sp.cancel()
            comp = self._composer()
            if (comp is not None and comp.is_composing()
                    and (modified or name in ('Tab', 'ISO_Left_Tab') or _flushes_composition(name))):
                self._send(page, comp.flush())
                self.last_char = ''
            self.compose_page = page if self._is_composing() else None
            self._queue_render()
            return False
        if res.get('bell'):
            self.flash(res['bell'])
        if res.get('commit'):
            # 特殊輸入的結果比照 Ctrl+符號，放進組字區
            scheme = self.scheme
            if scheme is not None:
                self._apply(page, scheme.insert_literal(res['commit']))
            else:
                self._send(page, res['commit'], convert=False)
        self.compose_page = page if (sp.active or self._is_composing()) else None
        self._queue_render()
        return True

    def _track_passthrough(self, ch, name, modified):
        if ch and not modified and ch >= ' ':
            self.last_char = ch
        elif name in SPECIAL_KEYS or modified:
            self.last_char = ''

    def _is_composing(self):
        comp = self._composer()
        return (comp is not None and comp.is_composing()) or self.special.active

    def _apply(self, page, res):
        if res.get('bell'):
            self.flash(res['bell'])
        if res.get('commit'):
            self._send(page, res['commit'])
        else:
            self.compose_page = page if self._is_composing() else None
            self._queue_render()
        return not res.get('passthrough')

    def _send(self, page, text, convert=False):
        """送文字給程式。組字區與輸入法送出的文字已依當時的全形／半形轉換過；
        convert=True 時才依目前的全形模式轉換"""
        if text and self.ime_target is not None:
            if convert and self.full_width:
                text = full_width_text(text)
            entry = self.ime_target
            if entry.get_selection_bounds():
                entry.delete_selection()
            pos = entry.get_position()
            entry.insert_text(text, pos)
            entry.set_position(pos + len(text))
            text = ''
        if text:
            if convert and self.full_width:
                text = full_width_text(text)
            data = text.encode('utf-8')
            term = page.term
            try:
                term.feed_child_binary(data)
            except TypeError:
                term.feed_child(text, len(data))
            if self.cfg.scroll_on_keystroke:
                adj = term.get_vadjustment()
                adj.set_value(adj.get_upper() - adj.get_page_size())
            self.last_char = text[-1]
        self.compose_page = page if self._is_composing() else None
        self._queue_render()

    def _commit_pending(self, page):
        if self.special.active:
            self.special.cancel()
        comp = self._composer()
        if comp is None or not comp.is_composing():
            self.compose_page = None
            self._queue_render()
            return
        self._send(page, comp.flush())

    def _discard_composition(self):
        comp = self._composer()
        if comp is not None:
            comp.reset()
        self.special.cancel()
        self.compose_page = None
        self._queue_render()

    @staticmethod
    def _zoom(term, factor):
        term.set_font_scale(1.0 if factor is None else min(5.0, max(0.3, term.get_font_scale() * factor)))

    def _on_scroll(self, term, event):
        self._shift.on_mouse()   # 按著 Shift 捲動不算單按 Shift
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

    def _on_selection_changed(self, term):
        if self.cfg.copy_on_select and term.get_has_selection():
            self._copy(term)

    @staticmethod
    def _copy(term):
        if hasattr(term, 'copy_clipboard_format'):
            term.copy_clipboard_format(Vte.Format.TEXT)
        else:
            term.copy_clipboard()

    @staticmethod
    def _cwd_of(page):
        if page is None:
            return None
        pid = page.pid
        if pid:
            try:
                d = os.readlink('/proc/%d/cwd' % pid)
                if os.path.isdir(d):
                    return d
            except OSError:
                pass
        uri = page.term.get_current_directory_uri()
        if uri:
            try:
                d = GLib.filename_from_uri(uri)[0]
                if os.path.isdir(d):
                    return d
            except GLib.Error:
                pass
        return None

    # ------------------------------------------------------------------
    # 右鍵選單
    # ------------------------------------------------------------------
    def _on_button(self, term, event):
        self._shift.on_mouse()   # Shift+點選（延伸選取）不算單按 Shift
        if event.button == 2 and self._is_composing():
            self._commit_pending(self.compose_page or self.current_page())
        if event.button == 3:
            self._popup_menu(event)
            return True
        return False

    def _popup_menu(self, event):
        page = self.current_page()
        if not self._page_alive(page):
            return
        menu = Gtk.Menu()
        sc = self.cfg.shortcuts()

        def item(label, cb, sensitive=True, action=None):
            if action and sc.get(action):
                label += '（%s）' % shortcut_label(sc[action][:1])
            menu_item(menu, label, cb, sensitive)

        def paste():
            if self._page_alive(page):
                self._commit_pending(page)
                page.term.paste_clipboard()

        item('複製', lambda: self._page_alive(page) and self._copy(page.term), page.term.get_has_selection(), 'copy')
        item('貼上', paste, True, 'paste')
        menu.append(Gtk.SeparatorMenuItem())
        for m in ['zhuyin', 'pinyin', 'cangjie', 'off']:
            label = ('● ' if m == self.mode else '　 ') + ('英' if m == 'off' else '中（%s）' % SCHEMES[m])
            item(label, lambda m=m: self.set_mode(m, page if self._page_alive(page) else self.current_page()))
        item(('● ' if self.full_width else '　 ') + '全形',
             lambda: self.toggle_width(page if self._page_alive(page) else self.current_page()), True, 'toggle_width')
        menu.append(Gtk.SeparatorMenuItem())
        item('新分頁', lambda: self.add_tab(cwd=self._cwd_of(page if self._page_alive(page) else self.current_page())),
             True, 'new_tab')
        item('重新命名分頁…', lambda: self._page_alive(page) and self.rename_tab(page), True, 'rename_tab')
        item('關閉分頁', lambda: self._page_alive(page) and self.request_close_tab(page), True, 'close_tab')
        item('新視窗',
             lambda: self.app.new_window(cwd=self._cwd_of(page if self._page_alive(page) else self.current_page())),
             True, 'new_window')
        menu.append(Gtk.SeparatorMenuItem())
        item('設定…', lambda: self.app.open_settings(self), True, 'preferences')
        item('清除選字學習記錄', self.app.clear_learning)
        popup_menu(menu, self, event)

    # ------------------------------------------------------------------
    # 畫面
    # ------------------------------------------------------------------
    def flash(self, text, seconds=3):
        if self._closing:
            return
        self.message.set_text(text)
        self.message.set_tooltip_text(text)   # 狀態列放不下時，滑鼠移上去可以看完整的訊息
        if self._message_timer:
            GLib.source_remove(self._message_timer)
        self._message_timer = GLib.timeout_add_seconds(seconds, self._clear_message)

    def _clear_message(self):
        self._message_timer = None
        if not self._closing:
            self.message.set_text('')
            self.message.set_tooltip_text(None)
        return False

    def _queue_render(self):
        if not self._closing and not self._render_pending:
            self._render_pending = GLib.idle_add(self._render)

    def _render(self):
        """組字區與候選字顯示在下方的狀態列；表格檢視浮在終端機左下角"""
        self._render_pending = 0
        if self._closing:
            return False
        page = self.compose_page
        table_page = self.current_page() if self.ime_target is not None else page
        for p in self.pages():
            if p is not table_page:
                p.hide_table()
        comp = self._composer()
        cands = None
        if self.special.active:
            sp_markup = PREEDIT % esc(self.special.buf) + CARET
            if comp is not None and comp.is_composing():
                v = comp.view()
                text = v['preedit']
                caret = v.get('caret')
                if caret is None:
                    self.preedit_label.set_markup(PREEDIT % esc(text) + sp_markup)
                else:
                    self.preedit_label.set_markup(PREEDIT % esc(text[:caret]) + sp_markup + PREEDIT % esc(text[caret:]))
            else:
                self.preedit_label.set_markup(sp_markup)
        elif comp is not None and comp.is_composing():
            v = comp.view()
            self.preedit_label.set_markup(preedit_markup(v))
            cands = v['candidates']
        else:
            self.preedit_label.set_text(ZWSP)
        if cands:
            self.cand_label.set_markup(candidate_inline_markup(cands))
        else:
            self.cand_label.set_text(ZWSP)
        if table_page is not None:
            if cands and cands.get('expanded'):
                table_page.show_table(candidate_table_markup(cands))
            else:
                table_page.hide_table()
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
        self._learn_mtime = self.store.mtime()
        self.user.enabled = self.cfg.learning
        self.ime_options = self.cfg.ime_options()
        self.shortcut_table = []
        self._argv = argv
        self._cwd = cwd
        self._save_timer = None
        self._settings_dialog = None
        self.locale_warned = False
        self.config_warned = False
        self.font_warned = False
        self._font_provider = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property('gtk-application-prefer-dark-theme', True)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        screen = Gdk.Screen.get_default()
        Gtk.StyleContext.add_provider_for_screen(screen, provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._font_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(screen, self._font_provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._update_font_css()
        self.shortcut_table = parse_shortcuts(self.cfg)

    def _update_font_css(self):
        if self._font_provider is None:
            return
        desc = Pango.FontDescription.from_string(self.cfg.font)
        self._font_provider.load_from_data(font_desc_to_css(desc, '.zh-font').encode('utf-8'))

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

    def windows(self):
        return [w for w in self.get_windows() if isinstance(w, ZhTermWindow)]

    def apply_config(self):
        """設定視窗按下確定後：套用到所有視窗與分頁"""
        self.ime_options.clear()
        self.ime_options.update(self.cfg.ime_options())
        self.user.enabled = self.cfg.learning
        self.shortcut_table = parse_shortcuts(self.cfg)
        self._update_font_css()
        for win in self.windows():
            win.apply_config()

    def open_settings(self, window):
        from .settings import SettingsDialog
        if self._settings_dialog is not None:
            self._settings_dialog.present()
            return
        dlg = SettingsDialog(self, window)
        self._settings_dialog = dlg

        def done(*a):
            self._settings_dialog = None
            if window in self.windows() and not window._closing:
                page = window.current_page()
                if page is not None:
                    page.term.grab_focus()

        dlg.connect('destroy', done)
        dlg.show_all()

    def clear_learning(self):
        self.user.clear()
        for win in self.windows():
            win.flash('已清除選字學習記錄')

    def _schedule_save(self, data):
        if self._save_timer:
            GLib.source_remove(self._save_timer)
        self._save_timer = GLib.timeout_add_seconds(1, self._save)

    def _save(self):
        self._save_timer = None
        try:
            # 同時開了好幾個 zhterm（各自是獨立的程式）：先與檔案內容合併，避免蓋掉其他 zhterm 學到的字詞
            self.user.merge_from(self.store.load())
            self.store.save(self.user.data)
            self.user.mark_saved()
            self._learn_mtime = self.store.mtime()
        except (IOError, OSError) as err:
            sys.stderr.write('zhterm: 無法儲存選字記錄：%s\n' % err)
        return False

    def reload_learning(self):
        """其他 zhterm 更新過選字記錄時重新載入（保留這裡尚未存檔的變更）"""
        mtime = self.store.mtime()
        if mtime != self._learn_mtime:
            self._learn_mtime = mtime
            self.user.merge_from(self.store.load())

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
    cfg = Config()
    if cfg.load_error:
        print('設定檔讀取失敗（%s）：%s' % (cfg.path, cfg.load_error))
    problem = proportional_font_notice(cfg.font, detail=True)
    print(problem if problem else '字型：%s（等寬，OK）' % cfg.font)
    shell = ''
    if cfg.shell:
        argv = _parse_shell_argv(cfg.shell)
        if argv:
            shell = argv[0]
    if not shell:
        shell = os.environ.get('SHELL') or ''
    try:
        shell = shell or pwd.getpwuid(os.getuid()).pw_shell
    except KeyError:
        pass
    problem = csh_locale_problem(shell)
    if problem:
        print(problem)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='zhterm', description='內建中文輸入法（注音／拼音／倉頡）的終端機')
    parser.add_argument('-e', '--command', nargs=argparse.REMAINDER, help='執行指定的指令（取代 shell）')
    parser.add_argument('-w', '--working-directory', help='起始目錄')
    parser.add_argument('--check', action='store_true', help='檢查執行環境後離開')
    parser.add_argument('--debug-keys', action='store_true', help='在終端機（stderr）顯示每個按鍵的處理過程')
    parser.add_argument('--version', action='version', version='zhterm ' + __version__)
    args = parser.parse_args(argv)
    if args.check:
        return check()
    DEBUG['keys'] = args.debug_keys
    GLib.set_prgname('zhterm')
    GLib.set_application_name('中文終端機')
    app = ZhTermApp(args.command or None, args.working_directory)
    return app.run([sys.argv[0]])
