# 變更記錄

## 1.5.0

- **關閉分頁與視窗時終止分頁內程序**：新增 `zhterm/proc.py`，關閉分頁或視窗時對分頁 session 內的程序群組送出 `SIGHUP` 與 `SIGCONT`（排除 `setsid` 脫離的 daemon 與 zhterm 本身）、主動釋放 PTY master fd、斷開 Python／GObject 循環參考並銷毀元件，以及透過 `GLib.idle_add` 非同步回收子程序避免 zombie。
- **強化關閉前確認與改名分頁列**：
  - 修正 `zhterm -e <cmd>`、`Ctrl+Z` 暫停工作、背景工作（`cmd &`）未觸發 `confirm_close` 的問題，並補上 `spawn_async` callback 記錄 `pid`。
  - 修正 `always_show_tabs = false` 時，改名途中背景分頁結束導致分頁列被隱藏的問題。
- **拼音比照微軟／搜狗拼音**：
  - 空白鍵或 `1`–`9` 選完全部音節後立即上屏，不再留在組字區等 `Enter`。
  - 允許輸入任意英文字母（保留大小寫，如 `git`、`GitHub`、`info`），含無法切分字元時不顯示拼湊的中文候選；`Enter` 與單按 `Shift` 切英文直接送出原始英文字母。
  - 依原生習慣單按標點符號（`,` `.` `?` `!` `:` `;` 等）自動轉換前置拼音並輸出中文標點（數字後的 `.` `,` 維持半形）。
- **倉頡比照傳統微軟倉頡**：
  - 改為按空白鍵才查字（僅查完全符合或 `*` 萬用字元，不再自動混入前綴補完）；無重碼直接上屏，有重碼開啟候選視窗（再按空白鍵翻下一頁，`1`–`9`／`Enter` 選字直接上屏）。
  - 候選視窗開啟時直接打下一字根會自動送出反白字並開始下一字；`Backspace` 先關閉候選窗並保留字碼以便補碼。
- **輸入法互動細節修復**：
  - 候選視窗開啟時，數字鍵盤 `1`–`9` 可直接選字（注音關聯詞視窗不搶數字鍵盤）。
  - 注音關聯詞移除誤導的藍色反白。
  - `` ` `` 特殊輸入支援右側數字鍵盤輸入 `` `U `` / `` `B `` 碼、拒收 ASCII 控制字元、保留既有組字預覽，並於按 `Ctrl`/`Alt`/`Tab`/`Shift+Tab`/功能鍵取消時先送出既有組字。
  - 候選視窗開啟時 `Shift+Tab` 改為先送出組字再交給程式；未開候選窗時 `Shift+PageUp`／`PageDown`／`Home`／`End` 交給 VTE 捲動。
- **相容 GTK 3.22 字型套用**：新增 `format_font_css()` 與 `font_desc_to_css()`（字型名稱加雙引號、字重四捨五入為 100–900 整百數），改由獨立 `Gtk.CssProvider`（`.zh-font`）統一套用狀態列與候選表格字型，取代已棄用的 `override_font()`，並關閉 `Gtk.FontButton` 的 `use-font` 以避免含數字／空白的字型名稱引發內部 CSS 解析警告。

## 1.4.0

- **`Shift+Enter` 換行**：終端機把按鍵轉成字元送給程式時，`Shift+Enter` 與 `Enter` 送出的都是 Enter（CR），
  ChipAgents 等命令列工具分辨不出來（MATE Terminal 也一樣）。zhterm 現在把 `Shift+Enter` 改成送出 `Ctrl+J`（換行字元 LF），
  這些工具會換行而不送出；在 shell 中 `Ctrl+J` 與 `Enter` 相同。組字區有內容時，`Shift+Enter` 與 `Enter` 一樣只送出組字內容。
  可在設定關閉（「Shift+Enter 送出 Ctrl+J」，設定檔 `[terminal] shift_enter_newline`）。
- **刪除「中文模式下數字鍵盤一律輸出數字（不受 NumLock 影響）」選項**（設定檔 `numpad_digits`，舊設定檔中的這一行會被忽略）：
  NumLock 關閉時把方向鍵轉成數字只在中文模式有效，英文模式與其他程式仍是方向鍵，無法真正解決 NumLock 的問題。
  現在 NumLock 關閉時，數字鍵盤在中、英文模式都是方向鍵與 Home／End／PageUp／PageDown／Delete（組字中與一般按鍵相同，
  用來移動游標、刪字）；NumLock 開啟時，中文模式下數字鍵盤照常輸出數字與運算符號（與微軟注音相同）。
  透過某些遠端桌面連線時，NumLock 燈亮的數字鍵盤送來的是主鍵盤的數字，zhterm 無法分辨；README 說明改用的方式。
- **修正：選字學習對詞無效**：例如打「矩陣乘法」轉成「矩陣成法」（其實是「成」＋「法」兩個單字），選了詞「乘法」後，
  下次仍是「矩陣成法」。學到的詞沿用詞庫中第一個詞的分數，輸給拆開的單字；現在學過的詞一定會贏過同一段讀音的其他切法
  （與前後文組成其他詞的比較不受影響，例如「完成法律」）。注音、拼音都已修正。
- **修正：同時開了好幾個 zhterm 時學習記錄會被蓋掉**：每個 zhterm 是獨立的程式，原本只在啟動時讀一次學習記錄，
  存檔時用自己的內容整個覆蓋。現在存檔時與檔案內容合併，視窗取得焦點時也會載入其他 zhterm 新學到的字詞。
- **修正：字型選擇與比例字型**：設定視窗原本依 fontconfig 的標記列出「等寬字型」，但 Droid Sans 家族中有一個檔案標成等寬，
  整個家族被當成等寬字型列出，選了之後英數字擠在一起；反而含中文的 Noto Sans Mono CJK TC、WenQuanYi Micro Hei Mono 等
  沒有列出。現在依實際的英數字寬度判斷。設定檔中的字型不是等寬字型時，啟動時在狀態列提醒（`zhterm --check` 也會列出）；
  狀態列放不下的訊息，滑鼠移上去可以看完整內容，啟動時的長訊息也不會再把新視窗撐寬。

## 1.3.2

- **遠端桌面與 Shift 狀態機**：
  - 強化遠端桌面（VNC／RDP）的 `Shift+Tab` 還原：支援按住 `Shift` 連按多次 `Tab`、關閉「單按 Shift 切換中／英」、
    長按 `Shift` 超過 1 秒、`Ctrl+Shift+Tab`、`Tab` 先放開再按回 `Shift` 等情況，並涵蓋 `Shift+PageUp`／`PageDown`／`Home`／`End`／`Insert` 等鍵。
  - 修正 Windows 遠端桌面按住 `Shift` 產生的自動重複按鍵、同時按住左右 `Shift`、視窗失焦與 `Print`／`XF86*` 按鍵導致的誤觸或卡住。
  - 修正 X11／遠端桌面環境中 `Super` 鍵只帶 `MOD4_MASK` 時無法被快捷鍵或輸入法修飾鍵辨識的問題。
- **終端機、分頁與設定視窗**：
  - 修正切換或關閉分頁後焦點未回到終端機；修正右鍵選單開著時分頁結束導致 `ime_target` 卡進失效輸入框，以及改名框取代選取文字、重複開啟、背景分頁候選表顯示問題。
  - 修正 `` ` `` 特殊輸入中按 `Ctrl+Shift+C` 誤傳 `Ctrl+C` 給程式，以及單一分頁時按 `Ctrl+PageDown`／`Ctrl+PageUp` 狀態列殘留 `` `▏ ``。
  - 修正右鍵選單與中鍵貼上未先送出組字內容、`scroll_on_keystroke = false` 未生效、工作目錄被刪除後開新分頁失敗、右鍵選單與多視窗計時器／非強制設定視窗未清理、連點狀態列／分頁標籤重複觸發，以及啟動提醒互相覆蓋與顏色設定失敗 fallback 問題。
  - 設定視窗強化快捷鍵驗證（擋掉無修飾鍵、單獨 `Shift+可見字元` 與衝突快捷鍵，支援 `Super`）、配色預設與顏色選擇同步；支援 `Shell` 開頭展開 `~`、新增 `CONFIG_VERSION = 2`（保留手動改回 `Ctrl+Tab`）、損壞設定檔與 `userdict.json` 防呆，以及多進程獨立暫存檔原子存檔。
- **輸入法與 `csh`／`tcsh`**：
  - 修正注音游標在多字詞中間按 `↑` 第一下無反應、句中輸入未完成注音按 `Enter` 送出字序與畫面不一致，以及關聯詞超過組字區長度上限的問題。
  - 拼音、倉頡與注音關聯詞補上 `Tab` 展開候選表格；拼音加上音節數與字母數上限（`MAX_SEGS = 20`、`MAX_RAW = 60`）。
  - 英文模式下組字區仍有未送出內容時，按 `↓`／`↑`／`F1`–`F12`／`Insert`（中文模式按 `F1`–`F12`／`Insert` 亦同）改為先送出再交給程式。
  - `csh`／`tcsh` 檢查支援 `unsetenv`、存在 `~/.tcshrc` 時改提示修改 `~/.tcshrc`，且 `zhterm --check` 會檢查設定檔中指定的 `shell`。

## 1.3.1

- **修正：透過遠端桌面（VNC 等）操作時，`Shift+Tab` 沒有作用，而且輸入法會「閃一下」（切換兩次中／英）**：
  遠端桌面送出 `Shift+Tab` 時，會在同一瞬間「放開 Shift、按下 Tab、再按回 Shift」，程式收到的是沒有 Shift 的 Tab
  （MATE Terminal 也一樣），zhterm 還把自動放開與按回的 Shift 當成單按 Shift。現在 zhterm 會辨識這種情況：
  不切換中／英，並把那個 Tab 還原成 `Shift+Tab`，Claude Code 等命令列工具可以用 `Shift+Tab` 切換 mode。
  另外，其他鍵還按著時按下的 Shift 不算單按
- **修正：Claude Code 等命令列工具的 mode 切換（`Shift+Tab`）在開了兩個以上分頁時常常沒反應**：
  一般終端機中 `Ctrl+Shift+Tab` 送出的內容與 `Shift+Tab` 相同，但 1.3.0 把 `Ctrl+Shift+Tab`、`Ctrl+Tab` 拿來切換分頁，
  只有一個分頁時才交給程式。切換分頁改為與 MATE Terminal 相同的 `Ctrl+PageUp`／`Ctrl+PageDown`
  （只有一個分頁時照常交給程式），`Ctrl+Tab`、`Ctrl+Shift+Tab` 一律交給程式。
  用 1.3.0 的設定視窗存過設定的，舊的預設值會自動改成新的預設值。

## 1.3.0

組字區與符號規則比照 Windows 11 微軟注音實測結果：

- **組字區與候選字移到視窗下方的狀態列**，不再浮在終端機上；`Tab` 展開的候選字表格浮在終端機左下角，
  不會改變終端機大小
- **中文、符號、數字依序放在組字區**，不會因為打了標點或數字就把前面的中文送出，按 `Enter` 才送出；
  組字區空的時候，不按 Ctrl 的符號與數字鍵盤的數字直接輸出（與微軟注音相同）
- **切換成英文時，沒打完的注音直接刪掉**（不再打出 ㄨㄣ 等注音符號）；已組好的字留在組字區，
  接著打的英文也依序放進組字區，按 `Enter` 一起送出。倉頡同樣刪掉沒打完的字碼；拼音的字母當成英文保留
- **符號規則與微軟注音相同：只有 `Ctrl`+符號才是中文符號**，不按 Ctrl 的符號為半形（例如 `Shift+,` → `<`）。
  新增 `Ctrl+[` `]` → 【】、`Ctrl+Shift+[` `]` → ｛｝、`` Ctrl+Shift+` `` → ～、`Ctrl+Shift+9` `0` → （）、
  `Ctrl+Shift+,` `.` → 《》。舊版行為可在設定中開啟「不按 Ctrl 的標點也輸出中文標點」
- 打符號時，沒打完的注音被刪掉（與微軟注音相同）
- 拼音、倉頡：選好的字留在組字區，按 `Enter` 才送出

分頁：

- 分頁列一律顯示，有 **＋** 新分頁按鈕、每個分頁有 **×** 關閉按鈕，按中鍵也可以關閉
- **重新命名分頁**：在分頁上按兩下、分頁右鍵選單或 `Ctrl+Shift+R`；名稱可以用 zhterm 的輸入法打中文
- 預設名稱為「終端機 1」等，程式設定標題後顯示程式的標題
- 分頁中還有程式在執行時，關閉分頁或視窗前先確認

設定：

- **設定視窗**（狀態列的 ⚙、右鍵選單或 `Ctrl+Shift+P`）：字型與大小、配色、文字與背景顏色、
  游標形狀與閃爍、視窗大小、分頁列、捲動緩衝行數、自動捲動、Shell、響鈴、選取時自動複製、關閉前確認、
  系統輸入功能、輸入法各項選項，以及所有快捷鍵
- 快捷鍵可以自訂（設定檔 `[shortcuts]` 區段）
- 新增設定：`cursor_shape`、`cursor_blink`、`audible_bell`、`scroll_on_output`、`scroll_on_keystroke`、
  `copy_on_select`、`always_show_tabs`、`confirm_close`、`chinese_punctuation_without_ctrl`；
  移除 `full_width_punctuation`

其他：

- **修正：ChipAgents 等程式「只按 `Shift+Ctrl`」的快捷鍵沒有作用**：這類快捷鍵不會送出字元，程式直接向 X 查詢鍵盤狀態，
  再用環境變數 `WINDOWID` 確認焦點在自己的終端機上。zhterm 原本沒有設定 `WINDOWID`；現在與 MATE Terminal、xterm 相同。
  給程式的環境變數也改成與 MATE Terminal 一致（不再設定 `TERM_PROGRAM=zhterm`；原本沒有 `GTK_IM_MODULE` 時不帶這個變數）
- csh／tcsh：設定檔用 `setenv LANG C`／`setenv LC_ALL C` 時，tcsh 打中文會變成亂碼（tcsh 本身的行為）。
  zhterm 啟動時與 `zhterm --check` 會提醒加上 `setenv LC_CTYPE en_US.UTF-8`；README 新增「使用 csh／tcsh」說明
- 設定中的 Shell 可以帶參數（例如 `/bin/tcsh -l`）；Shell 或 `-e` 的指令不存在時，顯示錯誤訊息而不是直接關閉
- 新增 `zhterm --debug-keys`：顯示每個按鍵的處理過程，用來排查快捷鍵問題
- 修正：在 zsh、tcsh 下執行 `make install PREFIX=~/.local`，或寫成 `PREFIX="~/.local"` 時，
  `~` 沒有被展開，執行 `zhterm` 出現 `can't open file '~/.local/lib/zhterm/zhterm-run.py'`，
  應用程式選單的「中文終端機」也開不起來。Makefile 現在會自行展開 `~`，並把 `PREFIX` 轉成絕對路徑。

## 1.2.1

- **中文模式只輸入中文**：Caps Lock 開著或按 `Shift` 打的大寫字母，照樣當成注音／拼音／倉頡的按鍵，不再輸出英文字母
- 拼音：`Enter` 改為送出轉換後的中文（原本送出英文字母）
- 拼音：不接受組不成拼音的字母（例如以 `i`、`u`、`v` 開頭），避免英文字母被當成結果送出

**除了輸入法用的快捷鍵，其他按鍵組合都照常交給終端機裡的程式**（例如 AI 助理等命令列工具）：

- 修正：按 `Ctrl+Shift+U` 或 `Ctrl+Shift+E` 之後，按鍵全部被吃掉、程式收不到任何快捷鍵（看起來像當掉）。
  原因是 GTK／ibus 的 Unicode／表情符號輸入功能；zhterm 本身就是輸入法，改為預設關閉
  （新設定 `[terminal] system_input_method`，終端機裡執行的程式不受影響）。
  `Ctrl+Shift+F`、`Ctrl+Shift+G`、`Ctrl+Shift+H`、`Ctrl+Shift+數字`、`Ctrl+Shift+Enter` 等也恢復正常。
- `Ctrl+-`／`Ctrl+_`（復原）交給程式，不再縮小字型；縮小字型改用 `Ctrl+數字鍵盤-` 或 `Ctrl+滑鼠滾輪`
- `Ctrl+PageUp`／`Ctrl+PageDown` 交給程式，不再切換分頁；切換分頁改用 `Ctrl+Tab`／`Ctrl+Shift+Tab`
- 中文模式：`Ctrl+Shift+[` `]` `\`（送出 Esc、`^]`、`^\`）交給程式，不再轉成『』｜

## 1.1.0

注音輸入法的操作改為比照微軟注音（依微軟官方文件「Microsoft 繁體中文 IME」）：

- 切換鍵：**單按 `Shift` 切換中／英**、`Shift+Space` 切換全形／半形、`Ctrl+Shift+Space` 切換注音／拼音／倉頡
- 全形模式：英數字與符號輸出全形字元
- 候選字視窗改為直式：`↓` 開啟、`↑` 不開視窗直接換字；視窗中 `↓` `↑` 移動、空白鍵下一頁、
  `Tab`／`→` 展開成表格、數字或 `Enter` 選字
- 候選字的最後一個為注音本身
- 候選字改為游標後面那個字，選字後游標移到下一個字
- `Esc` 清除整個組字區
- 關聯詞（選字後顯示接續的詞，`Shift`+數字選取；設定 `associated_phrases = true` 開啟）
- `` ` `` 特殊輸入：`` ` `` + 符號 → 全形符號、`` ` ``U + Unicode 碼、`` ` ``B + Big5 碼
- `Ctrl` + 符號輸出全形符號（終端機控制鍵 `Ctrl+[` 等除外）
- 設定：新增 `shift_toggle`、`associated_phrases`；`cycle_order` 改為 `Ctrl+Shift+Space` 的順序

## 1.0.0

- 第一版：GTK 3 + VTE 終端機，內建注音（大千，整句選字）、拼音（整句轉換、簡拼）、倉頡（萬用字元）
- `Shift+Space` 依序切換：中(注音) → 中(拼音) → 中(倉頡) → 英（可用 `cycle_order` 自訂）
- 中文標點：`Ctrl+'` 、 `Ctrl+,` ， `Ctrl+.` 。 `Ctrl+;` ；，`Shift+/` ？ `Shift+;` ： `Shift+1` ！
- 中文模式下數字鍵盤一律輸出數字，不受 NumLock 影響
- 分頁、複製貼上、字型縮放、右鍵選單、選字學習
- 純 Python（相容 RHEL 8 內建的 Python 3.6），`make install` 安裝，完全離線
