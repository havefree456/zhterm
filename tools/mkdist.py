#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""產生發布用的 zip 壓縮檔（make dist 使用；只用 Python 標準函式庫，不需要 zip 指令）

用法：mkdist.py <輸出.zip> <壓縮檔內的資料夾名稱> <檔案或資料夾>...
"""

import os
import sys
import time
import zipfile


def iter_files(paths):
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d != '__pycache__')
                for name in sorted(files):
                    if not name.endswith('.pyc'):
                        yield os.path.join(root, name)
        elif os.path.isfile(p):
            yield p
        else:
            raise SystemExit('找不到檔案：' + p)


def main(argv):
    if len(argv) < 4:
        raise SystemExit(__doc__)
    output, top, paths = argv[1], argv[2], argv[3:]
    seen = set()
    count = 0
    # 固定時間戳，讓同樣的內容產生相同的壓縮檔
    stamp = time.localtime(int(os.environ.get('SOURCE_DATE_EPOCH', '1767225600')))[:6]
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
        for path in iter_files(paths):
            rel = os.path.normpath(path).replace(os.sep, '/')
            if rel in seen:
                continue
            seen.add(rel)
            info = zipfile.ZipInfo(top + '/' + rel, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100644 & 0xFFFF) << 16   # 一般檔案 rw-r--r--
            with open(path, 'rb') as f:
                zf.writestr(info, f.read())
            count += 1
    print('已產生 %s（%d 個檔案）' % (output, count))


if __name__ == '__main__':
    main(sys.argv)
