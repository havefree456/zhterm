# zhterm：內建中文輸入法的終端機

不需要在作業系統安裝中文輸入法（fcitx、ibus 中文引擎），直接在終端機裡輸入繁體中文。
適合 RHEL 8 等沒有中文輸入法、又無法連網安裝套件的封閉環境。

- **注音**：標準（大千）鍵盤排列，整句智慧選字，**操作方式比照微軟注音**
  （詞庫與選字演算法來自小麥注音）
- **拼音**：漢語拼音，不需打聲調，**比照微軟／搜狗拼音**（選完即上屏、單按中文標點、`Enter` 送出原始英文、支援簡拼）
- **倉頡**：倉頡碼（來自 Unicode Unihan），**比照傳統微軟倉頡**（按空白鍵查字、無重碼直接上屏、有重碼翻頁），`*` 為萬用字元
- 切換鍵與微軟注音相同：**單按 `Shift` 切換中／英**、`Shift+Space` 切換全形／半形
- **組字區與候選字顯示在視窗下方的狀態列**；中文、符號、數字依序放在組字區，按 `Enter` 才送給程式
- 符號規則與微軟注音相同：**`Ctrl`+符號才是中文符號**（例如 `Ctrl+,` → ，、`Ctrl+[` → 【）
- **分頁**（可重新命名）、**設定視窗**（字型、顏色、游標、快捷鍵、輸入法選項）
- 除了輸入法與終端機的快速鍵，**其他按鍵組合都照常交給程式**（AI 助理等命令列工具的快捷鍵可以正常使用）
- 詞庫全部內建，**完全離線**；純 Python 程式，**不需要編譯**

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

從 [Releases](https://github.com/havefree456/zhterm/releases) 下載 `zhterm-1.5.0.zip`，
複製到 RHEL 機器上解壓：

```bash
unzip zhterm-1.5.0.zip
# 沒有 unzip 指令時，可用系統內建的 Python 解壓：
# /usr/libexec/platform-python -m zipfile -e zhterm-1.5.0.zip .
```

然後：

```bash
cd zhterm-1.5.0
make check                      # 檢查執行環境並執行測試

make install PREFIX=~/.local    # 只安裝給自己，不需要 root
```

安裝後在終端機執行 `~/.local/bin/zhterm &`，或從 GNOME 應用程式選單開啟「中文終端機」。
已安裝舊版時，直接用同樣的 `PREFIX` 再安裝一次即可升級。

執行 `zhterm` 出現 `can't open file '~/.local/lib/zhterm/zhterm-run.py'` 時：這是 1.2.1 以前的版本在
zsh、tcsh 或加了引號（`PREFIX="~/.local"`）安裝時的問題，用新版重新安裝即可；
舊版可改用 `make install PREFIX=$HOME/.local` 重新安裝。

移除：

```bash
make uninstall PREFIX=~/.local
```

移除時不會刪除設定檔與選字學習記錄（見下方「設定」）。

## 使用 csh／tcsh

RHEL 的 `csh` 就是 tcsh，zhterm 可以直接使用（新分頁沿用目前目錄、Tab 補完、指令歷史、關閉前確認都正常）。

- 安裝：`make install PREFIX=~/.local` 在 csh 中也可以用（tcsh 不會展開 `PREFIX=~/...` 裡的 `~`，Makefile 會自行處理）。
- **語系**：如果 `~/.cshrc`（或 `~/.tcshrc`、`~/.login`）裡有 `setenv LANG C` 或 `setenv LC_ALL C`
  （EDA 工具環境常見），在 tcsh 提示字元打的中文會變成亂碼。這是 tcsh 本身的行為，MATE Terminal、GNOME Terminal 也一樣。
  請改成：

  ```csh
  setenv LANG C
  setenv LC_CTYPE en_US.UTF-8    # 只影響文字編碼；訊息、排序、數字格式仍是 C
  ```

  使用 `setenv LC_ALL C` 時，`LC_ALL` 會蓋過 `LC_CTYPE`，請改用上面的兩行。
  zhterm 啟動時若發現這種設定，會在狀態列提醒；`zhterm --check` 也會列出。

## 切換輸入模式（比照微軟注音）

| 按鍵 | 功能 |
| --- | --- |
| 單按 `Shift` | 切換中／英（切回中文時使用上次的輸入法） |
| `Shift+Space` | 切換全形／半形 |
| `Ctrl+Shift+Space` | 切換輸入法：注音 → 拼音 → 倉頡 |
| 右下角模式標籤／滑鼠右鍵選單 | 直接選擇輸入法、全形／半形 |

中文模式時游標會變成橘色，右下角顯示「中·注音」等目前模式；全形時會加上「全形」。
全形模式下英數字與符號會輸出全形字元（例如 `ab1` → ａｂ１）。

**注音只輸入中文**（不論 Caps Lock 有沒有開、有沒有按 `Shift`，字母鍵一律當成注音鍵）；**倉頡**同樣把大寫字母當成字根。
**拼音**依微軟／搜狗拼音習慣，允許輸入任意英文字母（例如 `git`、`GitHub`），按 `Enter` 或單按 `Shift` 切英文時直接送出原始英文字母。

## 組字區（下方狀態列）

組字中的文字與候選字都顯示在視窗下方的狀態列，不會蓋住終端機的內容；按 `Tab` 展開的候選字表格浮在終端機左下角。
注音的組字區規則依 Windows 11 微軟注音實測結果（拼音與倉頡改為選完即直接上屏，不留在組字區）：

- **注音**：中文、符號、數字依序放在組字區，不會因為打了標點或數字就把前面的中文送出；按 `Enter` 才一起送給程式
  （送出後再按一次 `Enter` 才會執行指令）；切換成英文時沒打完的注音直接刪掉，已組好的字留在組字區
- **拼音**：全部音節選完即直接送出；單按標點自動轉換並輸出中文標點；切換成英文時送出已選字＋原始英文字母
- **倉頡**：按空白鍵查字，無重碼直接送出；有重碼彈出候選窗，選完直接送出；切換成英文時清除未完字碼
- 組字區超過設定的字數（預設 20）時，自動送出最前面的字
- 組字中按 `Ctrl`、`Alt` 組合鍵（例如 `Ctrl+C`）：先送出組字內容，再交給程式；`Tab`（候選字視窗沒開時）或 `Shift+Tab` 同樣先送出再交給程式

## 符號輸入

注音與倉頡比照微軟注音：**用 `Ctrl` 打出來的才是中文符號**，不按 `Ctrl` 的符號為半形（全形模式時為全形）。
拼音依原生微軟／搜狗拼音習慣：**單按標點即輸出中文標點**（例如 `nihao,` → `你好，`；數字後的 `.` `,` 維持半形）。

| 按鍵 | 輸出 | 按鍵 | 輸出 |
| --- | --- | --- | --- |
| `Ctrl+,` | ， | `Ctrl+Shift+;`（`:`） | ： |
| `Ctrl+.` | 。 | `Ctrl+Shift+/`（`?`） | ？ |
| `Ctrl+;` | ； | `Ctrl+Shift+1`（`!`） | ！ |
| `Ctrl+'` | 、 | `` Ctrl+Shift+` ``（`~`） | ～（蚯蚓號） |
| `Ctrl+[` | 【 | `Ctrl+Shift+9` `0`（`(` `)`） | （ ） |
| `Ctrl+]` | 】 | `Ctrl+Shift+,` `.`（`<` `>`） | 《 》 |
| `Ctrl+Shift+[`（`{`） | ｛ | `Ctrl+Shift+]`（`}`） | ｝ |

- 左欄與 `Ctrl+Shift+; / 1 [ ]` 為微軟注音實測的結果；～（）《》微軟注音沒有輸出，zhterm 另外加上。
- 中文符號一律放進組字區（組字區空的時候也一樣，按 `Enter` 送出）。
- 中文模式下 `Ctrl+[`（在終端機中等同 Esc）、`Ctrl+]` 會輸出【】。在 vim 等程式中需要 Esc 時，請按 `Esc` 鍵或先切換成英文。
- 其他 `Ctrl`+符號（`Ctrl+-`、`Ctrl+/`、`Ctrl+\` 等）微軟注音不處理，zhterm 也照常交給程式（例如 `Ctrl+_` 復原）。
- 想要不按 `Ctrl` 也輸出中文標點（例如 `Shift+,` → ，，1.2 版以前的行為），在設定中開啟「不按 Ctrl 的標點也輸出中文標點」。

特殊輸入：

| 按鍵 | 輸出 |
| --- | --- |
| `` ` `` + 符號鍵 | 對應的全形符號（例如 `` `, `` → ，、`` `[ `` → 「、`` `? `` → ？） |
| `` ` `` + `U` + Unicode 碼 + 空白鍵 | 該字元（例如 `` `U4e00 `` 空白 → 一） |
| `` ` `` + `B` + Big5 碼 | 該字元（例如 `` `BA440 `` → 一） |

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
| `Enter` | 把組字區送給程式（再按一次 Enter 才會執行指令） |
| `Backspace` / `Delete` | 刪除注音符號或字 |
| `Esc` | 清除整個組字區 |
| 大寫字母（Caps Lock 或 `Shift`） | 與小寫相同，照樣當成注音鍵 |
| 數字鍵盤（NumLock 開啟） | 數字與運算符號（依序放進組字區）；NumLock 關閉時為方向鍵，與英文模式相同 |

候選字是**游標後面那個字**（游標在最後時為最後一個字）；選字後游標會移到下一個字，方便連續修改。

候選字（狀態列中橫排；`Tab` 展開成表格）：

| 按鍵 | 功能 |
| --- | --- |
| `↓` / `↑` | 移動反白 |
| 空白鍵 / `PageDown` | 下一頁 |
| `PageUp` | 上一頁 |
| `Tab` / `→` | 展開成表格檢視（一次顯示多頁） |
| `1`–`9` | 選字 |
| `Enter` | 選擇反白的字 |
| `Esc` | 關閉候選字 |

候選字的最後一個是注音本身（例如 ㄓㄨㄥ），需要輸入注音符號時可以選它。

**關聯詞**（預設關閉，在設定中開啟；微軟注音中這也是要在設定裡開啟的選項）：
從候選字選字後，會顯示可以接在後面的詞（例如選「好」之後顯示 像、的、不容易…），
按 `Shift` + 數字選取，空白鍵換頁，按其他鍵則關閉並照常輸入。

範例：`5j/ jp6` → 中文、`su3cl3` → 你好。

## 拼音（比照微軟／搜狗拼音）

| 按鍵 | 功能 |
| --- | --- |
| `a`–`z` / `A`–`Z` | 拼音（ü 用 `v`，例如 `lv`、`nve`）或直接輸入英文（例如 `git`、`GitHub`） |
| `'` | 音節分隔，例如 `xi'an` |
| 空白鍵 | 選擇反白的候選（全部音節選完立即上屏；無候選字時送出原始英文＋空白） |
| `1`–`9` | 選字；只選前面一段時，剩下的拼音會繼續轉換，全部選完立即上屏 |
| `↑` `↓` | 移動反白 |
| `-` `=` / `←` `→` / `PageUp` `PageDown` | 上一頁／下一頁 |
| `Tab` | 展開候選表格 |
| `Enter` | 送出原始英文字母（與微軟／搜狗拼音相同） |
| 單按標點符號 | 自動轉換未選拼音並輸出中文標點（例如 `nihao,` → `你好，`；數字後的 `.` `,` 維持半形） |
| 單按 `Shift` 切英文 | 直接送出已選字＋原始英文字母 |
| `Backspace` | 刪除字母；已選的前半段會還原成拼音重新選 |
| `Esc` | 取消 |

## 倉頡（比照傳統微軟倉頡）

```
 a日 b月 c金 d木 e水 f火 g土 h竹 i戈 j十 k大 l中 m一
 n弓 o人 p心 q手 r口 s尸 t廿 u山 v女 w田 x難 y卜
```

| 按鍵 | 功能 |
| --- | --- |
| `a`–`y` | 倉頡碼（最多五碼；大寫字母同樣當成字根） |
| `*` | 萬用字元，例如 `a*r` |
| 空白鍵 | 查詢字碼（無重碼直接上屏；有重碼開啟候選視窗，再按空白鍵翻下一頁） |
| `1`–`9` / `Enter` | 選字並直接上屏 |
| 候選窗開啟時直接打下一字根 | 自動送出反白的字，並開始輸入下一字 |
| `↑` `↓` | 移動反白 |
| `-` `=` / `←` `→` / `PageUp` `PageDown` | 換頁 |
| `Tab` | 展開候選表格 |
| `Backspace` | 候選窗開啟時先關閉並保留字碼；否則刪一碼 |
| `Esc` | 清除 |

## 分頁

- 分頁列右邊的 **＋** 或 `Ctrl+Shift+T` 開新分頁；分頁上的 **×**、按中鍵或 `Ctrl+Shift+W` 關閉
- **在分頁上按兩下**、分頁的右鍵選單或 `Ctrl+Shift+R` **重新命名**；名稱可以用 zhterm 的輸入法打中文，
  留空則恢復使用程式設定的標題
- `Ctrl+PageUp` / `Ctrl+PageDown` 切換分頁（與 MATE Terminal 相同；只有一個分頁時照常交給程式），也可以拖曳分頁調整順序
- 分頁中還有程式在執行（例如 `sleep`、`vim`）時，關閉分頁或視窗前會先確認（可在設定中關閉）

## 設定

按狀態列右下角的 ⚙、滑鼠右鍵選單的「設定…」或 `Ctrl+Shift+P` 開啟設定視窗，按「確定」後立即套用並儲存：

| 分頁 | 項目 |
| --- | --- |
| 外觀 | 字型與大小（等寬字型）、配色（深色、淺色、Solarized…）、文字與背景顏色、游標形狀與閃爍、新視窗大小、分頁列 |
| 終端機 | 捲動緩衝行數、自動捲動、Shell、響鈴、選取時自動複製、關閉前確認、Shift+Enter 換行、系統輸入功能 |
| 輸入法 | 啟動時的模式、單按 Shift 切換、使用的輸入法與切換順序、每頁候選字數、組字區字數、關聯詞、選字學習、中文標點 |
| 快捷鍵 | 所有終端機與輸入法快速鍵（按兩下後按下新的組合鍵；Backspace 清除） |

設定存在 `~/.config/zhterm/zhterm.conf`，也可以直接編輯（範例：安裝目錄中的 `zhterm.conf.example`，
例如 `/usr/local/lib/zhterm/zhterm.conf.example`）。手動編輯時，註解要寫在單獨一行（以 `#` 開頭）。
選字學習記錄存在 `~/.local/share/zhterm/userdict.json`，可在設定或右鍵選單清除。同時開了好幾個 zhterm 時，
學習記錄會互相合併，在一個視窗學到的字詞，切換到其他視窗後也會生效。

**字型**：終端機把每個英數字排在固定寬度的格子裡，只能使用英數字等寬的字型；Droid Sans 等比例字型會擠在一起
（MATE Terminal 也一樣）。設定視窗依實際的英數字寬度只列出等寬字型，含中文的 Noto Sans Mono CJK TC、
WenQuanYi Micro Hei Mono 也會列出。設定檔中的字型不是等寬字型時，啟動時會在狀態列提醒，`zhterm --check` 也會列出。

## 快捷鍵

預設值如下，都可以在設定的「快捷鍵」中修改：

| 按鍵 | 功能 |
| --- | --- |
| `Ctrl+Shift+C` / `Ctrl+Shift+V` | 複製／貼上 |
| `Ctrl+Shift+T` / `Ctrl+Shift+W` | 新分頁／關閉分頁 |
| `Ctrl+Shift+N` | 新視窗 |
| `Ctrl+PageDown` / `Ctrl+PageUp` | 下一個／上一個分頁（只有一個分頁時交給程式） |
| `Ctrl+Shift+R` | 重新命名分頁 |
| `Ctrl+=` / `Ctrl+數字鍵盤+` | 放大字型 |
| `Ctrl+數字鍵盤-` | 縮小字型 |
| `Ctrl+0` | 還原字型大小 |
| `Ctrl+滑鼠滾輪` | 放大／縮小字型 |
| `Ctrl+Shift+P` | 開啟設定 |
| `Shift+Space` / `Ctrl+Shift+Space` | 切換全形／半形、切換輸入法 |
| 滑鼠右鍵 | 複製、貼上、選擇輸入法、分頁、設定 |

中文模式下 `Ctrl`+符號鍵優先輸出中文符號（例如 `Ctrl+=` 不是放大字型），英文模式下才是快捷鍵。

### 其他快捷鍵照常交給程式

除了輸入法的按鍵與上表的快捷鍵，其他按鍵組合都原樣交給終端機裡的程式（shell、vim、AI 助理等命令列工具），
與 RHEL 的 GNOME Terminal 送出的內容相同。預設快捷鍵只使用「程式本來就分不出差別」的組合：
例如 `Ctrl+Shift+C` 與 `Ctrl+C` 送給程式的內容相同、`Ctrl+=` 送出的就是 `=`，所以不會讓程式少收到任何快捷鍵。

- `Ctrl+-`／`Ctrl+_`（復原）交給程式。
- `Shift+Tab`、`Ctrl+Shift+Tab`、`Ctrl+Tab` 一律交給程式（與 MATE Terminal 相同）。Claude Code 等命令列工具用 `Shift+Tab`
  切換 mode，一般終端機中 `Ctrl+Shift+Tab` 送出的內容與 `Shift+Tab` 相同，所以兩種按法都可以。
- 透過遠端桌面（VNC 等）操作時，遠端桌面送出 `Shift+Tab` 的方式會讓程式只收到 Tab（其他終端機也一樣）；
  zhterm 會辨識這種情況並還原成 `Shift+Tab`，也不會誤判成單按 Shift 而切換中／英。
- 透過某些遠端桌面連線時，NumLock 燈亮的情況下，數字鍵盤送來的是主鍵盤的數字（`zhterm --debug-keys` 顯示
  `1`、硬體碼 10，而不是 `KP_1`），zhterm 無法與主鍵盤的數字分辨，中文模式下會被當成注音（例如 `1` → ㄅ）。
  這時請關掉 NumLock 燈（送來的會是 `KP_1`，中文模式下輸出數字），或切換成英文。
- GTK／ibus 的 `Ctrl+Shift+U`（Unicode 輸入）、`Ctrl+Shift+E`（表情符號）會吃掉之後的按鍵，讓程式收不到快捷鍵，
  zhterm 預設關閉這個功能（設定「使用系統的輸入功能」）。
- `Shift+PageUp`／`Shift+PageDown`／`Shift+Home`／`Shift+End`：一般畫面用來捲動；全螢幕程式（vim、less 等）中交給程式。
- **`Shift+Enter` 換行**：終端機（VTE，與 GNOME Terminal、MATE Terminal 相同）把按鍵轉成字元送給程式時，
  `Shift+Enter`、`Ctrl+Enter` 與 `Enter` 送出的都是 Enter（CR），程式分辨不出來。zhterm 預設把 `Shift+Enter` 改成送出
  `Ctrl+J`（換行字元 LF），ChipAgents 等命令列工具會換行而不送出；在 shell 中 `Ctrl+J` 與 `Enter` 相同，照常執行指令。
  組字區有內容時，`Shift+Enter` 與 `Enter` 一樣只送出組字內容。不想要這個行為時，可以在設定關閉「Shift+Enter 送出 Ctrl+J」
  （設定檔 `shift_enter_newline = false`）。`Ctrl+Enter` 仍與 `Enter` 相同；也可以改按 `Alt+Enter` 或 `Ctrl+J`。
- **只按修飾鍵的快捷鍵**（例如 ChipAgents 只按 `Shift+Ctrl` 切換 mode）：終端機不會送出任何字元，程式是直接向
  X 視窗系統查詢鍵盤狀態，並用環境變數 `WINDOWID` 確認焦點在自己的終端機上。zhterm 與 MATE Terminal、xterm 一樣
  設定 `WINDOWID`，這類快捷鍵可以正常使用（需要 X11 桌面）。
- 想確認某個按鍵 zhterm 如何處理，可以用 `zhterm --debug-keys` 啟動，每個按鍵的處理過程會顯示在啟動它的終端機。

指令列參數：

```bash
zhterm                      # 開啟預設 shell
zhterm -w /tmp              # 指定起始目錄
zhterm -e top               # 執行指定的程式
zhterm --check              # 顯示執行環境資訊
zhterm --debug-keys         # 顯示每個按鍵的處理過程（排查快捷鍵問題用）
```

## 與微軟注音的差異

- 依一般使用經驗，微軟注音在 Caps Lock 開著或按 `Shift`+字母時會打出英文大寫；zhterm 依需求改為**中文模式只輸入中文**，
  大寫字母照樣當成注音／拼音／倉頡的按鍵。
- 微軟注音的組字區顯示在游標處；zhterm 依需求顯示在視窗下方的狀態列，候選字在狀態列中橫排。
- `` Ctrl+Shift+` `` `9` `0` `,` `.` 在微軟注音沒有輸出；zhterm 輸出 ～（）《》。
- 微軟官方文件只說明 `Tab`／`→` 會展開成表格檢視，沒有說明表格中的操作；zhterm 的表格檢視中
  `↑` `↓` 一次移動一列（一頁）、`←` `→` 移動一格，可能與微軟注音略有不同。
- 官方文件沒有說明的細節（例如組字中 `Esc`、選字後游標位置），是依微軟注音的一般使用經驗與實測實作。
- 微軟注音可設定「自動將中文模式中的按鍵順序變更為英數字元」，zhterm 沒有這個功能。

## 限制

- 需要圖形桌面（GNOME 等）。純文字主控台或 SSH 連線中無法使用，因為一般終端機無法分辨
  單按 `Shift`、`Shift+Space` 與 `Space`、`Ctrl+,` 與 `,`。
- 只有在 zhterm 視窗內能輸入中文，其他程式不受影響。

## 開發

```bash
make test     # 單元測試（輸入法引擎、整句轉換、拼音切分、倉頡查詢、符號輸入、設定檔）
make run      # 不安裝，直接從原始碼執行
make dist     # 打包成 zhterm-1.5.0.zip
```

```
zhterm/app.py           終端機視窗、分頁、按鍵處理、狀態列的組字／候選字顯示
zhterm/proc.py          分頁程序偵測與終止（不依賴 GTK）
zhterm/keystate.py      單按 Shift 切換與遠端桌面 Shift+按鍵還原狀態機（不依賴 GTK）
zhterm/settings.py      設定視窗
zhterm/fonts.py         終端機字型檢查（依實際的英數字寬度判斷等寬字型）
zhterm/config.py        設定檔（所有選項與快捷鍵的定義）與選字學習記錄
zhterm/ime/             輸入法引擎（不依賴 GTK，可單獨測試）
  base.py                 三種輸入法共用的組字區規則（符號、數字、切換英文）
  dictionary.py           詞庫查詢、整句轉換（最佳路徑）、關聯詞、選字學習
  zhuyin.py pinyin.py cangjie.py   各輸入法的組字狀態機
  special.py              ` 開頭的特殊輸入（全形符號、Unicode、Big5）
  punctuation.py          符號規則（Ctrl+符號 → 中文符號）與全形字元對照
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
