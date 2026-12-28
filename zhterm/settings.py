# -*- coding: utf-8 -*-
"""設定視窗：外觀、終端機、輸入法、快捷鍵。按「確定」後寫入 ~/.config/zhterm/zhterm.conf 並立即套用"""

from gi.repository import Gdk, Gtk

from .app import _event_mods, _is_symbol, _normalize_keyval, accel_label, rgba as _rgba
from . import fonts
from .config import SHORTCUTS
from .ime import SCHEMES

COLOR_PRESETS = [
    ('深色（預設）', '#d4d4d4', '#1e1e1e'),
    ('淺色', '#1e1e1e', '#ffffff'),
    ('Tango 深色', '#d3d7cf', '#2e3436'),
    ('Solarized 深色', '#839496', '#002b36'),
    ('Solarized 淺色', '#657b83', '#fdf6e3'),
    ('黑底綠字', '#00ff00', '#000000'),
]
CURSOR_SHAPES = [('block', '方塊'), ('ibeam', '直線'), ('underline', '底線')]
CURSOR_BLINK = [('system', '依系統設定'), ('on', '閃爍'), ('off', '不閃爍')]
STARTUP_MODES = [('off', '英文'), ('zhuyin', '中文（注音）'), ('pinyin', '中文（拼音）'), ('cangjie', '中文（倉頡）')]


def _hex(rgba):
    return '#%02x%02x%02x' % (int(round(rgba.red * 255)), int(round(rgba.green * 255)), int(round(rgba.blue * 255)))


class Form(Gtk.Grid):
    """左邊說明、右邊控制項的表單"""

    def __init__(self):
        Gtk.Grid.__init__(self, column_spacing=12, row_spacing=8)
        self.set_border_width(16)
        self.row = 0

    def field(self, label, widget, hint=None):
        if label:
            lab = Gtk.Label(label=label, xalign=0)
            self.attach(lab, 0, self.row, 1, 1)
            self.attach(widget, 1, self.row, 1, 1)
        else:
            self.attach(widget, 0, self.row, 2, 1)
        widget.set_hexpand(True)
        self.row += 1
        if hint:
            h = Gtk.Label(xalign=0)
            h.set_markup('<small>%s</small>' % hint)
            h.set_line_wrap(True)
            h.get_style_context().add_class('dim-label')
            self.attach(h, 0 if not label else 1, self.row, 1 if label else 2, 1)
            self.row += 1
        return widget

    def check(self, label, active, hint=None):
        cb = Gtk.CheckButton(label=label)
        cb.set_active(active)
        return self.field(None, cb, hint)

    def section(self, title):
        lab = Gtk.Label(xalign=0)
        lab.set_markup('<b>%s</b>' % title)
        if self.row:
            lab.set_margin_top(8)
        self.attach(lab, 0, self.row, 2, 1)
        self.row += 1


def _combo(items, current):
    combo = Gtk.ComboBoxText()
    for key, label in items:
        combo.append(key, label)
    combo.set_active_id(current)
    if combo.get_active_id() is None:
        combo.set_active(0)
    return combo


def _spin(value, lo, hi, step=1):
    spin = Gtk.SpinButton.new_with_range(lo, hi, step)
    spin.set_value(value)
    return spin


def _accel_conflicts(k1, m1, k2, m2):
    nk1, nk2 = _normalize_keyval(k1), _normalize_keyval(k2)
    if (Gdk.keyval_to_lower(nk1), m1) == (Gdk.keyval_to_lower(nk2), m2):
        return True
    if (m1 & Gdk.ModifierType.SHIFT_MASK) and _is_symbol(nk1) and (nk1, m1 & ~Gdk.ModifierType.SHIFT_MASK) == (nk2, m2):
        return True
    if (m2 & Gdk.ModifierType.SHIFT_MASK) and _is_symbol(nk2) and (nk2, m2 & ~Gdk.ModifierType.SHIFT_MASK) == (nk1, m1):
        return True
    return False


class SettingsDialog(Gtk.Dialog):
    def __init__(self, app, window):
        Gtk.Dialog.__init__(self, title='zhterm 設定', transient_for=window, modal=False)
        self.app = app
        self.cfg = app.cfg
        self.owner = window
        self.set_default_size(620, 560)
        self.add_button('取消', Gtk.ResponseType.CANCEL)
        self.add_button('確定', Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)

        nb = Gtk.Notebook()
        nb.append_page(self._scroll(self._appearance()), Gtk.Label(label='外觀'))
        nb.append_page(self._scroll(self._terminal()), Gtk.Label(label='終端機'))
        nb.append_page(self._scroll(self._ime()), Gtk.Label(label='輸入法'))
        nb.append_page(self._shortcuts(), Gtk.Label(label='快捷鍵'))
        self.get_content_area().pack_start(nb, True, True, 0)
        self.connect('response', self._on_response)

    @staticmethod
    def _scroll(child):
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.add(child)
        return sw

    # ------------------------------------------------------------------
    def _appearance(self):
        cfg = self.cfg
        f = Form()
        f.section('字型')
        self.font = Gtk.FontButton()
        self.font.set_font(cfg.font)
        # 關閉 use-font：GTK 3.22 內部對含數字／空白的字型名稱（如 Courier 10 Pitch）會發出 font-family 解析警告
        self.font.set_use_font(False)
        self.font.set_show_size(True)
        if hasattr(self.font, 'set_filter_func'):
            self.font.set_filter_func(fonts.chooser_filter)
        f.field('字型與大小', self.font, '只列出英數字等寬的字型（比例字型在終端機中會擠在一起）。中文建議使用 Noto Sans Mono CJK TC 等含中文的等寬字型。')
        f.section('顏色')
        self.preset = Gtk.ComboBoxText()
        self.preset.append('', '（自訂）')
        for i, (name, _fg, _bg) in enumerate(COLOR_PRESETS):
            self.preset.append(str(i), name)
        self.preset.set_active_id('')
        self.preset.connect('changed', self._on_preset)
        f.field('配色', self.preset)
        self._syncing_preset = False
        self.fg = Gtk.ColorButton.new_with_rgba(_rgba(cfg.foreground, '#d4d4d4'))
        self.bg = Gtk.ColorButton.new_with_rgba(_rgba(cfg.background, '#1e1e1e'))
        self.fg.connect('color-set', self._on_color_set)
        self.bg.connect('color-set', self._on_color_set)
        f.field('文字顏色', self.fg)
        f.field('背景顏色', self.bg)
        for i, (_n, fg, bg) in enumerate(COLOR_PRESETS):
            if fg == cfg.foreground.lower() and bg == cfg.background.lower():
                self.preset.set_active_id(str(i))
        f.section('游標')
        self.cursor_shape = _combo(CURSOR_SHAPES, cfg.cursor_shape)
        f.field('形狀', self.cursor_shape)
        self.cursor_blink = _combo(CURSOR_BLINK, cfg.cursor_blink)
        f.field('閃爍', self.cursor_blink, '中文模式時游標為橘色。')
        f.section('視窗')
        self.columns = _spin(cfg.columns, 20, 1000)
        self.rows = _spin(cfg.rows, 5, 500)
        f.field('寬度（欄）', self.columns)
        f.field('高度（列）', self.rows, '新開的視窗使用這個大小。')
        self.always_tabs = f.check('一律顯示分頁列', cfg.always_show_tabs, '關閉時只有兩個以上分頁才顯示分頁列。')
        return f

    def _on_preset(self, combo):
        if self._syncing_preset:
            return
        key = combo.get_active_id()
        if key:
            _n, fg, bg = COLOR_PRESETS[int(key)]
            self._syncing_preset = True
            try:
                self.fg.set_rgba(_rgba(fg))
                self.bg.set_rgba(_rgba(bg))
            finally:
                self._syncing_preset = False

    def _on_color_set(self, *a):
        if self._syncing_preset:
            return
        fg_hex = _hex(self.fg.get_rgba())
        bg_hex = _hex(self.bg.get_rgba())
        matched = ''
        for i, (_n, fg, bg) in enumerate(COLOR_PRESETS):
            if fg == fg_hex and bg == bg_hex:
                matched = str(i)
                break
        self._syncing_preset = True
        try:
            self.preset.set_active_id(matched)
        finally:
            self._syncing_preset = False

    def _terminal(self):
        cfg = self.cfg
        f = Form()
        f.section('捲動')
        self.scrollback = _spin(cfg.scrollback, -1, 1000000, 100)
        f.field('捲動緩衝行數', self.scrollback, '-1 為不限。')
        self.scroll_output = f.check('有新輸出時自動捲到最下面', cfg.scroll_on_output)
        self.scroll_key = f.check('按鍵時自動捲到最下面', cfg.scroll_on_keystroke)
        f.section('行為')
        self.shell = Gtk.Entry()
        self.shell.set_text(cfg.shell)
        self.shell.set_placeholder_text('留空則使用登入 shell（$SHELL）')
        f.field('Shell', self.shell, '新分頁、新視窗使用。')
        self.bell = f.check('響鈴時發出聲音', cfg.audible_bell)
        self.copy_select = f.check('選取文字時自動複製到剪貼簿', cfg.copy_on_select)
        self.confirm = f.check('關閉仍有程式在執行的分頁或視窗前先確認', cfg.confirm_close)
        self.shift_enter = f.check(
            'Shift+Enter 送出 Ctrl+J（換行）', cfg.shift_enter_newline,
            '讓 ChipAgents 等命令列工具換行而不送出（終端機無法分辨 Shift+Enter 與 Enter）。'
            '在 shell 中 Ctrl+J 與 Enter 相同。')
        self.system_im = f.check(
            '使用系統（GTK／ibus）的輸入功能', cfg.system_input_method,
            '預設關閉：它的 Ctrl+Shift+U、Ctrl+Shift+E 會吃掉之後的按鍵，讓程式收不到快捷鍵。'
            '需要死鍵或 Compose 鍵輸入歐洲語言字母時才開啟。<b>重新啟動 zhterm 後生效。</b>')
        return f

    def _ime(self):
        cfg = self.cfg
        f = Form()
        f.section('切換')
        self.startup = _combo(STARTUP_MODES, cfg.startup_mode)
        f.field('啟動時的模式', self.startup)
        self.shift_toggle = f.check('單按 Shift 切換中／英', cfg.shift_toggle)
        self.order = Gtk.ListStore(bool, str, str)
        for sid in cfg.cycle_order:
            self.order.append([True, sid, SCHEMES[sid]])
        for sid in ('zhuyin', 'pinyin', 'cangjie'):
            if sid not in cfg.cycle_order:
                self.order.append([False, sid, SCHEMES[sid]])
        view = Gtk.TreeView(model=self.order)
        view.set_headers_visible(False)
        view.set_reorderable(True)
        toggle = Gtk.CellRendererToggle()
        toggle.connect('toggled', lambda r, path: self.order.set_value(
            self.order.get_iter(path), 0, not self.order[path][0]))
        view.append_column(Gtk.TreeViewColumn('', toggle, active=0))
        view.append_column(Gtk.TreeViewColumn('', Gtk.CellRendererText(), text=2))
        f.field('使用的輸入法', view, '勾選要使用的輸入法，拖曳調整切換順序（第一個為預設的中文輸入法）。')
        f.section('選字')
        self.page_size = _spin(cfg.page_size, 3, 9)
        f.field('每頁候選字數', self.page_size)
        self.max_len = _spin(cfg.max_syllables, 4, 60)
        f.field('組字區最多字數', self.max_len, '超過時自動送出最前面的字。')
        self.assoc = f.check('注音選字後顯示關聯詞（Shift+數字選取）', cfg.associated)
        self.learning = f.check('記住選過的字詞', cfg.learning)
        clear = Gtk.Button(label='清除選字學習記錄')
        clear.connect('clicked', lambda *a: self.app.clear_learning())
        clear.set_halign(Gtk.Align.START)
        f.field(None, clear)
        f.section('符號')
        self.chinese_punct = f.check(
            '不按 Ctrl 的標點也輸出中文標點', cfg.chinese_punctuation_without_ctrl,
            '預設關閉，與微軟注音相同：注音與倉頡只有 Ctrl+符號（例如 Ctrl+, → ，、Ctrl+[ → 【）才是中文符號；'
            '拼音依原生習慣一律單按輸出中文標點。')
        return f

    def _shortcuts(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(16)
        hint = Gtk.Label(xalign=0)
        hint.set_line_wrap(True)
        hint.set_markup('<small>按兩下「快捷鍵」欄位後按下新的組合鍵；按 Backspace 清除（不使用）。'
                        '修改後只保留一組。這些組合鍵由 zhterm 使用，不會送給終端機裡的程式；'
                        '中文模式下 Ctrl+符號鍵優先輸出中文符號。</small>')
        box.pack_start(hint, False, False, 0)
        # 功能代號, 說明, 第一組 keyval, 第一組修飾鍵, 全部（空白分隔）, 其他組合的說明
        self.sc_store = Gtk.ListStore(str, str, int, Gdk.ModifierType, str, str)
        current = self.cfg.shortcuts()
        for key, label, _default in SHORTCUTS:
            self._sc_append(key, label, current[key])
        view = Gtk.TreeView(model=self.sc_store)
        view.append_column(Gtk.TreeViewColumn('功能', Gtk.CellRendererText(), text=1))
        accel = Gtk.CellRendererAccel()
        accel.set_property('editable', True)
        accel.set_property('accel-mode', Gtk.CellRendererAccelMode.OTHER)
        accel.connect('accel-edited', self._on_accel_edited)
        accel.connect('accel-cleared', self._on_accel_cleared)
        column = Gtk.TreeViewColumn('快捷鍵', accel)

        def show_accel(col, cell, model, it, data=None):
            key, mods = model[it][2], model[it][3]
            cell.set_property('accel-key', key)
            cell.set_property('accel-mods', mods)
            cell.set_property('text', accel_label(key, mods) if key else '（不使用）')

        column.set_cell_data_func(accel, show_accel)
        view.append_column(column)
        view.append_column(Gtk.TreeViewColumn('其他組合', Gtk.CellRendererText(), text=5))
        sw = Gtk.ScrolledWindow()
        sw.add(view)
        box.pack_start(sw, True, True, 0)
        reset = Gtk.Button(label='全部還原預設值')
        reset.set_halign(Gtk.Align.START)
        reset.connect('clicked', self._on_reset_shortcuts)
        box.pack_start(reset, False, False, 0)
        return box

    def _sc_row(self, key, label, accels):
        first_key, first_mods = (0, Gdk.ModifierType(0))
        others = []
        for i, a in enumerate(accels):
            k, m = Gtk.accelerator_parse(a)
            if not k:
                continue
            if not first_key:
                first_key, first_mods = k, m
            else:
                others.append(accel_label(k, m))
        return [key, label, first_key, first_mods, ' '.join(accels), '、'.join(others)]

    def _sc_append(self, key, label, accels):
        self.sc_store.append(self._sc_row(key, label, accels))

    def _on_accel_edited(self, renderer, path, key, mods, hw):
        mods = _event_mods(mods)
        if not mods and not (Gdk.KEY_F1 <= key <= Gdk.KEY_F12):
            self._warn('快捷鍵必須包含修飾鍵（例如 Ctrl、Alt、Shift），或是 F1–F12 功能鍵。')
            return
        uc = Gdk.keyval_to_unicode(key)
        if mods == Gdk.ModifierType.SHIFT_MASK and uc > 0x20 and uc != 0x7f:
            self._warn('不可只用 Shift 搭配一般字元作為快捷鍵（會影響英文大小寫與符號輸入）。')
            return
        it = self.sc_store.get_iter(path)
        cur_action = self.sc_store[it][0]
        for row in self.sc_store:
            if row[0] == cur_action:
                continue
            for existing in row[4].split():
                ek, em = Gtk.accelerator_parse(existing)
                if ek and _accel_conflicts(key, mods, ek, _event_mods(em)):
                    self._warn('「%s」已與「%s」重複。' % (accel_label(key, mods), row[1]))
                    return
        accel = Gtk.accelerator_name(key, mods)
        self.sc_store[it] = self._sc_row(cur_action, self.sc_store[it][1], [accel])

    def _warn(self, text):
        msg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.OK, text=text)
        msg.run()
        msg.destroy()

    def _on_accel_cleared(self, renderer, path):
        it = self.sc_store.get_iter(path)
        self.sc_store[it] = self._sc_row(self.sc_store[it][0], self.sc_store[it][1], [])

    def _on_reset_shortcuts(self, *a):
        self.sc_store.clear()
        for key, label, default in SHORTCUTS:
            self._sc_append(key, label, default.split())

    # ------------------------------------------------------------------
    def _on_response(self, dialog, response):
        if response == Gtk.ResponseType.OK:
            if not self._collect():
                return
            self.app.apply_config()
            wins = self.app.windows()
            target = self.owner if self.owner in wins and not self.owner._closing else (wins[0] if wins else None)
            try:
                self.cfg.save()
                if target is not None:
                    target.flash('已儲存設定（%s）' % self.cfg.path, 4)
            except (IOError, OSError) as err:
                if target is not None:
                    target.flash('設定已套用，但無法儲存（重新啟動後會恢復原設定）：%s' % err, 10)
        self.destroy()

    def _collect(self):
        cfg = self.cfg
        order = [row[1] for row in self.order if row[0]]
        if not order:
            self._warn('請至少勾選一種輸入法')
            return False
        cfg.font = self.font.get_font() or cfg.font
        cfg.foreground = _hex(self.fg.get_rgba())
        cfg.background = _hex(self.bg.get_rgba())
        cfg.cursor_shape = self.cursor_shape.get_active_id()
        cfg.cursor_blink = self.cursor_blink.get_active_id()
        cfg.columns = int(self.columns.get_value())
        cfg.rows = int(self.rows.get_value())
        cfg.always_show_tabs = self.always_tabs.get_active()
        cfg.scrollback = int(self.scrollback.get_value())
        cfg.scroll_on_output = self.scroll_output.get_active()
        cfg.scroll_on_keystroke = self.scroll_key.get_active()
        cfg.shell = self.shell.get_text().strip()
        cfg.audible_bell = self.bell.get_active()
        cfg.copy_on_select = self.copy_select.get_active()
        cfg.confirm_close = self.confirm.get_active()
        cfg.shift_enter_newline = self.shift_enter.get_active()
        cfg.system_input_method = self.system_im.get_active()
        cfg.startup_mode = self.startup.get_active_id()
        cfg.shift_toggle = self.shift_toggle.get_active()
        cfg.cycle_order = order
        if cfg.startup_mode != 'off' and cfg.startup_mode not in order:
            cfg.startup_mode = order[0]
        cfg.page_size = int(self.page_size.get_value())
        cfg.max_syllables = int(self.max_len.get_value())
        cfg.associated = self.assoc.get_active()
        cfg.learning = self.learning.get_active()
        cfg.chinese_punctuation_without_ctrl = self.chinese_punct.get_active()
        for row in self.sc_store:
            setattr(cfg, 'shortcut_' + row[0], row[4])
        return True
