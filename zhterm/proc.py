# -*- coding: utf-8 -*-
"""終端機分頁的程序偵測與終止（不依賴 GTK，相容 Python 3.6）"""

import io
import os
import signal

DEAD_STATES = ('Z', 'X')


def parse_proc_stat(text):
    """解析 Linux /proc/<pid>/stat，回傳 (pid, comm, state, ppid, pgrp, session) 或 None。"""
    if not text:
        return None
    lpar = text.find('(')
    rpar = text.rfind(')')
    if lpar <= 0 or rpar <= lpar:
        return None
    try:
        pid = int(text[:lpar].strip())
    except ValueError:
        return None
    comm = text[lpar + 1:rpar]
    rest = text[rpar + 1:].split()
    if len(rest) < 4:
        return None
    state = rest[0]
    try:
        ppid = int(rest[1])
        pgrp = int(rest[2])
        session = int(rest[3])
    except ValueError:
        return None
    return (pid, comm, state, ppid, pgrp, session)


def _read_proc_stat(pid, proc_root='/proc'):
    path = os.path.join(proc_root, str(pid), 'stat')
    try:
        with io.open(path, encoding='utf-8', errors='replace') as f:
            return parse_proc_stat(f.read())
    except (IOError, OSError):
        return None


def _read_comm(pid, proc_root='/proc'):
    path = os.path.join(proc_root, str(pid), 'comm')
    try:
        with io.open(path, encoding='utf-8', errors='replace') as f:
            return f.read().strip()
    except (IOError, OSError):
        return ''


def session_processes(session_id, proc_root='/proc'):
    """列出屬於指定 session 的所有存活程序（排除 zombie 與 dead）。

    回傳 [(pid, comm, state, ppid, pgrp, session), ...]。
    """
    if not session_id or session_id <= 0:
        return []
    try:
        names = os.listdir(proc_root)
    except OSError:
        return []
    out = []
    for name in names:
        if not name.isdigit():
            continue
        info = _read_proc_stat(name, proc_root)
        if info is not None and info[5] == session_id and info[2] not in DEAD_STATES:
            out.append(info)
    return out


def find_running_program(leader_pid, fg_pgrp=None, is_command=False, proc_root='/proc'):
    """判斷分頁內是否仍有程式在執行；有則回傳程式名稱，否則回傳 None。

    涵蓋三種情況：
      1. 前景程序群組不同於 leader_pid（例如在 shell 中執行 vim、sleep）。
      2. 同一個 session 內仍有其他存活子程序（例如 Ctrl+Z 暫停或背景工作 cmd &）。
      3. 以 -e/--command 直接啟動的程式仍在執行（is_command=True）。
    """
    if not leader_pid or leader_pid <= 0:
        return None
    procs = session_processes(leader_pid, proc_root)

    # 情況 1：前景程序群組不同於 leader
    if fg_pgrp and fg_pgrp > 0 and fg_pgrp != leader_pid:
        for p in procs:
            if p[0] == fg_pgrp:
                return p[1] or '程式'
        for p in procs:
            if p[4] == fg_pgrp:
                return p[1] or '程式'
        comm = _read_comm(fg_pgrp, proc_root)
        return comm or '程式'

    # 情況 2：同 session 內存在其他存活程序（暫停工作或背景工作）
    others = [p for p in procs if p[0] != leader_pid]
    if others:
        others.sort(key=lambda p: (p[4] == leader_pid, p[0]))
        return others[0][1] or '程式'

    # 情況 3：以 -e 啟動的程式本身仍在執行
    if is_command:
        for p in procs:
            if p[0] == leader_pid:
                return p[1] or '程式'
        leader = _read_proc_stat(leader_pid, proc_root)
        if leader is not None and leader[2] not in DEAD_STATES:
            return leader[1] or '程式'

    return None


def _send_signal(fn, target, sig):
    try:
        fn(target, sig)
        return True
    except OSError:
        return False


def terminate_session(leader_pid, fg_pgrp=None, proc_root='/proc',
                      killpg_fn=None, kill_fn=None, self_pid=None, self_pgrp=None):
    """對分頁 session 內的程序群組送出 SIGHUP 與 SIGCONT（排除 zhterm 本身）。

    先通知非 leader 的程序群組（前景／背景／暫停工作），最後再通知 leader 群組。
    回傳實際嘗試通知的 pgrp 清單。
    """
    if killpg_fn is None:
        killpg_fn = getattr(os, 'killpg', None)
    if kill_fn is None:
        kill_fn = os.kill
    if self_pid is None:
        self_pid = os.getpid()
    if self_pgrp is None:
        getpgrp = getattr(os, 'getpgrp', None)
        self_pgrp = getpgrp() if getpgrp is not None else None

    sighup = getattr(signal, 'SIGHUP', 1)
    sigcont = getattr(signal, 'SIGCONT', 18)

    procs = session_processes(leader_pid, proc_root) if (leader_pid and leader_pid > 0) else []

    targets = []
    seen = set()

    def add_pgrp(pg):
        if pg and pg > 0 and pg != self_pid and pg != self_pgrp and pg not in seen:
            seen.add(pg)
            targets.append(pg)

    if fg_pgrp and fg_pgrp != leader_pid:
        add_pgrp(fg_pgrp)
    for p in procs:
        if p[4] != leader_pid:
            add_pgrp(p[4])
    if leader_pid:
        add_pgrp(leader_pid)
    for p in procs:
        if p[0] == leader_pid:
            add_pgrp(p[4])

    notified = []
    for pg in targets:
        sent_pg = False
        if killpg_fn is not None:
            sent_pg = _send_signal(killpg_fn, pg, sighup)
            _send_signal(killpg_fn, pg, sigcont)
        if not sent_pg:
            pids = [p[0] for p in procs if p[4] == pg]
            if pg == leader_pid and leader_pid not in pids:
                pids.append(leader_pid)
            for pid in pids:
                if pid and pid > 0 and pid != self_pid:
                    _send_signal(kill_fn, pid, sighup)
                    _send_signal(kill_fn, pid, sigcont)
        notified.append(pg)
    return notified
