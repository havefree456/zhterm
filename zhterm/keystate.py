# -*- coding: utf-8 -*-
"""Shift 單按切換與遠端桌面（VNC／RDP）Shift+按鍵還原的狀態機（不依賴 GTK）"""

SHIFT_KEYS = ('Shift_L', 'Shift_R')
MODIFIER_KEYS = (
    'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Super_L', 'Super_R',
    'Meta_L', 'Meta_R', 'Hyper_L', 'Hyper_R', 'ISO_Level3_Shift',
    'Caps_Lock', 'Num_Lock', 'Scroll_Lock', 'Shift_Lock', 'Mode_switch',
    'ISO_Next_Group', 'ISO_Prev_Group', 'ISO_First_Group', 'ISO_Last_Group',
)
# 部分鍵盤／遠端環境按下這些鍵後不會送出 key-release
NO_RELEASE_KEYS = ('Print', 'Sys_Req', 'Pause', 'Break')
# 遠端桌面送出 Shift+按鍵時，可能暫時放開 Shift 再按回的目標按鍵
REMOTE_SHIFT_KEYS = (
    'Tab', 'Page_Up', 'Page_Down', 'Home', 'End', 'Insert',
    'KP_Prior', 'KP_Next', 'KP_Page_Up', 'KP_Page_Down', 'KP_Home', 'KP_End', 'KP_Insert',
)

SHIFT_TAP_MS = 1000
FAKE_SHIFT_GAP_MS = 25
FAKE_SHIFT_WAIT_MS = 40
TAP_CONFIRM_MS = 80   # 必須大於 FAKE_SHIFT_GAP_MS + FAKE_SHIFT_WAIT_MS（65 ms）


class ShiftKeyTracker(object):
    """追蹤單按 Shift 切換中／英與遠端桌面暫時放開 Shift 的還原邏輯。"""

    def __init__(self, schedule, cancel, on_toggle, on_replay, on_debug=None):
        """初始化狀態機並注入計時器與事件回呼。"""
        self._schedule = schedule
        self._cancel = cancel
        self._on_toggle = on_toggle
        self._on_replay = on_replay
        self._on_debug = on_debug
        self.shift_tap = None
        self.shift_up_time = None
        self.tap_pending = None
        self.keys_down = set()
        self.shifts_down = set()
        self.deferred = None

    def on_key_press(self, name, keycode, time_ms, shifted, other_mod,
                     widget, page, copy_event_fn, shift_toggle):
        """處理 key-press；回傳 True 表示此按鍵已暫緩等待遠端 Shift 按回。"""
        if name in SHIFT_KEYS:
            self.shifts_down.add(name)
            if self.deferred is not None:
                if ((time_ms - self.deferred['time']) & 0xffffffff) <= FAKE_SHIFT_WAIT_MS:
                    self._cancel_tap(quiet=False)
                    self._release_deferred(shifted=True)
                    self.shift_tap = None
                    return False
                self._release_deferred(shifted=False)
            elif self.tap_pending is not None and not shifted:
                self._confirm_tap()
            # Windows 遠端桌面按住 Shift 產生的自動重複事件會帶有 SHIFT_MASK（shifted=True），
            # 不可重設 shift_tap，否則長按取消或打完大寫停頓後會誤判成單按；
            # 同時按住兩顆 Shift 也不算單按
            if len(self.shifts_down) > 1:
                self.shift_tap = None
            elif not shifted:
                self.shift_tap = time_ms if not (other_mod or self.keys_down) else None
            return False

        self.shift_tap = None
        if name in MODIFIER_KEYS:
            return False

        if name not in NO_RELEASE_KEYS and not name.startswith('XF86'):
            self.keys_down.add(keycode)

        if (name in REMOTE_SHIFT_KEYS and self.deferred is None
                and not shifted
                and self.shift_up_time is not None
                and ((time_ms - self.shift_up_time) & 0xffffffff) <= FAKE_SHIFT_GAP_MS):
            timer = self._schedule(FAKE_SHIFT_WAIT_MS, lambda: self._release_deferred(False, True))
            self.deferred = {
                'widget': widget,
                'page': page,
                'event': copy_event_fn(),
                'timer': timer,
                'time': time_ms,
                'keycode': keycode,
                'name': name,
            }
            return True

        if self.deferred is not None:
            self._release_deferred(shifted=False)
        if self.tap_pending is not None:
            self._confirm_tap()
        return False

    def on_key_release(self, name, keycode, time_ms, page, shift_toggle):
        """處理 key-release；更新按鍵集合與單按 Shift 確認計時。"""
        if name not in SHIFT_KEYS:
            self.keys_down.discard(keycode)
            return
        self.shifts_down.discard(name)
        self.shift_up_time = time_ms
        if self.shift_tap is not None:
            elapsed = (time_ms - self.shift_tap) & 0xffffffff
            self.shift_tap = None
            if not self.shifts_down and shift_toggle and elapsed <= SHIFT_TAP_MS and not self.keys_down:
                self._cancel_tap(quiet=True)
                timer = self._schedule(TAP_CONFIRM_MS, lambda: self._confirm_tap(True))
                self.tap_pending = (page, timer)

    def _confirm_tap(self, from_timer=False):
        if from_timer and self.deferred is not None:
            # 仍有暫緩按鍵等待遠端 Shift 按回：先標記計時器已到期，待暫緩結束後再決定
            if self.tap_pending is not None:
                self.tap_pending = (self.tap_pending[0], None)
            return False
        pending, self.tap_pending = self.tap_pending, None
        if pending is not None:
            if not from_timer and pending[1] is not None:
                self._cancel(pending[1])
            self._on_toggle(pending[0])
        return False

    def _cancel_tap(self, quiet=False):
        pending, self.tap_pending = self.tap_pending, None
        if pending is not None:
            if pending[1] is not None:
                self._cancel(pending[1])
            if not quiet and self._on_debug:
                self._on_debug('遠端桌面自動放開的 Shift：不切換中／英')

    def _release_deferred(self, shifted, from_timer=False):
        deferred, self.deferred = self.deferred, None
        if deferred is None:
            return False
        if not from_timer and deferred['timer'] is not None:
            self._cancel(deferred['timer'])
        if not shifted and self.tap_pending is not None:
            self._confirm_tap()
        self._on_replay(deferred['widget'], deferred['page'], deferred['event'], shifted, deferred['name'])
        return False

    def _cancel_deferred(self):
        deferred, self.deferred = self.deferred, None
        if deferred is not None and deferred['timer'] is not None:
            self._cancel(deferred['timer'])

    def discard_keycode(self, keycode):
        """從按下集合移除指定硬體鍵碼（例如分頁關閉後的視窗層級釋放事件）。"""
        self.keys_down.discard(keycode)

    def on_mouse(self):
        """滑鼠捲動或點選時清除待測的單按 Shift（例如 Shift+選取）。"""
        self.shift_tap = None

    def cancel_for_widget(self, widget):
        """取消屬於指定元件的暫緩按鍵（例如彈出輸入框關閉時）。"""
        if self.deferred is not None and self.deferred['widget'] is widget:
            self._cancel_deferred()

    def cancel_for_page(self, page):
        """取消屬於指定分頁的暫緩按鍵與待確認單按 Shift。"""
        if self.deferred is not None and self.deferred['page'] is page:
            self._cancel_deferred()
        if self.tap_pending is not None and self.tap_pending[0] is page:
            self._cancel_tap(quiet=True)

    def reset(self):
        """清空所有狀態並取消計時器（視窗失焦或關閉時呼叫）。"""
        self.keys_down.clear()
        self.shifts_down.clear()
        self.shift_tap = None
        self.shift_up_time = None
        self._cancel_tap(quiet=True)
        self._cancel_deferred()
