# zhterm：內建中文輸入法的終端機

不需要在作業系統安裝中文輸入法（fcitx、ibus 中文引擎），直接在終端機裡輸入繁體中文。
適合 RHEL 8 等沒有中文輸入法、又無法連網安裝套件的封閉環境。

- **注音**：標準（大千）鍵盤排列，整句智慧選字（詞庫與選字演算法來自小麥注音）
- **拼音**：漢語拼音，不需打聲調，支援整句轉換與簡拼（例如 `zgr` → 中國人）
- **倉頡**：倉頡碼（來自 Unicode Unihan），`*` 為萬用字元
- `Shift+Space` 依序切換：中(注音) → 中(拼音) → 中(倉頡) → 英
- 詞庫全部內建，**完全離線**；純 Python 程式，**不需要編譯**
- 組字文字顯示在游標位置，候選字顯示在下方的浮動視窗

## 系統需求

RHEL 8 GNOME 桌面環境預設就有以下元件（gnome-terminal 也是用同樣的終端機元件）：

| 套件 | 用途 |
| --- | --- |
| `python3-gobject` | Python 的 GTK 繫結 |
| `gtk3` | 視窗介面 |
| `vte291` | 終端機元件 |
| `make` | 安裝 |

可以用 `rpm -q python3-gobject gtk3 vte291 make` 確認。程式使用 RHEL 8 內建的
`/usr/libexec/platform-python`（Python 3.6），不需要另外安裝 Python。

## 安裝

從 [Releases](https://github.com/havefree456/zhterm/releases) 下載 `zhterm-1.0.0.zip`，
複製到 RHEL 機器上解壓：

```bash
unzip zhterm-1.0.0.zip
# 沒有 unzip 指令時，可用系統內建的 Python 解壓：
# /usr/libexec/platform-python -m zipfile -e zhterm-1.0.0.zip .
```

然後：

```bash
cd zhterm-1.0.0
make check                      # 檢查執行環境並執行測試

sudo make install               # 安裝到 /usr/local（所有使用者可用）
# 或
make install PREFIX=~/.local    # 只安裝給自己，不需要 root
```

安裝後在終端機執行 `zhterm`，或從 GNOME 應用程式選單開啟「中文終端機」。

移除：

```bash
sudo make uninstall             # 或 make uninstall PREFIX=~/.local
```

移除時不會刪除設定檔與選字學習記錄（見下方「設定」）。

## 輸入法操作

| 按鍵 | 功能 |
| --- | --- |
| `Shift+Space` | 依序切換：中(注音) → 中(拼音) → 中(倉頡) → 英 → 中(注音) … |
| 右下角模式標籤／滑鼠右鍵選單 | 直接選擇輸入法 |
| 數字鍵盤 | 中文模式下一律輸出數字，**不受 NumLock 影響** |

中文模式時游標會變成橘色，右下角顯示「中·注音」等目前模式。

### 中文標點（三種輸入法通用）

| 按鍵 | 輸出 |
| --- | --- |
| `Ctrl+'` | 、 |
| `Ctrl+,` | ， |
| `Ctrl+.` | 。 |
| `Ctrl+;` | ； |
| `Shift+/` | ？ |
| `Shift+;` | ： |
| `Shift+1` | ！ |

組字中按下會先送出組字內容，再輸入標點。

### 注音

```
 1ㄅ 2ㄉ 3ˇ 4ˋ 5ㄓ 6ˊ 7˙ 8ㄚ 9ㄞ 0ㄢ -ㄦ
  qㄆ wㄊ eㄍ rㄐ tㄔ yㄗ uㄧ iㄛ oㄟ pㄣ
   aㄇ sㄋ dㄎ fㄑ gㄕ hㄘ jㄨ kㄜ lㄠ ;ㄤ
    zㄈ xㄌ cㄏ vㄒ bㄖ nㄙ mㄩ ,ㄝ .ㄡ /ㄥ
```

| 按鍵 | 功能 |
| --- | --- |
| 空白鍵 | 一聲；沒有注音時開啟候選字 |
| `3` `4` `6` `7` | 三聲、四聲、二聲、輕聲 |
| `Enter` | 把組字內容送給 shell（再按一次 Enter 才會執行指令） |
| `↓` 或 空白鍵 | 開啟游標前那個字（詞）的候選字 |
| `←` `→` `Home` `End` | 在組字區內移動，修改中間的字 |
| 候選窗中：`1`–`9` | 選字 |
| 候選窗中：`←` `→` / `↑` `↓` / 空白鍵 | 移動反白／換頁／下一頁 |
| `Backspace` / `Delete` | 刪除注音符號或字 |
| `Esc` | 清除注音；再按一次清除整個組字區 |
| 大寫英文字母 | 直接輸入英文 |

範例：`5j/ jp6` → 中文、`su3cl3` → 你好。

### 拼音

| 按鍵 | 功能 |
| --- | --- |
| `a`–`z` | 拼音（ü 用 `v`，例如 `lv`、`nve`） |
| `'` | 音節分隔，例如 `xi'an` |
| 空白鍵 | 選擇反白的候選（第一個通常是整句） |
| `1`–`9` | 選字；只選前面一段時，剩下的拼音會繼續轉換 |
| `-` `=` / `↑` `↓` | 上一頁／下一頁 |
| `←` `→` | 移動反白 |
| `Enter` | 直接送出英文字母（中英夾雜時很方便） |
| `Esc` | 取消 |

### 倉頡

```
 a日 b月 c金 d木 e水 f火 g土 h竹 i戈 j十 k大 l中 m一
 n弓 o人 p心 q手 r口 s尸 t廿 u山 v女 w田 x難 y卜
```

| 按鍵 | 功能 |
| --- | --- |
| `a`–`y` | 倉頡碼（最多五碼） |
| `*` | 萬用字元，例如 `a*r` |
| 空白鍵 / `Enter` | 選擇反白的字 |
| `1`–`9` | 選字 |
| `-` `=` / `↑` `↓` | 換頁 |

### 組字中按其他按鍵

- `Ctrl`、`Alt` 組合鍵（例如 `Ctrl+C`、`Ctrl+A`）：先送出組字內容，再交給 shell
- `Tab`：先送出組字內容，再交給 shell（指令補完）

## 終端機快速鍵

| 按鍵 | 功能 |
| --- | --- |
| `Ctrl+Shift+C` / `Ctrl+Shift+V` | 複製／貼上 |
| `Ctrl+Shift+T` | 新分頁 |
| `Ctrl+Shift+W` | 關閉分頁 |
| `Ctrl+Shift+N` | 新視窗 |
| `Ctrl+PageUp` / `Ctrl+PageDown` | 切換分頁 |
| `Ctrl+=` / `Ctrl+-` / `Ctrl+0` | 放大／縮小／還原字型 |
| 滑鼠右鍵 | 複製、貼上、選擇輸入法、新分頁 |

指令列參數：

```bash
zhterm                      # 開啟預設 shell
zhterm -w /tmp              # 指定起始目錄
zhterm -e top               # 執行指定的程式
zhterm --check              # 顯示執行環境資訊
```

## 設定

設定檔為 `~/.config/zhterm/zhterm.conf`（可省略）。範例在安裝目錄的
`zhterm.conf.example`（例如 `/usr/local/lib/zhterm/zhterm.conf.example`）：

```ini
[terminal]
font = Monospace 12
columns = 100
rows = 30
scrollback = 10000
shell =
background = #1e1e1e
foreground = #d4d4d4

[ime]
# 啟動時的模式：off（英）、zhuyin、pinyin、cangjie
startup_mode = off
# Shift+Space 的切換順序
cycle_order = zhuyin, pinyin, cangjie, off
full_width_punctuation = true
candidates_per_page = 9
learning = true
zhuyin_max_length = 20
# 中文模式下數字鍵盤一律輸出數字
numpad_digits = true
```

註解要寫在單獨一行（以 `#` 開頭），不能寫在設定值的後面。

例如只想在注音和英文之間切換：`cycle_order = zhuyin, off`。

選字學習記錄存在 `~/.local/share/zhterm/userdict.json`，可在右鍵選單清除。

## 限制

- 需要圖形桌面（GNOME 等）。純文字主控台或 SSH 連線中無法使用，因為一般終端機無法分辨
  `Shift+Space` 與 `Space`、`Ctrl+,` 與 `,`。
- 只有在 zhterm 視窗內能輸入中文，其他程式不受影響。

## 開發

```bash
make test     # 單元測試（輸入法引擎、整句轉換、拼音切分、倉頡查詢）
make run      # 不安裝，直接從原始碼執行
make dist     # 打包成 zhterm-1.0.0.zip
```

```
zhterm/app.py           終端機視窗、按鍵處理、組字／候選字顯示
zhterm/config.py        設定檔與選字學習記錄
zhterm/ime/             輸入法引擎（不依賴 GTK，可單獨測試）
  dictionary.py           詞庫查詢、整句轉換（最佳路徑）、選字學習
  zhuyin.py pinyin.py cangjie.py   各輸入法的組字狀態機
  punctuation.py          全形標點對照
data/                   詞庫（注音／拼音、倉頡）
tests/                  單元測試
tools/mkdist.py         產生發布用的 zip（make dist）
```

`data/` 內的詞庫與 [vscode-chinese-ime](https://github.com/havefree456/vscode-chinese-ime) 相同，
由該專案的 `tools/build-dict.js` 從上游資料產生。

## 詞庫來源與授權

- 程式碼：MIT License
- 注音／拼音詞庫：[小麥注音輸入法](https://github.com/openvanilla/McBopomofo)（MIT License）
- 倉頡碼：[Unicode Unihan Database](https://www.unicode.org/charts/unihan.html)（Unicode License v3）

詳見 `THIRD_PARTY_NOTICES.md`。
