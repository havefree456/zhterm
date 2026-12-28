# -*- coding: utf-8 -*-
"""分頁程序偵測與終止（zhterm/proc.py）單元測試"""

import io
import os
import py_compile
import signal
import tempfile
import unittest

from zhterm.proc import (
    find_running_program,
    parse_proc_stat,
    session_processes,
    terminate_session,
)

SIGHUP = getattr(signal, 'SIGHUP', 1)
SIGCONT = getattr(signal, 'SIGCONT', 18)


def _write_proc(root, pid, comm, state, ppid, pgrp, session):
    d = os.path.join(root, str(pid))
    os.makedirs(d, exist_ok=True)
    stat = '%d (%s) %s %d %d %d 0 -1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n' % (
        pid, comm, state, ppid, pgrp, session,
    )
    with io.open(os.path.join(d, 'stat'), 'w', encoding='utf-8') as f:
        f.write(stat)
    with io.open(os.path.join(d, 'comm'), 'w', encoding='utf-8') as f:
        f.write(comm + '\n')


class ProcTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def test_parse_proc_stat(self):
        line = '1234 (bash) S 100 1234 1234 34816 1234 0\n'
        self.assertEqual(parse_proc_stat(line), (1234, 'bash', 'S', 100, 1234, 1234))

        # 含空白與巢狀括號的程序名
        weird = '5678 (my (app) v2) T 1234 5678 1234 34816 1234 0\n'
        self.assertEqual(parse_proc_stat(weird), (5678, 'my (app) v2', 'T', 1234, 5678, 1234))

        # 損壞或欄位不足
        self.assertIsNone(parse_proc_stat(''))
        self.assertIsNone(parse_proc_stat('not_a_pid (x) S 1 1 1'))
        self.assertIsNone(parse_proc_stat('10 (x) S 1'))
        self.assertIsNone(parse_proc_stat('10 x S 1 1 1'))

    def test_session_processes_filters_dead_and_other_sessions(self):
        _write_proc(self.root, 1000, 'bash', 'S', 1, 1000, 1000)
        _write_proc(self.root, 1001, 'vim', 'S', 1000, 1001, 1000)
        _write_proc(self.root, 1002, 'zombie', 'Z', 1000, 1002, 1000)
        _write_proc(self.root, 1003, 'dead', 'X', 1000, 1003, 1000)
        _write_proc(self.root, 2000, 'daemon', 'S', 1, 2000, 2000)
        # 非數字目錄／檔案應被忽略
        os.makedirs(os.path.join(self.root, 'self'), exist_ok=True)
        with io.open(os.path.join(self.root, 'uptime'), 'w', encoding='utf-8') as f:
            f.write('123.45 678.90\n')

        procs = session_processes(1000, proc_root=self.root)
        self.assertEqual(sorted(p[0] for p in procs), [1000, 1001])

        self.assertEqual(session_processes(0, proc_root=self.root), [])
        self.assertEqual(session_processes(None, proc_root=self.root), [])
        self.assertEqual(session_processes(1000, proc_root=os.path.join(self.root, 'missing')), [])

    def test_find_running_program(self):
        # 閒置 shell -> None
        _write_proc(self.root, 1000, 'bash', 'S', 1, 1000, 1000)
        self.assertIsNone(find_running_program(1000, fg_pgrp=1000, is_command=False, proc_root=self.root))
        self.assertIsNone(find_running_program(1000, fg_pgrp=None, is_command=False, proc_root=self.root))

        # zhterm -e vim (is_command=True, fg_pgrp == leader_pid)
        self.assertEqual(find_running_program(1000, fg_pgrp=1000, is_command=True, proc_root=self.root), 'bash')

        # 前景程式 (fg_pgrp != leader_pid)
        _write_proc(self.root, 1010, 'vim', 'S', 1000, 1010, 1000)
        self.assertEqual(find_running_program(1000, fg_pgrp=1010, proc_root=self.root), 'vim')

        # 前景 pipeline 且 pgrp leader 已結束，但同群組成員仍存活
        _write_proc(self.root, 1021, 'grep', 'S', 1000, 1020, 1000)
        self.assertEqual(find_running_program(1000, fg_pgrp=1020, proc_root=self.root), 'grep')

    def test_find_running_program_suspended_background_and_setsid(self):
        _write_proc(self.root, 1000, 'bash', 'S', 1, 1000, 1000)
        # setsid daemon 不屬於同一個 session，不應觸發關閉確認
        _write_proc(self.root, 3000, 'daemon', 'S', 1, 3000, 3000)
        self.assertIsNone(find_running_program(1000, fg_pgrp=1000, proc_root=self.root))

        # Ctrl+Z 暫停工作 (state='T', fg_pgrp 回到 shell)
        _write_proc(self.root, 1050, 'sleep', 'T', 1000, 1050, 1000)
        self.assertEqual(find_running_program(1000, fg_pgrp=1000, proc_root=self.root), 'sleep')
        self.assertEqual(find_running_program(1000, fg_pgrp=None, proc_root=self.root), 'sleep')

        # 背景工作 (cmd &)
        root2 = tempfile.mkdtemp()
        try:
            _write_proc(root2, 2000, 'bash', 'S', 1, 2000, 2000)
            _write_proc(root2, 2010, 'make', 'S', 2000, 2010, 2000)
            self.assertEqual(find_running_program(2000, fg_pgrp=2000, proc_root=root2), 'make')
        finally:
            import shutil
            shutil.rmtree(root2, ignore_errors=True)

        # is_command=True 但已成 zombie -> None
        root3 = tempfile.mkdtemp()
        try:
            _write_proc(root3, 4000, 'top', 'Z', 1, 4000, 4000)
            self.assertIsNone(find_running_program(4000, fg_pgrp=4000, is_command=True, proc_root=root3))
        finally:
            import shutil
            shutil.rmtree(root3, ignore_errors=True)

    def test_terminate_session_order_and_safety(self):
        _write_proc(self.root, 1000, 'bash', 'S', 1, 1000, 1000)
        _write_proc(self.root, 1010, 'vim', 'S', 1000, 1010, 1000)
        _write_proc(self.root, 1020, 'sleep', 'T', 1000, 1020, 1000)
        _write_proc(self.root, 1030, 'zombie', 'Z', 1000, 1030, 1000)
        _write_proc(self.root, 2000, 'setsid_daemon', 'S', 1, 2000, 2000)

        calls = []

        def fake_killpg(pg, sig):
            calls.append(('pg', pg, sig))

        def fake_kill(pid, sig):
            calls.append(('pid', pid, sig))

        notified = terminate_session(
            1000,
            fg_pgrp=1010,
            proc_root=self.root,
            killpg_fn=fake_killpg,
            kill_fn=fake_kill,
            self_pid=9999,
            self_pgrp=9998,
        )
        # 非 leader pgrp 在前，leader pgrp 在最後；不含 zombie (1030) 與 setsid (2000)
        self.assertEqual(notified[0], 1010)
        self.assertEqual(notified[-1], 1000)
        self.assertEqual(set(notified), {1000, 1010, 1020})
        self.assertEqual(
            calls,
            [
                ('pg', 1010, SIGHUP), ('pg', 1010, SIGCONT),
                ('pg', 1020, SIGHUP), ('pg', 1020, SIGCONT),
                ('pg', 1000, SIGHUP), ('pg', 1000, SIGCONT),
            ],
        )

        # 安全防護：絕不對 self_pid / self_pgrp / <= 0 發送訊號
        calls.clear()
        notified_self = terminate_session(
            9999,
            fg_pgrp=9998,
            proc_root=self.root,
            killpg_fn=fake_killpg,
            kill_fn=fake_kill,
            self_pid=9999,
            self_pgrp=9998,
        )
        self.assertEqual(notified_self, [])
        self.assertEqual(calls, [])

    def test_terminate_session_fallback_and_missing_proc(self):
        _write_proc(self.root, 1000, 'bash', 'S', 1, 1000, 1000)
        _write_proc(self.root, 1010, 'sleep', 'T', 1000, 1010, 1000)
        _write_proc(self.root, 1011, 'cat', 'T', 1010, 1010, 1000)

        calls = []

        def failing_killpg(pg, sig):
            if pg == 1010 and sig == SIGHUP:
                raise OSError('mock failure')
            calls.append(('pg', pg, sig))

        def fake_kill(pid, sig):
            calls.append(('pid', pid, sig))

        notified = terminate_session(
            1000,
            fg_pgrp=1010,
            proc_root=self.root,
            killpg_fn=failing_killpg,
            kill_fn=fake_kill,
            self_pid=9999,
            self_pgrp=9998,
        )
        self.assertEqual(notified, [1010, 1000])
        self.assertIn(('pid', 1010, SIGHUP), calls)
        self.assertIn(('pid', 1011, SIGHUP), calls)
        self.assertIn(('pg', 1000, SIGHUP), calls)
        self.assertIn(('pg', 1000, SIGCONT), calls)

        # /proc 不存在時仍應通知 fg_pgrp 與 leader_pid
        calls.clear()
        notified_missing = terminate_session(
            1000,
            fg_pgrp=1010,
            proc_root=os.path.join(self.root, 'no_proc'),
            killpg_fn=lambda pg, sig: calls.append(('pg', pg, sig)),
            kill_fn=fake_kill,
            self_pid=9999,
            self_pgrp=9998,
        )
        self.assertEqual(notified_missing, [1010, 1000])
        self.assertEqual(
            calls,
            [
                ('pg', 1010, SIGHUP), ('pg', 1010, SIGCONT),
                ('pg', 1000, SIGHUP), ('pg', 1000, SIGCONT),
            ],
        )

    def test_app_compiles(self):
        app_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'zhterm', 'app.py')
        py_compile.compile(app_path, doraise=True)


if __name__ == '__main__':
    unittest.main()
