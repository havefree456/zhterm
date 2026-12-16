# zhterm：內建中文輸入法的終端機

不需要在作業系統安裝中文輸入法（fcitx、ibus 中文引擎），直接在終端機裡輸入繁體中文。
適合 RHEL 8 等沒有中文輸入法、又無法連網安裝套件的封閉環境。

- **注音**：標準（大千）鍵盤排列，整句智慧選字，**操作方式比照微軟注音**
  （詞庫與選字演算法來自小麥注音）
- **拼音**：漢語拼音，不需打聲調，支援整句轉換與簡拼（例如 `zgr` → 中國人）
- **倉頡**：倉頡碼（來自 Unicode Unihan），`*` 為萬用字元
- 切換鍵與微軟注音相同：**單按 `Shift` 切換中／英**、`Shift+Space` 切換全形／半形
- 詞庫全部內建，**完全離線**；純 Python 程式，**不需要編譯**
- 組字文字顯示在游標位置，候選字顯示在下方的直式浮動視窗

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

從 [Releases](https://github.com/havefree456/zhterm/releases) 下載 `zhterm-1.2.1.zip`，
複製到 RHEL 機器上解壓：

```bash
unzip zhterm-1.2.1.zip
# 沒有 unzip 指令時，可用系統內建的 Python 解壓：
# /usr/libexec/platform-python -m zipfile -e zhterm-1.2.1.zip .
```

然後：

```bash
cd zhterm-1.2.1
make check                      # 檢查執行環境並執行測試

sudo make install               # 安裝到 /usr/local（所有使用者可用）
# 或
make install PREFIX=~/.local    # 只安裝給自己，不需要 root
```

安裝後在終端機執行 `zhterm`，或從 GNOME 應用程式選單開啟「中文終端機」。
已安裝舊版時，直接用同樣的 `PREFIX` 再安裝一次即可升級。

移除：

```bash
sudo make uninstall             # 或 make uninstall PREFIX=~/.local
```

移除時不會刪除設定檔與選字學習記錄（見下方「設定」）。

## 切換輸入模式（比照微軟注音）

| 按鍵 | 功能 |
| --- | --- |
| 單按 `Shift` | 切換中／英（切回中文時使用上次的輸入法） |
| `Shift+Space` | 切換全形／半形 |
| `Ctrl+Shift+Space` | 切換輸入法：注音 → 拼音 → 倉頡 |
| 右下角模式標籤／滑鼠右鍵選單 | 直接選擇輸入法、全形／半形 |
| 數字鍵盤 | 中文模式下一律輸出數字，**不受 NumLock 影響** |

中文模式時游標會變成橘色，右下角顯示「中·注音」等目前模式；全形時會加上「全形」。
全形模式下英數字與符號會輸出全形字元（例如 `ab1` → ａｂ１）。

**中文模式只輸入中文**：不論 Caps Lock 有沒有開、有沒有按 `Shift`，字母鍵一律當成注音／拼音／倉頡的按鍵，
不會打出英文字母。要打英文請先單按 `Shift` 切換成英文。

## 符號輸入（三種輸入法通用，比照微軟注音）

| 按鍵 | 輸出 |
| --- | --- |
| `Ctrl+'` | 、 |
| `Ctrl+,` | ， |
| `Ctrl+.` | 。 |
| `Ctrl+;` | ； |
| `Ctrl+Shift+/`（`?`）、`Ctrl+Shift+;`（`:`）、`Ctrl+Shift+1`（`!`）… | ？ ： ！ 等全形符號 |
| `Shift+/` | ？ |
| `Shift+;` | ： |
| `Shift+1` | ！ |
| `` ` `` + 符號鍵 | 對應的全形符號（例如 `` `, `` → ，、`` `? `` → ？） |
| `` ` `` + `U` + Unicode 碼 + 空白鍵 | 該字元（例如 `` `U4e00 `` 空白 → 一） |
| `` ` `` + `B` + Big5 碼 | 該字元（例如 `` `BA440 `` → 一） |

組字中按下會先送出組字內容，再輸入符號。

終端機裡會送出控制碼的 Ctrl 組合不會被轉成符號，仍照常交給程式：
`Ctrl+[`／`Ctrl+{`（等同 Esc）、`Ctrl+\`／`Ctrl+|`、`Ctrl+]`／`Ctrl+}`、`Ctrl+/`、`Ctrl+-`／`Ctrl+_`（復原）、
`Ctrl+@`、`Ctrl+^`、`` Ctrl+` ``、`Ctrl+~`，以及字型放大用的 `Ctrl+=`。

## 注音（比照微軟注音）

```
 1ㄅ 2ㄉ 3ˇ 4ˋ 5ㄓ 6ˊ 7˙ 8ㄚ 9ㄞ 0ㄢ -ㄦ
  qㄆ wㄊ eㄍ rㄐ tㄔ yㄗ uㄧ iㄛ oㄟ pㄣ
   aㄇ sㄋ dㄎ fㄑ gㄕ hㄘ jㄨ kㄜ lㄠ ;ㄤ
    zㄈ xㄌ cㄏ vㄒ bㄖ nㄙ mㄩ ,ㄝ .ㄡ /ㄥ
```

組字中：

| 按鍵 | 功能 |
| --- | --- |
| 空白鍵 | 一聲；沒有注音符號時開啟候選字視窗 |
| `3` `4` `6` `7` | 三聲、四聲、二聲、輕聲 |
| `↓` | 開啟候選字視窗 |
| `↑` | 不開視窗，直接換成下一個候選字 |
| `←` `→` `Home` `End` | 移動游標，修改中間的字 |
| `Enter` | 把組字內容送給 shell（再按一次 Enter 才會執行指令） |
| `Backspace` / `Delete` | 刪除注音符號或字 |
| `Esc` | 清除整個組字區 |
| 大寫字母（Caps Lock 或 `Shift`） | 與小寫相同，照樣當成注音鍵 |

候選字是**游標後面那個字**（游標在最後時為最後一個字）；選字後游標會移到下一個字，方便連續修改。

候選字視窗（直式）：

| 按鍵 | 功能 |
| --- | --- |
| `↓` / `↑` | 移動反白 |
| 空白鍵 / `PageDown` | 下一頁 |
| `PageUp` | 上一頁 |
| `Tab` / `→` | 展開成表格檢視（一次顯示多頁） |
| `1`–`9` | 選字 |
| `Enter` | 選擇反白的字 |
| `Esc` | 關閉視窗 |

候選字的最後一個是注音本身（例如 ㄓㄨㄥ），需要輸入注音符號時可以選它。

**關聯詞**（預設關閉，設定 `associated_phrases = true` 開啟；微軟注音中這也是要在設定裡開啟的選項）：
從候選字視窗選字後，會顯示可以接在後面的詞（例如選「好」之後顯示 像、的、不容易…），
按 `Shift` + 數字選取，空白鍵換頁，按其他鍵則關閉並照常輸入。

範例：`5j/ jp6` → 中文、`su3cl3` → 你好。

## 拼音

| 按鍵 | 功能 |
| --- | --- |
| `a`–`z` | 拼音（ü 用 `v`，例如 `lv`、`nve`） |
| `'` | 音節分隔，例如 `xi'an` |
| 空白鍵 | 選擇反白的候選（第一個通常是整句） |
| `1`–`9` | 選字；只選前面一段時，剩下的拼音會繼續轉換 |
| `↑` `↓` | 移動反白 |
| `-` `=` / `←` `→` / `PageUp` `PageDown` | 上一頁／下一頁 |
| `Enter` | 送出轉換後的中文 |
| 組不成拼音的字母（例如以 `i` `u` `v` 開頭） | 不接受，狀態列會提示 |
| `Esc` | 取消 |

## 倉頡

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
| `↑` `↓` | 移動反白 |
| `-` `=` / `←` `→` / `PageUp` `PageDown` | 換頁 |

## 組字中按其他按鍵

- `Ctrl`、`Alt` 組合鍵（例如 `Ctrl+C`、`Ctrl+A`）：先送出組字內容，再交給 shell
- `Tab`（候選字視窗沒開時）：先送出組字內容，再交給 shell（指令補完）

## 終端機快速鍵

| 按鍵 | 功能 |
| --- | --- |
| `Ctrl+Shift+C` / `Ctrl+Shift+V` | 複製／貼上 |
| `Ctrl+Shift+T` | 新分頁 |
| `Ctrl+Shift+W` | 關閉分頁 |
| `Ctrl+Shift+N` | 新視窗 |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | 切換分頁（有兩個以上分頁時） |
| `Ctrl+=` / `Ctrl+0` | 放大／還原字型 |
| `Ctrl+數字鍵盤+` / `Ctrl+數字鍵盤-`、`Ctrl+滑鼠滾輪` | 放大／縮小字型 |
| 滑鼠右鍵 | 複製、貼上、選擇輸入法、全形、新分頁 |

### 其他快捷鍵照常交給程式

除了上面的輸入法切換鍵、中文模式的符號鍵，以及這個表格中的終端機快速鍵，其他按鍵組合都原樣交給終端機裡的程式
（shell、vim、AI 助理等命令列工具），與 RHEL 的 GNOME Terminal 送出的內容相同。
終端機快速鍵只使用「程式本來就分不出差別」的組合：例如 `Ctrl+Shift+C` 與 `Ctrl+C` 送給程式的內容相同、
`Ctrl+=` 送出的就是 `=`，所以不會讓程式少收到任何快捷鍵。

- `Ctrl+-`／`Ctrl+_`（復原）、`Ctrl+PageUp`／`Ctrl+PageDown` 交給程式（舊版用來縮小字型、切換分頁）。
- GTK／ibus 的 `Ctrl+Shift+U`（Unicode 輸入）、`Ctrl+Shift+E`（表情符號）會吃掉之後的按鍵，讓程式收不到快捷鍵，
  zhterm 預設關閉這個功能（設定 `system_input_method`）。
- `Shift+PageUp`／`Shift+PageDown`／`Shift+Home`／`Shift+End`：一般畫面用來捲動；全螢幕程式（vim、less 等）中交給程式。
- 終端機（VTE，與 GNOME Terminal 相同）無法分辨 `Shift+Enter`、`Ctrl+Enter` 與 `Enter`，送出的都是 Enter。
  命令列工具要換行而不送出時，通常可以改用 `Alt+Enter` 或 `Ctrl+J`。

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
# 使用系統（GTK／ibus）的輸入功能；預設關閉，見「其他快捷鍵照常交給程式」
system_input_method = false

[ime]
# 啟動時的模式：off（英）、zhuyin、pinyin、cangjie
startup_mode = off
# 單按 Shift 切換中／英
shift_toggle = true
# Ctrl+Shift+Space 切換輸入法的順序（第一個為預設的中文輸入法）
cycle_order = zhuyin, pinyin, cangjie
# 注音選字後顯示關聯詞（Shift+數字選取）
associated_phrases = false
full_width_punctuation = true
candidates_per_page = 9
learning = true
zhuyin_max_length = 20
# 中文模式下數字鍵盤一律輸出數字
numpad_digits = true
```

註解要寫在單獨一行（以 `#` 開頭），不能寫在設定值的後面。

例如只用注音：`cycle_order = zhuyin`（單按 `Shift` 就只在注音和英文之間切換）。

選字學習記錄存在 `~/.local/share/zhterm/userdict.json`，可在右鍵選單清除。

## 與微軟注音的差異

- 依一般使用經驗，微軟注音在 Caps Lock 開著或按 `Shift`+字母時會打出英文大寫；zhterm 依需求改為**中文模式只輸入中文**，
  大寫字母照樣當成注音／拼音／倉頡的按鍵。
- 微軟官方文件只說明 `Tab`／`→` 會展開成表格檢視，沒有說明表格中的操作；zhterm 的表格檢視中
  `↑` `↓` 一次移動一列（一頁）、`←` `→` 移動一格，可能與微軟注音略有不同。
- 官方文件沒有說明的細節（例如組字中 `Esc`、選字後游標位置），是依微軟注音的一般使用經驗實作。
- 微軟注音可設定「自動將中文模式中的按鍵順序變更為英數字元」，zhterm 沒有這個功能。
- 為了不影響終端機操作，部分 Ctrl 組合不轉成全形符號（見上方「符號輸入」）。

## 限制

- 需要圖形桌面（GNOME 等）。純文字主控台或 SSH 連線中無法使用，因為一般終端機無法分辨
  單按 `Shift`、`Shift+Space` 與 `Space`、`Ctrl+,` 與 `,`。
- 只有在 zhterm 視窗內能輸入中文，其他程式不受影響。

## 開發

```bash
make test     # 單元測試（輸入法引擎、整句轉換、拼音切分、倉頡查詢、符號輸入）
make run      # 不安裝，直接從原始碼執行
make dist     # 打包成 zhterm-1.2.1.zip
```

```
zhterm/app.py           終端機視窗、按鍵處理、組字／候選字顯示
zhterm/config.py        設定檔與選字學習記錄
zhterm/ime/             輸入法引擎（不依賴 GTK，可單獨測試）
  dictionary.py           詞庫查詢、整句轉換（最佳路徑）、關聯詞、選字學習
  zhuyin.py pinyin.py cangjie.py   各輸入法的組字狀態機
  special.py              ` 開頭的特殊輸入（全形符號、Unicode、Big5）
  punctuation.py          全形標點與全形字元對照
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
