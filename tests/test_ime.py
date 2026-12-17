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
        self.assertEqual(type_keys(s, 'su3cl3<{Enter}'), '你好<')   # 不按 Ctrl 的符號為半形，依序放進組字區
        self.assertEqual(type_keys(s, '{Backspace}'), '<Backspace>')
        self.assertEqual(type_keys(s, 'A'), '')   # 大寫字母也當成注音鍵（ㄇ），不輸出英文
        type_keys(s, '{Escape}')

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


class MicrosoftBehaviourTest(unittest.TestCase):
    """比照微軟注音的操作"""

    def test_escape_clears_everything(self):
        s = make('zhuyin')
        type_keys(s, '5j/ jp6su')
        self.assertTrue(s.is_composing())
        type_keys(s, '{Escape}')
        self.assertFalse(s.is_composing())

    def test_candidate_window_keys(self):
        s = make('zhuyin')
        type_keys(s, '5j/ {Down}')
        v = s.view()['candidates']
        self.assertEqual(v['highlight'], 0)
        type_keys(s, '{Down}{Down}')
        self.assertEqual(s.view()['candidates']['highlight'], 2)
        type_keys(s, '{Up}')
        self.assertEqual(s.view()['candidates']['highlight'], 1)
        second = v['items'][1]
        type_keys(s, '{Enter}')
        self.assertIsNone(s.view()['candidates'])
        self.assertEqual(type_keys(s, '{Enter}'), second)

    def test_space_pages_and_last_candidate_is_reading(self):
        s = make('zhuyin')
        type_keys(s, '5j/  ')
        self.assertEqual(s.view()['candidates']['page'], 0)
        type_keys(s, ' ')
        self.assertEqual(s.view()['candidates']['page'], 1)
        self.assertEqual(s.cand.items[-1]['text'], 'ㄓㄨㄥ')
        s.cand.index = len(s.cand.items) - 1
        self.assertEqual(type_keys(s, '{Enter}{Enter}'), 'ㄓㄨㄥ')

    def test_up_cycles_without_window(self):
        s = make('zhuyin')
        type_keys(s, '5j/ ')
        items = [i['text'] for i in s._candidate_items()]
        type_keys(s, '{Up}')
        self.assertIsNone(s.view()['candidates'])
        self.assertEqual(s.view()['preedit'], items[1])
        type_keys(s, '{Up}')
        self.assertEqual(s.view()['preedit'], items[2])
        self.assertEqual(type_keys(s, '{Enter}'), items[2])
        # 送出後才學習最後選定的字
        type_keys(s, '5j/ ')
        self.assertEqual(s.view()['preedit'], items[2])
        type_keys(s, '{Escape}')

    def test_candidates_follow_cursor_and_cursor_advances(self):
        s = make('zhuyin')
        type_keys(s, '5j/ jp6{Home}{Down}')
        items = s.cand.items
        self.assertEqual((items[0]['start'], items[0]['end']), (0, 2))
        self.assertEqual(items[0]['text'], '中文')
        idx = [i for i, it in enumerate(items) if it['text'] == '終' and it['end'] == 1][0]
        s.cand.index = idx
        type_keys(s, '{Enter}')
        self.assertEqual(s.cursor, 1)
        self.assertEqual(s.view()['preedit'], '終文')

    def test_tab_expands_table(self):
        s = make('zhuyin')
        type_keys(s, '5j/ {Down}{Tab}')
        v = s.view()['candidates']
        self.assertTrue(v['expanded'])
        self.assertGreater(len(v['rows']), 1)
        type_keys(s, '{Down}')
        self.assertEqual(s.cand.index, s.cand.page_size)

    def test_associated_phrases(self):
        opts = default_options()
        opts['associated'] = True
        s = ENGINE.create('zhuyin', UserModel(), opts)
        type_keys(s, 'cl3{Down}')
        idx = [i for i, it in enumerate(s.cand.items) if it['text'] == '好'][0]
        s.cand.index = idx
        type_keys(s, '{Enter}')
        v = s.view()['candidates']
        self.assertEqual(v['kind'], 'assoc')
        first = s.assoc.items[0]
        type_keys(s, '!')   # Shift+1
        self.assertIsNone(s.view()['candidates'])
        self.assertEqual(s.view()['preedit'], first['phrase'])
        self.assertEqual(type_keys(s, '{Enter}'), first['phrase'])

    def test_associated_off_by_default(self):
        s = make('zhuyin')
        type_keys(s, 'cl3{Down}{Enter}')
        self.assertIsNone(s.view()['candidates'])

    def test_special_input(self):
        from zhterm.ime.special import SpecialInput
        sp = SpecialInput()

        def run(keys):
            sp.start()
            out = ''
            for m in re.finditer(r'\{(\w+)\}|(.)', keys, re.S):
                r = sp.handle(('key', m.group(1)) if m.group(1) else ('char', m.group(2)))
                out += r.get('commit', '')
                if r.get('bell'):
                    out += '<bell>'
            return out, sp.active

        self.assertEqual(run(','), ('，', False))
        self.assertEqual(run('?'), ('？', False))
        self.assertEqual(run('U4e00 '), ('一', False))
        self.assertEqual(run('u1F600 '), ('😀', False))
        self.assertEqual(run('BA440'), ('一', False))
        self.assertEqual(run('ba44'), ('', True))
        sp.cancel()
        self.assertEqual(run('U4e01{Backspace}0{Enter}'), ('一', False))
        self.assertEqual(run('{Escape}'), ('', False))

    def test_full_width_and_ctrl_symbols(self):
        from zhterm.ime.punctuation import full_width_text, ctrl_symbol
        self.assertEqual(full_width_text('ab 1!'), 'ａｂ　１！')
        self.assertEqual(ctrl_symbol(','), '，')
        self.assertEqual(ctrl_symbol('.'), '。')
        self.assertEqual(ctrl_symbol("'"), '、')
        self.assertEqual(ctrl_symbol(';'), '；')
        self.assertEqual(ctrl_symbol('?'), '？')
        self.assertEqual(ctrl_symbol(':'), '：')
        self.assertEqual(ctrl_symbol('!'), '！')
        # 微軟注音實測：Ctrl+[ ] → 【】、Ctrl+Shift+[ ] → ｛｝；另加 ～（）《》
        for ch, sym in zip('[]{}~()<>', '【】｛｝～（）《》'):
            self.assertEqual(ctrl_symbol(ch), sym, ch)
        # 微軟注音不處理的 Ctrl 組合（Ctrl+\ Ctrl+/ Ctrl+_ 等）交給程式
        for ch in '\\|/_@^`=+-"a1':
            self.assertIsNone(ctrl_symbol(ch), ch)


class PinyinTest(unittest.TestCase):
    def test_basic(self):
        s = make('pinyin')
        # 空白鍵選字後留在組字區，Enter 才送出
        self.assertEqual(type_keys(s, 'nihao '), '')
        self.assertEqual(s.view()['preedit'], '你好')
        self.assertEqual(type_keys(s, '{Enter}'), '你好')
        self.assertEqual(type_keys(s, 'zhongguoren {Enter}'), '中國人')
        self.assertEqual(type_keys(s, 'jintiantianqihenhao {Enter}'), '今天天氣很好')
        self.assertEqual(type_keys(s, 'woxiangyaoyigezhongwenshurufa {Enter}'), '我想要一個中文輸入法')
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
        self.assertEqual(type_keys(s, '{Enter}'), '中文')
        type_keys(s, 'zhongwen')
        idx = [i for i, it in enumerate(s.cand.items) if it['count'] == 1 and it['text'] == '中'][0]
        s.cand.index = idx
        type_keys(s, ' ')
        self.assertEqual(s.view()['preedit'], '中wen')
        self.assertEqual(type_keys(s, '{Backspace}{Backspace}{Backspace}'), '')
        self.assertEqual(s.view()['preedit'], '中')
        type_keys(s, '{Backspace}')
        self.assertEqual(s.view()['preedit'], 'zhong')   # 選好的字還原成拼音
        type_keys(s, '{Escape}')
        self.assertEqual(type_keys(s, 'nihao,{Enter}'), '你好,')
        self.assertEqual(type_keys(s, '3.14'), '3.14')    # 組字區空的：直接輸出

    def test_abbreviation_and_v(self):
        s = make('pinyin')
        type_keys(s, 'zgr')
        self.assertTrue(any(i['text'] == '中國人' and i['count'] == 3 for i in s.cand.items))
        type_keys(s, '{Escape}')
        self.assertEqual(type_keys(s, 'lvse {Enter}'), '綠色')


class CangjieTest(unittest.TestCase):
    def test_basic(self):
        s = make('cangjie')
        self.assertEqual(type_keys(s, 'hqi '), '')          # 選好的字留在組字區
        self.assertEqual(type_keys(s, 'l o {Enter}'), '我中人')
        self.assertEqual(type_keys(s, 'hqi{Enter}'), '我')   # 有字碼時 Enter 先選反白的字再送出
        type_keys(s, 'hqi')
        self.assertEqual(s.view()['preedit'], '竹手戈')
        type_keys(s, '{Escape}a*r')
        self.assertTrue(s.view()['candidates']['items'])
        type_keys(s, '{Escape}')
        self.assertEqual(type_keys(s, 'hqi,{Enter}'), '我,')
        type_keys(s, 'hqi ')
        type_keys(s, '{Backspace}')
        self.assertFalse(s.is_composing())


class PunctuationTest(unittest.TestCase):
    def test_symbols_are_half_width_without_ctrl(self):
        """微軟注音：不按 Ctrl 的符號為半形；組字區空的時直接輸出，有內容時依序放進組字區"""
        for sid in ('zhuyin', 'pinyin', 'cangjie'):
            s = make(sid)
            self.assertEqual(type_keys(s, '?'), '?', sid)
            self.assertEqual(type_keys(s, ':'), ':', sid)
            self.assertEqual(type_keys(s, '!'), '!', sid)
        s = make('zhuyin')
        self.assertEqual(type_keys(s, '5j/ ?'), '')
        self.assertEqual(s.view()['preedit'], '中?')
        self.assertEqual(type_keys(s, 'jp6{Enter}'), '中?文')
        self.assertEqual(type_keys(make('pinyin'), 'nihao!{Enter}'), '你好!')
        self.assertEqual(type_keys(make('cangjie'), 'hqi:{Enter}'), '我:')

    def test_chinese_punctuation_option(self):
        """舊版行為（chinese_punctuation_without_ctrl）：不按 Ctrl 的標點也轉成中文標點"""
        opts = default_options()
        opts['chinese_punct'] = True
        s = ENGINE.create('zhuyin', UserModel(), opts)
        self.assertEqual(type_keys(s, '5j/ ?{Enter}'), '中？')
        s = ENGINE.create('pinyin', UserModel(), opts)
        self.assertEqual(type_keys(s, 'nihao,{Enter}'), '你好，')
        # 數字後面的 . 維持小數點；中文後面的 . 轉成句號（要先轉換拼音才能判斷前一個字）
        self.assertEqual(type_keys(s, '3.14'), '3.14')
        type_keys(s, 'nihao')
        s.insert_literal('3')
        self.assertEqual(type_keys(s, 'ge.{Enter}'), '你好3個。')

    def test_ctrl_symbol_into_composition(self):
        """Ctrl+符號（由視窗呼叫 insert_literal）：一律放進組字區，沒打完的注音被刪掉"""
        s = make('zhuyin')
        s.insert_literal('，')
        self.assertTrue(s.is_composing())
        self.assertEqual(type_keys(s, '{Enter}'), '，')
        type_keys(s, '5j/ ')
        s.insert_literal('，')
        type_keys(s, 'jp6')
        self.assertEqual(s.view()['preedit'], '中，文')
        self.assertEqual(type_keys(s, '{Enter}'), '中，文')
        type_keys(s, '5j/ j')
        s.insert_literal('，')
        self.assertEqual(s.view()['preedit'], '中，')
        # 游標可以在符號前後移動，符號沒有候選字
        type_keys(s, '{Left}')
        self.assertEqual(s.view()['caret'], 1)
        type_keys(s, '{Down}')
        self.assertIsNone(s.view()['candidates'])
        type_keys(s, '{Left}{Down}')
        self.assertIsNotNone(s.view()['candidates'])
        type_keys(s, '{Escape}{Escape}')
        p = make('pinyin')
        type_keys(p, 'nihao')
        p.insert_literal('，')
        self.assertEqual(type_keys(p, 'shijie {Enter}'), '你好，世界')
        c = make('cangjie')
        type_keys(c, 'hqi ')
        c.insert_literal('，')
        self.assertEqual(type_keys(c, 'l {Enter}'), '我，中')

    def test_digits_into_composition(self):
        """數字鍵盤（由視窗呼叫 type_literal）：組字區空的時直接輸出，有內容時依序放進組字區"""
        s = make('zhuyin')
        self.assertEqual(s.type_literal('1'), {'commit': '1'})
        type_keys(s, '5j/ ')
        s.type_literal('1')
        s.type_literal('2')
        self.assertEqual(type_keys(s, 'jp6{Enter}'), '中12文')

    def test_space_after_symbol(self):
        s = make('zhuyin')
        s.insert_literal('，')
        type_keys(s, ' ')
        self.assertEqual(s.view()['preedit'], '， ')
        type_keys(s, '{Escape}')

    def test_full_width_mode(self):
        s = make('zhuyin')
        s.full_width = True
        self.assertEqual(type_keys(s, '5j/ ?{Enter}'), '中？')

    def test_width_is_decided_when_typed(self):
        """組字中切換全形／半形：已放進組字區的字元維持輸入時的寬度"""
        s = make('zhuyin')
        type_keys(s, '5j/ ')
        s.type_literal('3')
        s.full_width = True
        s.type_literal('4')
        self.assertEqual(type_keys(s, '{Enter}'), '中3４')
        s.full_width = False
        self.assertEqual(type_keys(s, ' '), ' ')   # 組字區空的：空白直接輸出
        s.full_width = True
        self.assertEqual(type_keys(s, ' '), '　')

    def test_composition_limit(self):
        """組字區超過字數時自動送出最前面的字，不會遺失"""
        opts = default_options()
        opts['max_syllables'] = 4
        c = ENGINE.create('cangjie', UserModel(), opts)
        out = type_keys(c, 'hqi l o hqi ')          # 我中人我（4 字）
        out += type_keys(c, 'a')                    # 打了倉頡碼還沒選字
        r = c.insert_literal('，')                  # 先選反白的字（日），再放入「，」：多出 2 字
        out += r.get('commit', '')
        out += type_keys(c, '{Enter}')
        self.assertEqual(out, '我中人我日，')
        p = ENGINE.create('pinyin', UserModel(), opts)
        out = type_keys(p, 'nihao shijie ')
        self.assertEqual(out, '')                    # 你好世界：剛好 4 字
        out += type_keys(p, 'zhongwen ')            # 超過：送出最前面選好的部分
        self.assertTrue(out)
        out += type_keys(p, '{Enter}')
        self.assertEqual(out, '你好世界中文')
        z = ENGINE.create('zhuyin', UserModel(), opts)
        out = type_keys(z, '5j/ jp6su3cl3')
        out += z.insert_literal('，').get('commit', '')   # 超過 4 字：送出最前面的詞
        out += type_keys(z, '{Enter}')
        self.assertEqual(out, '中文你好，')


class SwitchToEnglishTest(unittest.TestCase):
    """切換成英文：刪掉沒打完的注音（倉頡碼），組好的字留在組字區，之後的英文也放進組字區"""

    def test_zhuyin(self):
        s = make('zhuyin')
        type_keys(s, '5j/ jp')
        s.leave_chinese()
        self.assertEqual(s.view()['preedit'], '中')
        s.type_literal('a')
        s.type_literal('b')
        self.assertEqual(s.view()['preedit'], '中ab')
        type_keys(s, '{Backspace}')
        self.assertEqual(type_keys(s, 'jp6{Enter}'), '中a文')   # 切回中文繼續打

    def test_only_partial(self):
        s = make('zhuyin')
        type_keys(s, 'jp')
        s.leave_chinese()
        self.assertFalse(s.is_composing())   # 只有沒打完的注音：直接刪掉，不會打出 ㄨㄣ
        self.assertEqual(s.type_literal('a'), {'commit': 'a'})

    def test_pinyin_and_cangjie(self):
        p = make('pinyin')
        type_keys(p, 'nihao ma')
        p.leave_chinese()
        type_keys(p, '{Backspace}')                          # 字母逐一保留：一次刪一個
        self.assertEqual(p.view()['preedit'], '你好m')
        self.assertEqual(type_keys(p, '{Enter}'), '你好m')   # 拼音字母當成英文留下
        c = make('cangjie')
        type_keys(c, 'hqi hq')
        c.leave_chinese()
        self.assertEqual(type_keys(c, '{Enter}'), '我')


class ConfigTest(unittest.TestCase):
    def test_defaults_and_custom(self):
        import tempfile
        from zhterm.config import Config, UserDictStore
        d = tempfile.mkdtemp()
        cfg = Config(os.path.join(d, 'none.conf'))
        self.assertEqual(cfg.cycle_order, ['zhuyin', 'pinyin', 'cangjie'])
        self.assertEqual(cfg.background, '#1e1e1e')
        self.assertEqual(cfg.startup_mode, 'off')
        self.assertTrue(cfg.shift_toggle)
        self.assertFalse(cfg.associated)
        self.assertFalse(cfg.system_input_method)
        self.assertFalse(cfg.chinese_punctuation_without_ctrl)
        self.assertEqual(cfg.shortcuts()['copy'], ['<Control><Shift>c'])
        self.assertEqual(cfg.shortcuts()['zoom_in'], ['<Control>plus', '<Control>equal', '<Control>KP_Add'])
        # 切換分頁與 MATE Terminal 相同；Ctrl+Tab、Ctrl+Shift+Tab 交給程式（Ctrl+Shift+Tab 與 Shift+Tab 相同）
        self.assertEqual(cfg.shortcuts()['next_tab'], ['<Control>Page_Down'])
        self.assertEqual(cfg.shortcuts()['prev_tab'], ['<Control>Page_Up'])
        self.assertEqual(cfg.cursor_shape, 'block')
        self.assertTrue(cfg.always_show_tabs)
        path = os.path.join(d, 'zhterm.conf')
        with io.open(path, 'w', encoding='utf-8') as f:
            f.write(u'# 註解\n[terminal]\nbackground = #000000\nsystem_input_method = true\nfont = Noto Sans Mono CJK TC 14\n'
                    u'[ime]\ncycle_order = cangjie, off, zhuyin\nstartup_mode = pinyin\ncandidates_per_page = 99\n'
                    u'numpad_digits = false\nshift_toggle = false\nassociated_phrases = true\n')
        cfg = Config(path)
        self.assertEqual(cfg.background, '#000000')
        self.assertTrue(cfg.system_input_method)
        self.assertEqual(cfg.font, 'Noto Sans Mono CJK TC 14')
        self.assertEqual(cfg.cycle_order, ['cangjie', 'zhuyin'])   # 舊設定中的 off 會被略過
        self.assertFalse(cfg.shift_toggle)
        self.assertTrue(cfg.associated)
        self.assertTrue(cfg.ime_options()['associated'])
        self.assertEqual(cfg.startup_mode, 'pinyin')
        self.assertEqual(cfg.page_size, 9)
        self.assertFalse(cfg.numpad_digits)
        # 儲存後再讀回來，內容相同
        cfg.font = 'Monospace 15'
        cfg.shortcut_copy = '<Control><Shift>y'
        cfg.cursor_shape = 'ibeam'
        cfg.path = os.path.join(d, 'saved', 'zhterm.conf')
        cfg.save()
        again = Config(cfg.path)
        self.assertEqual(again.font, 'Monospace 15')
        self.assertEqual(again.shortcuts()['copy'], ['<Control><Shift>y'])
        self.assertEqual(again.cursor_shape, 'ibeam')
        self.assertEqual(again.cycle_order, ['cangjie', 'zhuyin'])
        self.assertTrue(again.associated)
        self.assertEqual(again.background, '#000000')
        # 1.3.0 設定視窗存下的舊預設值：自動改成新的預設值；使用者自訂的值保留
        nl = chr(10)
        with io.open(path, 'w', encoding='utf-8') as f:
            f.write(u'[shortcuts]' + nl + u'next_tab = <Control>Tab' + nl + u'prev_tab = <Control><Shift>Tab' + nl)
        old = Config(path)
        self.assertEqual(old.shortcuts()['next_tab'], ['<Control>Page_Down'])
        self.assertEqual(old.shortcuts()['prev_tab'], ['<Control>Page_Up'])
        with io.open(path, 'w', encoding='utf-8') as f:
            f.write(u'[shortcuts]' + nl + u'next_tab = <Alt>Right' + nl + u'prev_tab =' + nl)
        custom = Config(path)
        self.assertEqual(custom.shortcuts()['next_tab'], ['<Alt>Right'])
        self.assertEqual(custom.shortcuts()['prev_tab'], [])
        # cycle_order 空白或無效：使用預設順序（不會當掉）
        for bad in ('', 'off', 'xyz'):
            with io.open(path, 'w', encoding='utf-8') as f:
                f.write(u'[ime]\ncycle_order = %s\n' % bad)
            self.assertEqual(Config(path).cycle_order, ['zhuyin', 'pinyin', 'cangjie'], bad)
        store = UserDictStore(os.path.join(d, 'sub', 'userdict.json'))
        self.assertEqual(store.load(), {})
        store.save({'zhuyin:ㄓㄨㄥ': ['終']})
        self.assertEqual(store.load(), {'zhuyin:ㄓㄨㄥ': ['終']})


class ChineseOnlyTest(unittest.TestCase):
    """中文模式只輸入中文：Caps Lock／Shift 的大寫字母照樣轉成中文"""

    def test_uppercase_is_chinese(self):
        self.assertEqual(type_keys(make('zhuyin'), 'SU3CL3{Enter}'), '你好')
        self.assertEqual(type_keys(make('zhuyin'), 'Su3Cl3{Enter}'), '你好')
        self.assertEqual(type_keys(make('pinyin'), 'NIHAO {Enter}'), '你好')
        self.assertEqual(type_keys(make('pinyin'), 'NiHao{Enter}'), '你好')
        self.assertEqual(type_keys(make('cangjie'), 'HQI {Enter}'), '我')

    def test_pinyin_rejects_invalid_letters(self):
        s = make('pinyin')
        for bad in 'iuv':
            r = s.handle(('char', bad, ''))
            self.assertTrue(r.get('bell'), bad)
            self.assertNotIn('commit', r)
            self.assertFalse(s.is_composing(), bad)
        type_keys(s, 'ni')
        self.assertTrue(s.handle(('char', 'i', '')).get('bell'))
        self.assertEqual(s.raw, 'ni')
        self.assertEqual(type_keys(s, 'hao {Enter}'), '你好')
        type_keys(s, 'zgr')
        self.assertEqual(s.raw, 'zgr')
        type_keys(s, '{Escape}')


class ShellCheckTest(unittest.TestCase):
    """csh／tcsh 設定檔把語系設成 C 的提醒"""

    def check(self, files, shell='/bin/tcsh', environ=None):
        import tempfile
        from zhterm.shellcheck import csh_locale_problem
        home = tempfile.mkdtemp()
        for name, text in files.items():
            with io.open(os.path.join(home, name), 'w', encoding='utf-8') as f:
                f.write(text)
        return csh_locale_problem(shell, home, environ if environ is not None else {'LANG': 'en_US.UTF-8'})

    def test_problems(self):
        nl = chr(10)
        self.assertIn('setenv LC_CTYPE en_US.UTF-8', self.check({'.cshrc': 'setenv LANG C' + nl}))
        self.assertIn('LC_ALL', self.check({'.cshrc': 'setenv LC_ALL C' + nl + 'setenv LC_CTYPE en_US.UTF-8' + nl}))
        self.assertIn('C', self.check({'.login': "  setenv LANG 'C'" + nl}, shell='/bin/csh'))
        # 從環境變數繼承的 C 語系（例如整個桌面是 C）
        self.assertIn('目前的環境變數', self.check({}, environ={'LANG': 'C'}))
        self.assertIn('LC_ALL', self.check({}, environ={'LANG': 'en_US.UTF-8', 'LC_ALL': 'C'}))
        self.assertIn('LANG', self.check({}, environ={}))

    def test_no_problem(self):
        nl = chr(10)
        self.assertIsNone(self.check({'.cshrc': 'setenv LANG C' + nl + 'setenv LC_CTYPE en_US.UTF-8' + nl}))
        self.assertIsNone(self.check({'.cshrc': 'setenv LANG en_US.UTF-8' + nl}))
        self.assertIsNone(self.check({'.cshrc': '# setenv LANG C' + nl + 'setenv LANG zh_TW.utf8' + nl}))
        self.assertIsNone(self.check({}))
        self.assertIsNone(self.check({'.cshrc': 'setenv LANG C' + nl}, shell='/bin/bash'))
        self.assertIsNone(self.check({'.cshrc': 'setenv LC_CTYPE en_US.UTF-8' + nl}, environ={'LANG': 'C'}))
        # 有 ~/.tcshrc 時 tcsh 不讀 ~/.cshrc
        self.assertIsNone(self.check({'.tcshrc': 'set prompt="%% "' + nl, '.cshrc': 'setenv LANG C' + nl}))


class WalkTest(unittest.TestCase):
    def test_walk_fallback(self):
        segs = walk(3, lambda i, j: ('x', -1.0) if j - i == 1 else None, 8)
        self.assertEqual(len(segs), 3)


if __name__ == '__main__':
    unittest.main()
