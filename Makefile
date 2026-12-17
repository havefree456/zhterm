# zhterm：內建中文輸入法（注音／拼音／倉頡）的終端機
#
#   make check                      檢查執行環境並執行測試
#   sudo make install               安裝到 /usr/local
#   make install PREFIX=~/.local    安裝到自己的家目錄（不需要 root）
#   make uninstall                  移除（PREFIX 要與安裝時相同）
#   make run                        不安裝，直接從原始碼執行
#
# 純 Python 程式，不需要編譯；執行時需要 RHEL 8 GNOME 桌面內建的
# python3-gobject、gtk3、vte291（gnome-terminal 也使用這些元件）。

VERSION  := 1.3.2
PREFIX   ?= /usr/local
# PREFIX=~/.local 在 zsh、tcsh 或加了引號時，~ 不會被 shell 展開；這裡自行展開並轉成絕對路徑，
# 否則啟動程式與選單捷徑裡會寫入字面上的 ~，執行時找不到檔案
override PREFIX := $(abspath $(patsubst ~/%,$(HOME)/%,$(patsubst ~,$(HOME),$(PREFIX))))
DESTDIR  ?=
BINDIR   := $(PREFIX)/bin
PKGDIR   := $(PREFIX)/lib/zhterm
APPSDIR  := $(PREFIX)/share/applications

# 找一個能匯入 gi（PyGObject）的 Python；RHEL 8 優先使用系統內建的 platform-python
PYTHON ?= $(shell for p in /usr/libexec/platform-python python3; do \
	if command -v $$p >/dev/null 2>&1 && $$p -c 'import gi' >/dev/null 2>&1; then command -v $$p; exit 0; fi; \
	done)

SOURCES := zhterm-run.py $(wildcard zhterm/*.py) $(wildcard zhterm/ime/*.py)
DATA    := data/bopomofo.txt data/cangjie.txt data/pinyin.json

.PHONY: all check test deps install uninstall run dist clean

all:
	@echo "zhterm $(VERSION)：純 Python 程式，不需要編譯。"
	@echo "  make check                     檢查執行環境並執行測試"
	@echo "  sudo make install              安裝到 $(PREFIX)"
	@echo "  make install PREFIX=~/.local   安裝到家目錄（不需要 root）"

deps:
	@if [ -z "$(PYTHON)" ]; then \
		echo "錯誤：找不到可匯入 gi 的 Python。請確認已安裝 python3-gobject（RHEL 8 GNOME 桌面預設會安裝）。"; \
		echo "      也可以手動指定：make PYTHON=/path/to/python3 ..."; \
		exit 1; \
	fi
	@$(PYTHON) -c 'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("Vte", "2.91"); from gi.repository import Gtk, Vte' 2>/dev/null || { \
		echo "錯誤：$(PYTHON) 無法載入 GTK 3 或 VTE 2.91。"; \
		echo "      需要的套件：python3-gobject gtk3 vte291"; \
		exit 1; }
	@echo "Python：$(PYTHON)"

test:
	@py="$(PYTHON)"; [ -n "$$py" ] || py=$$(command -v /usr/libexec/platform-python || command -v python3); \
	$$py -m unittest discover -s tests

check: deps test
	@$(PYTHON) zhterm-run.py --check

run: deps
	$(PYTHON) zhterm-run.py

install: deps
	install -d $(DESTDIR)$(BINDIR) $(DESTDIR)$(PKGDIR)/zhterm/ime $(DESTDIR)$(PKGDIR)/data $(DESTDIR)$(APPSDIR)
	install -m 644 zhterm-run.py $(DESTDIR)$(PKGDIR)/
	install -m 644 zhterm/*.py $(DESTDIR)$(PKGDIR)/zhterm/
	install -m 644 zhterm/ime/*.py $(DESTDIR)$(PKGDIR)/zhterm/ime/
	install -m 644 $(DATA) $(DESTDIR)$(PKGDIR)/data/
	install -m 644 zhterm.conf.example LICENSE THIRD_PARTY_NOTICES.md $(DESTDIR)$(PKGDIR)/
	sed -e 's|@PYTHON@|$(PYTHON)|g' -e 's|@PKGDIR@|$(PKGDIR)|g' zhterm.in > $(DESTDIR)$(BINDIR)/zhterm
	chmod 755 $(DESTDIR)$(BINDIR)/zhterm
	sed -e 's|@BINDIR@|$(BINDIR)|g' zhterm.desktop.in > $(DESTDIR)$(APPSDIR)/zhterm.desktop
	chmod 644 $(DESTDIR)$(APPSDIR)/zhterm.desktop
	@echo ""
	@echo "已安裝：$(BINDIR)/zhterm"
	@echo "執行 zhterm，或從應用程式選單開啟「中文終端機」。"

uninstall:
	rm -f $(DESTDIR)$(BINDIR)/zhterm $(DESTDIR)$(APPSDIR)/zhterm.desktop
	rm -rf $(DESTDIR)$(PKGDIR)

dist:
	@py="$(PYTHON)"; [ -n "$$py" ] || py=$$(command -v /usr/libexec/platform-python || command -v python3); \
	$$py tools/mkdist.py zhterm-$(VERSION).zip zhterm-$(VERSION) \
		Makefile README.md CHANGELOG.md LICENSE THIRD_PARTY_NOTICES.md zhterm.conf.example \
		zhterm.in zhterm.desktop.in $(SOURCES) $(DATA) tests tools

clean:
	rm -f zhterm-*.zip
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
