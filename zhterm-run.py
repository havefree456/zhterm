#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zhterm 啟動程式（安裝後由 bin/zhterm 呼叫；開發時可直接執行）"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from zhterm.app import main  # noqa: E402

sys.exit(main())
