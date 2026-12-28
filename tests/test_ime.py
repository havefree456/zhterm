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
from zhterm.keystate import (  # noqa: E402
    FAKE_SHIFT_GAP_MS, FAKE_SHIFT_WAIT_MS, SHIFT_TAP_MS, TAP_CONFIRM_MS, ShiftKeyTracker,
)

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
        # 游標停在句中打未完成注音時，送出順序須與畫面一致
        type_keys(s, '5j/ jp6{Left}su')
        self.assertEqual(s.view()['preedit'], '中ㄋㄧ文')
        self.assertEqual(type_keys(s, '{Enter}'), '中ㄋㄧ文')

    def test_learning(self):
        user = UserModel()
        s = make('zhuyin', user)
        type_keys(s, '5j/  ')
        third = s.view()['candidates']['items'][2]
        type_keys(s, '3{Enter}')
        type_keys(s, '5j/ ')
        self.assertEqual(s.view()['preedit'], third)

    def test_learning_phrase_beats_single_chars(self):
        # 「矩陣成法」實際上是「成」＋「法」兩個單字；選了詞「乘法」後，下次要轉成「矩陣乘法」
        # （以前學到的詞沿用「成法」的分數，輸給兩個單字，學再多次也還是「成法」）
        user = UserModel()
        typed = ''.join(keys_for(r) for r in ('ㄐㄩˇ', 'ㄓㄣˋ', 'ㄔㄥˊ', 'ㄈㄚˇ'))
        s = make('zhuyin', user)
        type_keys(s, typed)
        self.assertEqual(s.view()['preedit'], '矩陣成法')
        type_keys(s, '{Down}')   # 游標在最後：以最後一個字結尾的詞（「成法」「乘法」…）
        s._select(next(it for it in s.cand.items if it['text'] == '乘法'))
        self.assertEqual(type_keys(s, '{Enter}'), '矩陣乘法')
        s = make('zhuyin', user)
        type_keys(s, typed)
        self.assertEqual(s.view()['preedit'], '矩陣乘法')
        type_keys(s, '{Escape}')
        # 其他讀音不受影響
        type_keys(s, keys_for('ㄔㄥˊ') + keys_for('ㄍㄨㄥ'))
        self.assertEqual(s.view()['preedit'], '成功')

    def test_learning_shared_between_processes(self):
        # 同時開了兩個 zhterm（各自是獨立的程式）：存檔時合併，不會蓋掉對方學到的字詞
        import tempfile
        from zhterm.config import UserDictStore
        store = UserDictStore(os.path.join(tempfile.mkdtemp(), 'userdict.json'))

        def save(model):   # 與 ZhTermApp._save 相同
            model.merge_from(store.load())
            store.save(model.data)
            model.mark_saved()

        a, b = UserModel(store.load()), UserModel(store.load())
        a.pick('zhuyin:ㄔㄥˊ-ㄈㄚˇ', '乘法')
        save(a)
        b.pick('zhuyin:ㄓㄨㄥ', '鐘')
        save(b)
        self.assertEqual(store.load(), {'zhuyin:ㄔㄥˊ-ㄈㄚˇ': ['乘法'], 'zhuyin:ㄓㄨㄥ': ['鐘']})
        self.assertEqual(b.preferred('zhuyin:ㄔㄥˊ-ㄈㄚˇ'), ['乘法'])   # 存檔時也載入對方學到的
        a.merge_from(store.load())   # 視窗取得焦點時重新載入
        self.assertEqual(a.preferred('zhuyin:ㄓㄨㄥ'), ['鐘'])
        # 同一個讀音：最近選的在前
        b.pick('zhuyin:ㄔㄥˊ-ㄈㄚˇ', '成法')
        save(b)
        self.assertEqual(store.load()['zhuyin:ㄔㄥˊ-ㄈㄚˇ'], ['成法', '乘法'])
        # 清除記錄後，另一個 zhterm 存檔時不會把舊記錄寫回去
        a.clear()
        save(a)
        b.pick('zhuyin:ㄏㄠˇ', '好')
        save(b)
        self.assertEqual(store.load(), {'zhuyin:ㄏㄠˇ': ['好']})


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

    def test_up_in_middle_of_phrase_changes_on_first_press(self):
        s = make('zhuyin')
        type_keys(s, '5j/ jp6{Left}')
        self.assertEqual(s.view()['preedit'], '中文')
        type_keys(s, '{Up}')
        self.assertNotEqual(s.view()['preedit'], '中文')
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

    def test_associated_tab_expand_and_overflow(self):
        opts = default_options()
        opts['associated'] = True
        opts['max_syllables'] = 4
        s = ENGINE.create('zhuyin', UserModel(), opts)
        type_keys(s, '5j/ jp6su3cl3{Down}{Enter}')
        self.assertEqual(s.view()['candidates']['kind'], 'assoc')
        type_keys(s, '{Tab}')
        self.assertTrue(s.view()['candidates']['expanded'])
        type_keys(s, '{Down}')
        out = type_keys(s, '!')
        self.assertLessEqual(len(s.syllables), 4)
        out += type_keys(s, '{Enter}')
        self.assertTrue(out.startswith('中文你好'))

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
        # 拒收 ASCII 控制字元
        for bad in ('U0003 ', 'U001f ', 'U007f '):
            self.assertEqual(run(bad), ('<bell>', False), bad)

    def test_has_candidate_window(self):
        opts = default_options()
        opts['associated'] = True
        z = ENGINE.create('zhuyin', UserModel(), opts)
        self.assertFalse(z.has_candidate_window())
        type_keys(z, 'cl3{Down}')
        self.assertTrue(z.has_candidate_window())
        idx = [i for i, it in enumerate(z.cand.items) if it['text'] == '好'][0]
        z.cand.index = idx
        type_keys(z, '{Enter}')
        self.assertTrue(z.has_window())
        self.assertFalse(z.has_candidate_window())   # 關聯詞需用 Shift+數字，不搶數字鍵盤 1–9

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
        # 原生微軟／搜狗拼音：空白鍵選完所有音節立即上屏
        self.assertEqual(type_keys(s, 'nihao '), '你好')
        self.assertFalse(s.is_composing())
        self.assertEqual(type_keys(s, 'zhongguoren '), '中國人')
        self.assertEqual(type_keys(s, 'jintiantianqihenhao '), '今天天氣很好')
        self.assertEqual(type_keys(s, 'woxiangyaoyigezhongwenshurufa '), '我想要一個中文輸入法')
        type_keys(s, "xi'an")
        self.assertEqual([x.text for x in s.segs], ['xi', 'an'])
        self.assertIn('西安', s.view()['candidates']['items'])
        type_keys(s, '{Escape}xian')
        self.assertEqual([x.text for x in s.segs], ['xian'])
        type_keys(s, '{Escape}')

    def test_enter_and_raw_english(self):
        s = make('pinyin')
        # Enter 送出原始英文字母（保留大小寫）
        self.assertEqual(type_keys(s, 'nihao{Enter}'), 'nihao')
        self.assertEqual(type_keys(s, 'git{Enter}'), 'git')
        self.assertEqual(type_keys(s, 'GitHub{Enter}'), 'GitHub')
        self.assertEqual(s.view()['preedit'], '')
        # 無法切分的英文不產生拼湊候選；直接顯示原文，空白鍵送出原文＋空白
        type_keys(s, 'info')
        self.assertEqual(s.view()['preedit'], 'info')
        self.assertIsNone(s.view()['candidates'])
        self.assertEqual(type_keys(s, ' '), 'info ')
        type_keys(s, 'git')
        self.assertIsNone(s.view()['candidates'])
        self.assertEqual(type_keys(s, '{Escape}'), '')
        # 選了前半段後按 Enter：已選字＋剩餘原始字母
        type_keys(s, 'zhongwen')
        idx = [i for i, it in enumerate(s.cand.items) if it['count'] == 1 and it['text'] == '中'][0]
        s.cand.index = idx
        type_keys(s, ' ')
        self.assertEqual(type_keys(s, '{Enter}'), '中wen')

    def test_learning_phrase_beats_single_chars(self):
        user = UserModel()
        s = make('pinyin', user)
        self.assertEqual(type_keys(s, 'juzhenchengfa '), '矩陣懲罰')   # 不分聲調：chengfa 也是「懲罰」
        type_keys(s, 'chengfa')
        s.cand.index = next(i for i, it in enumerate(s.cand.items) if it['text'] == '乘法' and it['count'] == 2)
        self.assertEqual(type_keys(s, ' '), '乘法')
        self.assertEqual(type_keys(s, 'juzhenchengfa '), '矩陣乘法')

    def test_partial_select_enter_punct(self):
        s = make('pinyin')
        type_keys(s, 'zhongwen')
        self.assertEqual(s.view()['candidates']['items'][0], '中文')
        self.assertEqual(type_keys(s, ' '), '中文')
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
        # 原生拼音：單按標點自動轉換未選拼音並輸出中文標點
        self.assertEqual(type_keys(s, 'nihao,'), '你好，')
        self.assertEqual(type_keys(s, 'nihao!'), '你好！')
        self.assertEqual(type_keys(s, '3.14'), '3.14')

    def test_abbreviation_and_v(self):
        s = make('pinyin')
        type_keys(s, 'zgr')
        self.assertTrue(any(i['text'] == '中國人' and i['count'] == 3 for i in s.cand.items))
        type_keys(s, '{Escape}')
        self.assertEqual(type_keys(s, 'lvse '), '綠色')

    def test_tab_expand_and_raw_limit(self):
        s = make('pinyin')
        type_keys(s, 'zhong')
        self.assertFalse(s.view()['candidates']['expanded'])
        self.assertEqual(type_keys(s, '{Tab}'), '')
        self.assertTrue(s.view()['candidates']['expanded'])
        idx_before = s.cand.index
        type_keys(s, '{Down}')
        self.assertGreater(s.cand.index, idx_before)
        # 選字後全部上屏；未組字時 Tab 透傳
        expected = s.cand.current()['text']
        self.assertEqual(type_keys(s, ' '), expected)
        self.assertEqual(type_keys(s, '{Tab}'), '<Tab>')
        s.reset()
        # 音節數上限（MAX_SEGS = 20）
        for _ in range(20):
            self.assertFalse(s.handle(('char', 'z', '')).get('bell'))
        self.assertTrue(s.handle(('char', 'z', '')).get('bell'))
        # 字母數上限（MAX_RAW = 60）
        s.reset()
        for ch in 'zhuang' * 10:
            self.assertFalse(s.handle(('char', ch, '')).get('bell'))
        self.assertTrue(s.handle(('char', 'z', '')).get('bell'))
        s.reset()


class CangjieTest(unittest.TestCase):
    def test_basic(self):
        s = make('cangjie')
        # 傳統微軟倉頡：打碼階段不開候選窗，按空白鍵才查字
        type_keys(s, 'hqi')
        self.assertEqual(s.view()['preedit'], '竹手戈')
        self.assertIsNone(s.view()['candidates'])
        # 無重碼直接送出
        self.assertEqual(type_keys(s, ' '), '我')
        self.assertFalse(s.is_composing())
        self.assertEqual(type_keys(s, 'l o '), '中人')
        # 有重碼時彈候選窗，1–9／Enter 選字並直接送出
        self.assertEqual(type_keys(s, 'a '), '')
        self.assertIsNotNone(s.view()['candidates'])
        self.assertEqual(s.view()['candidates']['items'][0], '日')
        self.assertEqual(type_keys(s, '2'), '曰')
        self.assertFalse(s.is_composing())
        # 候選窗開啟時直接打下一字根：自動送出反白字（學習到「曰」為優先）並開始下一碼
        self.assertEqual(type_keys(s, 'a h'), '曰')
        self.assertEqual(s.view()['preedit'], '竹')
        type_keys(s, '{Escape}')
        # 候選窗開啟時 Backspace 關閉候選窗並保留字碼，可繼續補碼
        type_keys(s, 'hq ')
        self.assertIsNotNone(s.view()['candidates'])
        type_keys(s, '{Backspace}')
        self.assertIsNone(s.view()['candidates'])
        self.assertEqual(s.view()['preedit'], '竹手')
        self.assertEqual(type_keys(s, 'i '), '我')
        # 查無此字碼時提示並保留字碼
        r = s.handle(('char', 'z', ''))
        for _ in range(4):
            s.handle(('char', 'z', ''))
        r = s.handle(('char', ' ', ''))
        self.assertTrue(r.get('bell'))
        self.assertTrue(s.is_composing())
        type_keys(s, '{Escape}')
        # 萬用字元：按空白鍵查詢，再按空白鍵翻下一頁
        self.assertEqual(type_keys(s, 'a*r '), '')
        self.assertGreater(s.view()['candidates']['page_count'], 1)
        self.assertEqual(s.view()['candidates']['page'], 0)
        type_keys(s, ' ')
        self.assertEqual(s.view()['candidates']['page'], 1)
        type_keys(s, '{Escape}')

    def test_tab_expand_and_flush(self):
        s = make('cangjie')
        # 未按空白鍵查字時，Tab 清除字碼並透傳
        type_keys(s, 'a')
        self.assertIsNone(s.view()['candidates'])
        self.assertEqual(type_keys(s, '{Tab}'), '<Tab>')
        # 按空白鍵開啟候選窗後，Tab 展開表格
        type_keys(s, 'a*r {Tab}')
        self.assertTrue(s.view()['candidates']['expanded'])
        idx_before = s.cand.index
        type_keys(s, '{Down}')
        self.assertGreater(s.cand.index, idx_before)
        expected = s.cand.current()['text']
        self.assertEqual(type_keys(s, '{Enter}'), expected)
        self.assertFalse(s.is_composing())
        # 查無此字碼按 Enter 會清除
        type_keys(s, 'zzzzz')
        self.assertEqual(type_keys(s, '{Enter}'), '')
        self.assertFalse(s.is_composing())


class PunctuationTest(unittest.TestCase):
    def test_symbols_are_half_width_without_ctrl(self):
        """注音／倉頡預設不按 Ctrl 的符號為半形；拼音依原生習慣單按輸出中文標點"""
        for sid in ('zhuyin', 'cangjie'):
            s = make(sid)
            self.assertEqual(type_keys(s, '?'), '?', sid)
            self.assertEqual(type_keys(s, ':'), ':', sid)
            self.assertEqual(type_keys(s, '!'), '!', sid)
        p = make('pinyin')
        self.assertEqual(type_keys(p, '?'), '？')
        self.assertEqual(type_keys(p, ':'), '：')
        self.assertEqual(type_keys(p, '!'), '！')
        s = make('zhuyin')
        self.assertEqual(type_keys(s, '5j/ ?'), '')
        self.assertEqual(s.view()['preedit'], '中?')
        self.assertEqual(type_keys(s, 'jp6{Enter}'), '中?文')
        self.assertEqual(type_keys(make('pinyin'), 'nihao!'), '你好！')
        self.assertEqual(type_keys(make('cangjie'), 'a :'), '日:')

    def test_chinese_punctuation_option(self):
        """舊版行為（chinese_punctuation_without_ctrl）：不按 Ctrl 的標點也轉成中文標點"""
        opts = default_options()
        opts['chinese_punct'] = True
        s = ENGINE.create('zhuyin', UserModel(), opts)
        self.assertEqual(type_keys(s, '5j/ ?{Enter}'), '中？')
        s = ENGINE.create('pinyin', UserModel(), opts)
        self.assertEqual(type_keys(s, 'nihao,'), '你好，')
        # 數字後面的 . 維持小數點；中文後面的 . 轉成句號（拼音自動轉換並立即送出）
        self.assertEqual(type_keys(s, '3.14'), '3.14')
        self.assertEqual(type_keys(s, 'nihao'), '')
        self.assertEqual(s.insert_literal('3'), {'commit': '你好3'})
        self.assertEqual(type_keys(s, 'ge.'), '個。')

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
        self.assertEqual(p.insert_literal('，'), {'commit': '你好，'})
        self.assertEqual(type_keys(p, 'shijie '), '世界')
        c = make('cangjie')
        type_keys(c, 'a ')
        self.assertEqual(c.insert_literal('，'), {'commit': '日，'})
        self.assertEqual(type_keys(c, 'l '), '中')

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
        # 倉頡選字即送出，不累積在組字區
        self.assertEqual(type_keys(c, 'hqi l o '), '我中人')
        self.assertEqual(type_keys(c, 'a '), '')
        self.assertEqual(c.insert_literal('，'), {'commit': '日，'})
        p = ENGINE.create('pinyin', UserModel(), opts)
        out = type_keys(p, 'nihao shijie ')
        self.assertEqual(out, '你好世界')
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
        type_keys(p, 'nihao')
        self.assertEqual(p.leave_chinese(), 'nihao')
        self.assertFalse(p.is_composing())
        type_keys(p, 'zhongwen')
        idx = [i for i, it in enumerate(p.cand.items) if it['count'] == 1 and it['text'] == '中'][0]
        p.cand.index = idx
        type_keys(p, ' ')
        self.assertEqual(p.leave_chinese(), '中wen')
        self.assertFalse(p.is_composing())
        c = make('cangjie')
        type_keys(c, 'hq')
        self.assertEqual(c.leave_chinese(), '')
        self.assertFalse(c.is_composing())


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
        self.assertTrue(cfg.shift_enter_newline)   # Shift+Enter 預設送出 Ctrl+J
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
            f.write(u'# 註解\n[terminal]\nbackground = #000000\nsystem_input_method = true\nshift_enter_newline = false\nfont = Noto Sans Mono CJK TC 14\n'
                    u'[ime]\ncycle_order = cangjie, off, zhuyin\nstartup_mode = pinyin\ncandidates_per_page = 99\n'
                    u'numpad_digits = false\nshift_toggle = false\nassociated_phrases = true\n')
        cfg = Config(path)
        self.assertEqual(cfg.background, '#000000')
        self.assertTrue(cfg.system_input_method)
        self.assertFalse(cfg.shift_enter_newline)
        self.assertEqual(cfg.font, 'Noto Sans Mono CJK TC 14')
        self.assertEqual(cfg.cycle_order, ['cangjie', 'zhuyin'])   # 舊設定中的 off 會被略過
        self.assertFalse(cfg.shift_toggle)
        self.assertTrue(cfg.associated)
        self.assertTrue(cfg.ime_options()['associated'])
        self.assertEqual(cfg.startup_mode, 'pinyin')
        self.assertEqual(cfg.page_size, 9)
        self.assertFalse(hasattr(cfg, 'numpad_digits'))   # 已刪除的舊設定：忽略，不會出錯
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
        # v2 設定檔允許使用者手動設回 Ctrl+Tab / Ctrl+Shift+Tab，不會被舊版遷移覆寫
        v2 = Config(os.path.join(d, 'v2.conf'))
        v2.shortcut_next_tab = '<Control>Tab'
        v2.shortcut_prev_tab = '<Control><Shift>Tab'
        v2.save()
        v2_reloaded = Config(v2.path)
        self.assertEqual(v2_reloaded.shortcuts()['next_tab'], ['<Control>Tab'])
        self.assertEqual(v2_reloaded.shortcuts()['prev_tab'], ['<Control><Shift>Tab'])
        # 損壞或編碼錯誤的設定檔：改用預設值並紀錄錯誤訊息（不會當掉）
        bad_ini = os.path.join(d, 'broken.conf')
        with io.open(bad_ini, 'w', encoding='utf-8') as f:
            f.write(u'[broken\nnot_an_ini')
        broken = Config(bad_ini)
        self.assertTrue(broken.load_error)
        self.assertEqual(broken.cycle_order, ['zhuyin', 'pinyin', 'cangjie'])
        bad_utf8 = os.path.join(d, 'bad_utf8.conf')
        with open(bad_utf8, 'wb') as f:
            f.write(b'\xff\xfe[terminal]\n')
        self.assertTrue(Config(bad_utf8).load_error)
        store = UserDictStore(os.path.join(d, 'sub', 'userdict.json'))
        self.assertEqual(store.load(), {})
        store.save({'zhuyin:ㄓㄨㄥ': ['終']})
        self.assertEqual(store.load(), {'zhuyin:ㄓㄨㄥ': ['終']})
        # 損壞的 userdict.json 內容（null／數字／字串／混合清單）：載入時自動過濾，選字不當掉
        bad_ud = os.path.join(d, 'bad_userdict.json')
        with io.open(bad_ud, 'w', encoding='utf-8') as f:
            f.write(u'{"a": null, "b": 123, "c": "str", "d": ["字", 1, null, "詞"]}')
        bad_store = UserDictStore(bad_ud)
        loaded_ud = bad_store.load()
        self.assertEqual(loaded_ud, {'d': ['字', '詞']})
        um = UserModel({'a': None, 'b': 'bad', 'c': ['好', 9]})
        um.pick('a', '新')
        um.pick('c', '棒')
        self.assertEqual(um.preferred('a'), ['新'])
        self.assertEqual(um.preferred('c'), ['棒', '好'])


class ChineseOnlyTest(unittest.TestCase):
    """注音與倉頡大寫仍當輸入法按鍵；拼音允許原始英文並由 Enter 送出"""

    def test_uppercase_is_chinese(self):
        self.assertEqual(type_keys(make('zhuyin'), 'SU3CL3{Enter}'), '你好')
        self.assertEqual(type_keys(make('zhuyin'), 'Su3Cl3{Enter}'), '你好')
        self.assertEqual(type_keys(make('pinyin'), 'NIHAO '), '你好')
        self.assertEqual(type_keys(make('pinyin'), 'NiHao{Enter}'), 'NiHao')
        self.assertEqual(type_keys(make('cangjie'), 'HQI '), '我')

    def test_pinyin_accepts_english_letters(self):
        s = make('pinyin')
        for raw in ('i', 'u', 'v', 'git', 'GitHub', 'info'):
            type_keys(s, raw)
            self.assertTrue(s.is_composing(), raw)
            self.assertEqual(s.view()['preedit'], raw)
            self.assertIsNone(s.view()['candidates'], raw)
            self.assertEqual(type_keys(s, '{Enter}'), raw)
        type_keys(s, 'zgr')
        self.assertEqual(s.raw, 'zgr')
        self.assertEqual(type_keys(s, '{Escape}'), '')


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
        # 有 ~/.tcshrc 時應提示修改 ~/.tcshrc 而非 ~/.cshrc
        tcshrc_msg = self.check({'.tcshrc': 'setenv LANG C' + nl})
        self.assertIn('~/.tcshrc', tcshrc_msg)
        self.assertNotIn('~/.cshrc', tcshrc_msg)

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
        # unsetenv LC_ALL 後加上 LC_CTYPE UTF-8 應視為正常
        self.assertIsNone(self.check(
            {'.cshrc': 'unsetenv LC_ALL' + nl + 'setenv LC_CTYPE en_US.UTF-8' + nl},
            environ={'LC_ALL': 'C'},
        ))


class _FakeClock(object):
    """單元測試用的虛擬計時器排程"""

    def __init__(self):
        self.now = 1000
        self.next_id = 1
        self.timers = {}   # id -> (due, cb)

    def schedule(self, ms, cb):
        tid = self.next_id
        self.next_id += 1
        self.timers[tid] = (self.now + ms, cb)
        return tid

    def cancel(self, tid):
        self.timers.pop(tid, None)

    def advance(self, ms):
        target = self.now + ms
        while True:
            due_items = [(t, tid, cb) for tid, (t, cb) in self.timers.items() if t <= target]
            if not due_items:
                break
            due_items.sort()
            t, tid, cb = due_items[0]
            self.now = t
            self.timers.pop(tid, None)
            cb()
        self.now = target


class ShiftKeyTrackerTest(unittest.TestCase):
    """單按 Shift 切換與 Windows 遠端連線 Shift+按鍵還原狀態機測試"""

    def setUp(self):
        self.clock = _FakeClock()
        self.toggles = []
        self.replays = []
        self.tracker = ShiftKeyTracker(
            schedule=self.clock.schedule,
            cancel=self.clock.cancel,
            on_toggle=lambda page: self.toggles.append(page),
            on_replay=lambda w, p, ev, shifted, name: self.replays.append((w, p, ev, shifted, name)),
        )
        self.widget = 'term1'
        self.page = 'page1'

    def press(self, name, keycode, shifted=False, other_mod=False, shift_toggle=True):
        return self.tracker.on_key_press(
            name, keycode, self.clock.now, shifted, other_mod,
            self.widget, self.page, lambda: ('ev', name, keycode), shift_toggle,
        )

    def release(self, name, keycode, shift_toggle=True):
        self.tracker.on_key_release(name, keycode, self.clock.now, self.page, shift_toggle)

    def remote_shift_key(self, name='Tab', keycode=23, gap=5, wait=5, other_mod=False,
                         shift_toggle=True, release_key_first=False):
        self.release('Shift_L', 50, shift_toggle=shift_toggle)
        self.clock.advance(gap)
        deferred = self.press(name, keycode, shifted=False, other_mod=other_mod, shift_toggle=shift_toggle)
        self.assertTrue(deferred)
        if release_key_first:
            self.clock.advance(2)
            self.release(name, keycode, shift_toggle=shift_toggle)
        self.clock.advance(wait)
        self.press('Shift_L', 50, shifted=False, other_mod=other_mod, shift_toggle=shift_toggle)

    def test_remote_shift_tab_single_and_repeated(self):
        self.press('Shift_L', 50)
        self.clock.advance(50)
        self.remote_shift_key('Tab', 23)
        self.clock.advance(5)
        self.release('Tab', 23)
        self.clock.advance(80)
        # 按住 Shift 連續按第二次與第三次 Tab，全都應還原成 Shift+Tab 且不誤切
        self.remote_shift_key('Tab', 23)
        self.clock.advance(5)
        self.release('Tab', 23)
        self.remote_shift_key('Tab', 23)
        self.clock.advance(5)
        self.release('Tab', 23)
        self.clock.advance(30)
        self.release('Shift_L', 50)
        self.clock.advance(TAP_CONFIRM_MS + 10)
        self.assertEqual(self.toggles, [])
        self.assertEqual([(r[3], r[4]) for r in self.replays], [(True, 'Tab')] * 3)

    def test_remote_shift_tab_with_shift_toggle_disabled(self):
        self.press('Shift_L', 50, shift_toggle=False)
        self.clock.advance(20)
        self.remote_shift_key('Tab', 23, shift_toggle=False)
        self.release('Tab', 23, shift_toggle=False)
        self.release('Shift_L', 50, shift_toggle=False)
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])
        self.assertEqual([(r[3], r[4]) for r in self.replays], [(True, 'Tab')])

    def test_remote_shift_tab_after_long_hold_and_ctrl(self):
        # 按住 Shift 超過 1 秒後才按 Tab
        self.press('Shift_L', 50)
        self.clock.advance(SHIFT_TAP_MS + 200)
        self.remote_shift_key('Tab', 23)
        self.release('Tab', 23)
        self.release('Shift_L', 50)
        # Ctrl+Shift+Tab
        self.press('Control_L', 37)
        self.press('Shift_L', 50, other_mod=True)
        self.remote_shift_key('Tab', 23, other_mod=True)
        self.release('Tab', 23)
        self.release('Shift_L', 50)
        self.release('Control_L', 37)
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])
        self.assertEqual([(r[3], r[4]) for r in self.replays], [(True, 'Tab'), (True, 'Tab')])

    def test_remote_shift_tab_release_before_reshift_and_jitter(self):
        self.press('Shift_L', 50)
        self.clock.advance(10)
        # Shift up -> +20ms -> Tab down -> Tab up -> +30ms -> Shift down
        self.remote_shift_key('Tab', 23, gap=20, wait=30, release_key_first=True)
        self.release('Shift_L', 50)
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])
        self.assertEqual([(r[3], r[4]) for r in self.replays], [(True, 'Tab')])

    def test_remote_shift_tap_timer_overlap_still_cancels_on_reshift(self):
        # gap=25ms 時 TAP_CONFIRM_MS(80) - 25 = 55ms；若假設 Shift 在 tap 計時到期後、FAKE_SHIFT_WAIT_MS 內才回來，
        # 只要在 FAKE_SHIFT_WAIT_MS(40) 內，仍應取消切換並還原 Shift+Tab
        self.press('Shift_L', 50)
        self.clock.advance(10)
        self.release('Shift_L', 50)
        self.clock.advance(FAKE_SHIFT_GAP_MS)
        self.assertTrue(self.press('Tab', 23))
        self.clock.advance(FAKE_SHIFT_WAIT_MS - 5)
        self.press('Shift_L', 50)
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])
        self.assertEqual([(r[3], r[4]) for r in self.replays], [(True, 'Tab')])

    def test_remote_shift_page_up(self):
        self.press('Shift_L', 50)
        self.clock.advance(10)
        self.remote_shift_key('Page_Up', 112)
        self.release('Page_Up', 112)
        self.release('Shift_L', 50)
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])
        self.assertEqual([(r[3], r[4]) for r in self.replays], [(True, 'Page_Up')])

    def test_windows_shift_auto_repeat_does_not_toggle(self):
        # 1. 長按超過 1 秒期間不斷收到 shifted=True 重複事件：放開時不可誤切
        self.press('Shift_L', 50, shifted=False)
        for _ in range(15):
            self.clock.advance(100)
            self.press('Shift_L', 50, shifted=True)
        self.clock.advance(100)
        self.release('Shift_L', 50)
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])
        # 2. Shift+A 後放開 A、收到重複 Shift 再放開 Shift：不可誤切
        self.press('Shift_L', 50, shifted=False)
        self.clock.advance(10)
        self.press('A', 38, shifted=True)
        self.clock.advance(10)
        self.release('A', 38)
        self.clock.advance(500)
        self.press('Shift_L', 50, shifted=True)
        self.clock.advance(50)
        self.release('Shift_L', 50)
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])

    def test_focus_out_no_release_keys_and_discard_keycode(self):
        # focus-out 清空所有狀態
        self.press('Shift_L', 50)
        self.release('Shift_L', 50)
        self.tracker.reset()
        self.clock.advance(100)
        self.assertEqual(self.toggles, [])
        # Print 不送出 key-release，不可卡住單按 Shift
        self.press('Print', 107)
        self.clock.advance(20)
        self.press('Shift_L', 50)
        self.clock.advance(20)
        self.release('Shift_L', 50)
        self.clock.advance(TAP_CONFIRM_MS)
        self.assertEqual(self.toggles, ['page1'])
        # 分頁關閉時 W 的釋放由視窗 discard_keycode 移除後，單按 Shift 仍可運作
        self.press('W', 25)
        self.tracker.discard_keycode(25)
        self.press('Shift_L', 50)
        self.clock.advance(20)
        self.release('Shift_L', 50)
        self.clock.advance(TAP_CONFIRM_MS)
        self.assertEqual(self.toggles, ['page1', 'page1'])

    def test_normal_single_double_and_fast_typing_after_shift(self):
        # 單按 Shift 等到期後切換
        self.press('Shift_L', 50)
        self.clock.advance(20)
        self.release('Shift_L', 50)
        self.clock.advance(TAP_CONFIRM_MS)
        self.assertEqual(self.toggles, ['page1'])
        # 連按兩下 Shift 切換兩次
        self.press('Shift_L', 50)
        self.release('Shift_L', 50)
        self.clock.advance(15)
        self.press('Shift_L', 50)
        self.release('Shift_L', 50)
        self.clock.advance(TAP_CONFIRM_MS)
        self.assertEqual(self.toggles, ['page1', 'page1', 'page1'])
        # 單按 Shift 後立刻按一般鍵：先確認切換
        self.press('Shift_L', 50)
        self.release('Shift_L', 50)
        self.clock.advance(10)
        self.press('a', 38)
        self.release('a', 38)
        self.assertEqual(len(self.toggles), 4)
        # 單按 Shift 後立刻按 Tab（沒有 Shift 按回）：確認切換並重播未按 Shift 的 Tab
        self.press('Shift_L', 50)
        self.release('Shift_L', 50)
        self.clock.advance(5)
        self.assertTrue(self.press('Tab', 23))
        self.clock.advance(FAKE_SHIFT_WAIT_MS + 1)
        self.assertEqual(len(self.toggles), 5)
        self.assertEqual([(r[3], r[4]) for r in self.replays], [(False, 'Tab')])

    def test_both_shifts_pressed_does_not_toggle(self):
        # 同時按住左右 Shift 再放開其中一顆：不可誤觸單按切換
        self.press('Shift_L', 50, shifted=False)
        self.clock.advance(20)
        self.press('Shift_R', 62, shifted=True)
        self.clock.advance(20)
        self.release('Shift_R', 62)
        self.clock.advance(TAP_CONFIRM_MS)
        self.assertEqual(self.toggles, [])
        self.release('Shift_L', 50)
        self.clock.advance(TAP_CONFIRM_MS)
        self.assertEqual(self.toggles, [])


class WalkTest(unittest.TestCase):
    def test_walk_fallback(self):
        segs = walk(3, lambda i, j: ('x', -1.0) if j - i == 1 else None, 8)
        self.assertEqual(len(segs), 3)


def _installed_families():
    try:
        from zhterm.fonts import PangoCairo
        return set(f.get_name() for f in PangoCairo.FontMap.get_default().list_families())
    except (ImportError, ValueError):   # 沒有 PyGObject／Pango 的環境
        return None


class FontTest(unittest.TestCase):
    """終端機字型：依實際的英數字寬度判斷等寬，不依 fontconfig 的 spacing 標記"""

    def setUp(self):
        self.families = _installed_families()
        if self.families is None:
            self.skipTest('沒有 Pango')
        from zhterm import fonts
        self.fonts = fonts

    def need(self, name):
        if name not in self.families:
            self.skipTest('沒有安裝 %s' % name)

    class _Family(object):
        def __init__(self, name, mono):
            self.name, self.mono = name, mono

        def get_name(self):
            return self.name

        def is_monospace(self):
            return self.mono

    def test_monospace(self):
        self.assertTrue(self.fonts.is_fixed_width('Monospace 12'))
        self.assertIsNone(self.fonts.proportional_font_notice('Monospace 12'))

    def test_droid_sans_is_proportional(self):
        # Droid Sans 家族有一個檔案標成等寬，Pango 回報等寬，但英數字是比例字型
        self.need('Droid Sans')
        self.assertFalse(self.fonts.is_fixed_width('Droid Sans 14'))
        self.assertFalse(self.fonts.chooser_filter(self._Family('Droid Sans', True), None))
        self.assertIn('Droid Sans', self.fonts.proportional_font_notice('Droid Sans 14'))

    def test_cjk_mono_listed(self):
        # 含中文的等寬字型沒有標成等寬，仍要列在字型選擇視窗
        self.need('Noto Sans Mono CJK TC')
        self.assertTrue(self.fonts.chooser_filter(self._Family('Noto Sans Mono CJK TC', False), None))
        self.assertIsNone(self.fonts.proportional_font_notice('Noto Sans Mono CJK TC 14'))

    def test_proportional_not_listed(self):
        self.need('DejaVu Sans')
        self.assertFalse(self.fonts.chooser_filter(self._Family('DejaVu Sans', False), None))
        self.need('DejaVu Sans Mono')
        self.assertTrue(self.fonts.chooser_filter(self._Family('DejaVu Sans Mono', True), None))

    def test_font_desc_to_css(self):
        from zhterm.fonts import Pango
        cases = [
            ('Courier 10 Pitch Bold 12', '"Courier 10 Pitch"', 'font-weight: 700;', 'font-size: 12pt;'),
            ('DejaVu Sans Mono Book 12', '"DejaVu Sans Mono"', 'font-weight: 400;', 'font-size: 12pt;'),
            ('Noto Sans Mono CJK TC 14', '"Noto Sans Mono CJK TC"', None, 'font-size: 14pt;'),
        ]
        try:
            import gi
            gi.require_version('Gtk', '3.0')
            from gi.repository import Gtk
        except (ImportError, ValueError):
            Gtk = None
        for spec, quoted, weight_css, size_css in cases:
            desc = Pango.FontDescription.from_string(spec)
            css = self.fonts.font_desc_to_css(desc, '.zh-font')
            self.assertIn('font-family: %s;' % quoted, css, spec)
            if weight_css:
                self.assertIn(weight_css, css, spec)
            self.assertIn(size_css, css, spec)
            if Gtk is not None:
                errors = []
                provider = Gtk.CssProvider()
                provider.connect('parsing-error', lambda _p, _sec, err: errors.append(err.message))
                provider.load_from_data(css.encode('utf-8'))
                self.assertEqual(errors, [], '%s: %s' % (spec, css))


class FontCssTest(unittest.TestCase):
    """CSS 字型序列化（不需要 PyGObject／GTK，所有環境皆可執行）"""

    def test_quotes_spaces_and_digits(self):
        from zhterm.fonts import format_font_css
        css = format_font_css(family='Courier 10 Pitch', size=12 * 1024)
        self.assertEqual(css, '.zh-font { font-family: "Courier 10 Pitch"; font-size: 12pt; }\n')

    def test_multiple_families_and_escaping(self):
        from zhterm.fonts import format_font_css
        css = format_font_css(family='Noto Sans Mono CJK TC, A"B\\C\nD, , Monospace')
        self.assertEqual(css, '.zh-font { font-family: "Noto Sans Mono CJK TC", "A\\"B\\\\C D", "Monospace"; }\n')

    def test_weight_rounding_for_gtk322(self):
        from zhterm.fonts import format_font_css
        for raw, expected in [(380, 400), (350, 400), (1000, 900), (50, 100), (700, 700)]:
            css = format_font_css(weight=raw)
            self.assertEqual(css, '.zh-font { font-weight: %d; }\n' % expected, raw)

    def test_size_units_style_stretch_variant(self):
        from zhterm.fonts import format_font_css
        css = format_font_css(
            selector='.custom',
            family='Noto Sans Mono CJK TC',
            size=int(13.5 * 1024),
            size_absolute=True,
            style='italic',
            stretch='condensed',
            variant='small-caps',
            weight=600,
        )
        self.assertEqual(
            css,
            '.custom { font-family: "Noto Sans Mono CJK TC"; font-style: italic; '
            'font-variant: small-caps; font-stretch: condensed; font-weight: 600; font-size: 13.5px; }\n',
        )

    def test_empty_returns_empty_string(self):
        from zhterm.fonts import format_font_css
        self.assertEqual(format_font_css(), '')
        self.assertEqual(format_font_css(family=' , ', size=0, style='invalid', variant='all-small-caps',
                                         stretch='unknown'), '')


if __name__ == '__main__':
    unittest.main()
