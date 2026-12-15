# 變更記錄

## 1.0.0

- 第一版：GTK 3 + VTE 終端機，內建注音（大千，整句選字）、拼音（整句轉換、簡拼）、倉頡（萬用字元）
- `Shift+Space` 依序切換：中(注音) → 中(拼音) → 中(倉頡) → 英（可用 `cycle_order` 自訂）
- 中文標點：`Ctrl+'` 、 `Ctrl+,` ， `Ctrl+.` 。 `Ctrl+;` ；，`Shift+/` ？ `Shift+;` ： `Shift+1` ！
- 中文模式下數字鍵盤一律輸出數字，不受 NumLock 影響
- 分頁、複製貼上、字型縮放、右鍵選單、選字學習
- 純 Python（相容 RHEL 8 內建的 Python 3.6），`make install` 安裝，完全離線
