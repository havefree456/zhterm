# -*- coding: utf-8 -*-
"""輸入法引擎單元測試：python3 -m unittest discover -s tests"""

import io
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from zhterm.ime import Engine, UserModel, default_options  # noqa: E402
from zhterm.ime.dictionary import walk  # noqa: E402
from zhterm.ime.zhuyin import LAYOUT, TONES  # noqa: E402

ENGINE = Engine(os.path.join(ROOT, 'data'))


def make(scheme_id, user=None):
    return ENGINE.create(scheme_id, user or UserModel(), default_options())


def type_keys(scheme, keys):
    """模擬按鍵：一般字元直接輸入，{Name} 代表特殊鍵"""
    out = ''
    for m in re.finditer(r'\{(\w+)\}|(.)', keys, re.S):
        if m.group(1):
            r = scheme.handle(('key', m.group(1)))
        else:
            r = scheme.handle(('char', m.group(2), out[-1:] if out else ''))
        if r.get('commit'):
            out += r['commit']
        if r.get('passthrough'):
            out += '<%s>' % m.group(1)
    return out


REVERSE = {}
for k, v in LAYOUT.items():
    REVERSE[v] = k
for k, v in TONES.items():
    REVERSE[v] = k


def keys_for(reading):
    has_tone = reading[-1] in 'ˊˇˋ˙'
    return ''.join(REVERSE[c] for c in reading) + ('' if has_tone else ' ')


class ZhuyinTest(unittest.TestCase):
    def test_all_single_syllables_typeable(self):
        s = make('zhuyin')
        count = 0
        for key in list(ENGINE.bopomofo.keys()):
            if '-' in key or not ('ㄅ' <= key[0] <= 'ㄩ') or any(c not in REVERSE for c in key):
                continue
            s.reset()
            type_keys(s, keys_for(key))
            self.assertEqual(s.syllables, [key], key)
            count += 1
        self.assertGreater(count, 1300)

    def test_mcbopomofo_asserts(self):
        s = make('zhuyin')
        path = os.path.join(ROOT, 'tests', 'fixtures', 'asserts.txt')
        with io.open(path, encoding='utf-8') as f:
            lines = [l.rstrip('\n') for l in f if l.strip()]
        self.assertTrue(lines)
        failures = []
        for line in lines:
            readings, expected = line.split('\t')
            s.reset()
            s.syllables = readings.split('-')
            s.cursor = len(s.syllables)
            got = '-'.join(t for (_a, _b, t) in s._walk())
            if got != expected:
                failures.append('%s: 預期 %s，得到 %s' % (readings, expected, got))
        self.assertEqual(failures, [])

    def test_sentences(self):
        s = make('zhuyin')
        self.assertEqual(type_keys(s, '5j/ jp6{Enter}'), '中文')
        self.assertEqual(type_keys(s, 'su3cl3{Enter}'), '你好')
        self.assertEqual(type_keys(s, 'rup wu0 wu0 fu4cp3cl3{Enter}'), '今天天氣很好')

    def test_candidates(self):
        s = make('zhuyin')
        type_keys(s, '5j/ ')
        self.assertEqual(s.view()['preedit'], '中')
        type_keys(s, ' ')
        v = s.view()
        self.assertIsNotNone(v['candidates'])
        self.assertEqual(v['candidates']['items'][0], '中')
        second = v['candidates']['items'][1]
        self.assertEqual(type_keys(s, '2{Enter}'), second)

    def test_backspace_escape_punct(self):
        s = make('zhuyin')
        type_keys(s, '5j/')
        self.assertEqual(s.view()['preedit'], 'ㄓㄨㄥ')
        type_keys(s, '{Backspace}')
        self.assertEqual(s.view()['preedit'], 'ㄓㄨ')
        type_keys(s, '{Escape}')
        self.assertFalse(s.is_composing())
        self.assertEqual(type_keys(s, 'su3cl3<'), '你好，')
        self.assertEqual(type_keys(s, '{Backspace}'), '<Backspace>')
        self.assertEqual(type_keys(s, 'A'), 'A')

    def test_cursor_edit(self):
        s = make('zhuyin')
        type_keys(s, '5j/ jp6{Left}')
        self.assertEqual(s.cursor, 1)
        self.assertEqual(s.view()['caret'], 1)
        type_keys(s, '{Backspace}')
        self.assertEqual(s.syllables, ['ㄨㄣˊ'])
        self.assertEqual(type_keys(s, '{Enter}'), '文')

    def test_learning(self):
        user = UserModel()
        s = make('zhuyin', user)
        type_keys(s, '5j/  ')
        third = s.view()['candidates']['items'][2]
        type_keys(s, '3{Enter}')
        type_keys(s, '5j/ ')
        self.assertEqual(s.view()['preedit'], third)


class PinyinTest(unittest.TestCase):
    def test_basic(self):
        s = make('pinyin')
        self.assertEqual(type_keys(s, 'nihao '), '你好')
        self.assertEqual(type_keys(s, 'zhongguoren '), '中國人')
        self.assertEqual(type_keys(s, 'jintiantianqihenhao '), '今天天氣很好')
        self.assertEqual(type_keys(s, 'woxiangyaoyigezhongwenshurufa '), '我想要一個中文輸入法')
        type_keys(s, "xi'an")
        self.assertEqual([x.text for x in s.segs], ['xi', 'an'])
        self.assertIn('西安', s.view()['candidates']['items'])
        type_keys(s, '{Escape}xian')
        self.assertEqual([x.text for x in s.segs], ['xian'])
        type_keys(s, '{Escape}')

    def test_partial_select_enter_punct(self):
        s = make('pinyin')
        type_keys(s, 'zhongwen')
        self.assertEqual(s.view()['candidates']['items'][0], '中文')
        self.assertEqual(type_keys(s, '{Enter}'), 'zhongwen')
        type_keys(s, 'zhongwen')
        idx = [i for i, it in enumerate(s.cand.items) if it['count'] == 1 and it['text'] == '中'][0]
        s.cand.index = idx
        type_keys(s, ' ')
        self.assertEqual(s.view()['preedit'], '中wen')
        self.assertEqual(type_keys(s, '{Backspace}{Backspace}{Backspace}'), '')
        self.assertEqual(s.view()['preedit'], 'zhong')
        type_keys(s, '{Escape}')
        self.assertEqual(type_keys(s, 'nihao,'), '你好，')
        self.assertEqual(type_keys(s, '3.14'), '3.14')

    def test_abbreviation_and_v(self):
        s = make('pinyin')
        type_keys(s, 'zgr')
        self.assertTrue(any(i['text'] == '中國人' and i['count'] == 3 for i in s.cand.items))
        type_keys(s, '{Escape}')
        self.assertEqual(type_keys(s, 'lvse '), '綠色')


class CangjieTest(unittest.TestCase):
    def test_basic(self):
        s = make('cangjie')
        self.assertEqual(type_keys(s, 'hqi '), '我')
        self.assertEqual(type_keys(s, 'l '), '中')
        self.assertEqual(type_keys(s, 'o '), '人')
        type_keys(s, 'hqi')
        self.assertEqual(s.view()['preedit'], '竹手戈')
        type_keys(s, '{Escape}a*r')
        self.assertTrue(s.view()['candidates']['items'])
        type_keys(s, '{Escape}')
        self.assertEqual(type_keys(s, 'hqi,'), '我，')


class PunctuationTest(unittest.TestCase):
    def test_shift_punct_all_schemes(self):
        for sid in ('zhuyin', 'pinyin', 'cangjie'):
            s = make(sid)
            self.assertEqual(type_keys(s, '?'), '？', sid)
            self.assertEqual(type_keys(s, ':'), '：', sid)
            self.assertEqual(type_keys(s, '!'), '！', sid)
        self.assertEqual(type_keys(make('zhuyin'), '5j/ ?'), '中？')
        self.assertEqual(type_keys(make('pinyin'), 'nihao!'), '你好！')
        self.assertEqual(type_keys(make('cangjie'), 'hqi:'), '我：')


class ConfigTest(unittest.TestCase):
    def test_defaults_and_custom(self):
        import tempfile
        from zhterm.config import Config, UserDictStore
        d = tempfile.mkdtemp()
        cfg = Config(os.path.join(d, 'none.conf'))
        self.assertEqual(cfg.cycle_order, ['zhuyin', 'pinyin', 'cangjie', 'off'])
        self.assertEqual(cfg.background, '#1e1e1e')
        self.assertEqual(cfg.startup_mode, 'off')
        path = os.path.join(d, 'zhterm.conf')
        with io.open(path, 'w', encoding='utf-8') as f:
            f.write(u'# 註解\n[terminal]\nbackground = #000000\nfont = Noto Sans Mono CJK TC 14\n'
                    u'[ime]\ncycle_order = zhuyin, off\nstartup_mode = pinyin\ncandidates_per_page = 99\n'
                    u'numpad_digits = false\n')
        cfg = Config(path)
        self.assertEqual(cfg.background, '#000000')
        self.assertEqual(cfg.font, 'Noto Sans Mono CJK TC 14')
        self.assertEqual(cfg.cycle_order, ['zhuyin', 'off'])
        self.assertEqual(cfg.startup_mode, 'pinyin')
        self.assertEqual(cfg.page_size, 9)
        self.assertFalse(cfg.numpad_digits)
        store = UserDictStore(os.path.join(d, 'sub', 'userdict.json'))
        self.assertEqual(store.load(), {})
        store.save({'zhuyin:ㄓㄨㄥ': ['終']})
        self.assertEqual(store.load(), {'zhuyin:ㄓㄨㄥ': ['終']})


class WalkTest(unittest.TestCase):
    def test_walk_fallback(self):
        segs = walk(3, lambda i, j: ('x', -1.0) if j - i == 1 else None, 8)
        self.assertEqual(len(segs), 3)


if __name__ == '__main__':
    unittest.main()
