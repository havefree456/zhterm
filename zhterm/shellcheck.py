# -*- coding: utf-8 -*-
"""檢查 csh／tcsh 的設定檔是否把語系設成非 UTF-8。

tcsh 在 UTF-8 環境啟動後，若設定檔中用 setenv LANG C 或 setenv LC_ALL C 切換語系，
之後輸入的中文會變成亂碼（MATE Terminal、GNOME Terminal 也一樣，是 tcsh 本身的行為）。
在 setenv LANG C 後面加上 setenv LC_CTYPE en_US.UTF-8 即可（LC_CTYPE 只影響文字編碼）。
"""

import io
import os
import re

ENV_CMD = re.compile(
    r'^[ \t]*(setenv|unsetenv)[ \t]+(LANG|LC_ALL|LC_CTYPE)(?:[ \t]+["\']?([^\s"\'#;]+))?',
    re.M,
)
FIX = 'setenv LC_CTYPE en_US.UTF-8'


def _is_utf8(value):
    v = value.lower()
    return 'utf-8' in v or 'utf8' in v


def _rc_files(home):
    """tcsh 讀取 ~/.tcshrc（沒有時讀 ~/.cshrc），登入 shell 另外讀 ~/.login"""
    tcshrc = os.path.join(home, '.tcshrc')
    first = tcshrc if os.path.exists(tcshrc) else os.path.join(home, '.cshrc')
    return [first, os.path.join(home, '.login')]


def csh_locale_problem(shell, home=None, environ=None):
    """shell 是 csh／tcsh，且最後生效的文字編碼語系不是 UTF-8 時，回傳提醒文字；沒有問題回傳 None。

    依序套用：啟動 zhterm 時的環境變數 → 設定檔中的 setenv（後面的蓋過前面的）。
    文字編碼由 LC_ALL、LC_CTYPE、LANG 依序決定（都沒有時為 C）。
    """
    if os.path.basename(shell or '') not in ('csh', 'tcsh'):
        return None
    home = home or os.path.expanduser('~')
    environ = os.environ if environ is None else environ
    found = {}
    for key in ('LANG', 'LC_ALL', 'LC_CTYPE'):
        if environ.get(key):
            found[key] = (environ[key], '目前的環境變數')
    for path in _rc_files(home):
        try:
            with io.open(path, encoding='utf-8', errors='replace') as f:
                text = f.read()
        except (IOError, OSError):
            continue
        for m in ENV_CMD.finditer(text):
            cmd, var, val = m.group(1), m.group(2), m.group(3)
            if cmd == 'unsetenv' or not val:
                found.pop(var, None)
            else:
                found[var] = (val, '~/' + os.path.basename(path) + ' ')
    rc_name = '~/.tcshrc' if os.path.exists(os.path.join(home, '.tcshrc')) else '~/.cshrc'
    for key in ('LC_ALL', 'LC_CTYPE', 'LANG'):
        if key in found:
            value, where = found[key]
            break
    else:
        return '提醒：沒有設定語系（LANG），tcsh 打中文會變成亂碼。請在 %s 加上「%s」' % (rc_name, FIX)
    if _is_utf8(value):
        return None
    if key == 'LC_ALL':
        return ('提醒：%s中的 LC_ALL=%s 會讓 tcsh 打中文變成亂碼。'
                '建議改成「setenv LANG %s」，並在後面加上「%s」' % (where, value, value, FIX))
    return ('提醒：%s把語系設成 %s，tcsh 打中文會變成亂碼。請在 %s 的語系設定後面加上「%s」'
            % (where, value, rc_name, FIX))
