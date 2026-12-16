# 變更記錄

## 1.1.1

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
