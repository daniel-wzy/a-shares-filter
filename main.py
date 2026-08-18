"""
A股扫描器 — A-share daily signal scanner
Author: Daniel Wan | GitHub: danielwan (placeholder, update before publish)
"""
from __future__ import annotations
import sys, os, json, threading
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QListWidgetItem, QPushButton, QLineEdit, QLabel,
    QMessageBox, QDialog, QDialogButtonBox, QTextEdit, QSplitter,
    QFrame, QStatusBar
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QUrl
from PyQt5.QtGui import QFont, QColor, QDesktopServices, QCursor

# ── Config ────────────────────────────────────────────────────────────────────
GITHUB_USERNAME = "daniel-wzy"
WATCHLIST_PATH  = Path(__file__).parent / "watchlist.json"

# ── Watchlist helpers ─────────────────────────────────────────────────────────
def load_watchlist() -> list[dict]:
    if WATCHLIST_PATH.exists():
        with open(WATCHLIST_PATH, "r") as f:
            return json.load(f).get("stocks", [])
    return []

def save_watchlist(stocks: list[dict]) -> None:
    with open(WATCHLIST_PATH, "w") as f:
        json.dump({"stocks": stocks}, f, indent=2, ensure_ascii=False)

# ── Worker thread ─────────────────────────────────────────────────────────────
class ScanWorker(QThread):
    result_ready = pyqtSignal(dict)
    finished     = pyqtSignal()

    def __init__(self, stocks: list[dict]):
        super().__init__()
        self.stocks = stocks

    def run(self):
        from scanner import scan_stock
        for s in self.stocks:
            res = scan_stock(s["code"], s["yf_symbol"])
            self.result_ready.emit(res)
        self.finished.emit()

# ── Validate worker ───────────────────────────────────────────────────────────
class ValidateWorker(QThread):
    done = pyqtSignal(str, object)   # (code, yf_symbol or None)

    def __init__(self, code: str):
        super().__init__()
        self.code = code

    def run(self):
        from scanner import validate_stock
        sym = validate_stock(self.code)
        self.done.emit(self.code, sym)

# ── About dialog ──────────────────────────────────────────────────────────────
class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关于")
        self.setMinimumWidth(320)
        layout = QVBoxLayout(self)

        title = QLabel("A股扫描器")
        title.setFont(QFont("", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        desc = QLabel("基于技术指标的A股每日信号扫描工具\nLDZN · MABS · BS 三大指标系统")
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)
        layout.addWidget(desc)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Sunken)
        layout.addWidget(sep)

        author_label = QLabel("开发者")
        author_label.setFont(QFont("", 10, QFont.Bold))
        layout.addWidget(author_label)

        gh_link = QLabel(f'<a href="https://github.com/{GITHUB_USERNAME}">@{GITHUB_USERNAME}</a>')
        gh_link.setOpenExternalLinks(True)
        gh_link.setTextFormat(Qt.RichText)
        layout.addWidget(gh_link)

        notice = QLabel("⚠️ 仅供参考，不构成投资建议")
        notice.setAlignment(Qt.AlignCenter)
        notice.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(notice)

        btn = QDialogButtonBox(QDialogButtonBox.Ok)
        btn.accepted.connect(self.accept)
        layout.addWidget(btn)

# ── Main Window ───────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("A股扫描器")
        self.setMinimumSize(720, 480)
        self.stocks = load_watchlist()
        self._scan_worker   = None
        self._valid_worker  = None
        self._setup_ui()
        self._refresh_watchlist()

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        # ── Top bar ──
        top = QHBoxLayout()
        title_lbl = QLabel("A股扫描器")
        title_lbl.setFont(QFont("", 16, QFont.Bold))
        top.addWidget(title_lbl)
        top.addStretch()
        about_btn = QPushButton("关于")
        about_btn.setFixedWidth(60)
        about_btn.clicked.connect(self._show_about)
        top.addWidget(about_btn)
        root.addLayout(top)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Sunken)
        root.addWidget(sep)

        # ── Main splitter ──
        splitter = QSplitter(Qt.Horizontal)

        # ── Left: watchlist panel ──
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 8, 0)

        wl_label = QLabel("自选股")
        wl_label.setFont(QFont("", 12, QFont.Bold))
        left_layout.addWidget(wl_label)

        self.wl_list = QListWidget()
        self.wl_list.setMinimumWidth(140)
        left_layout.addWidget(self.wl_list)

        add_row = QHBoxLayout()
        self.add_input = QLineEdit()
        self.add_input.setPlaceholderText("股票代码")
        self.add_input.setMaxLength(6)
        self.add_input.returnPressed.connect(self._add_stock)
        add_row.addWidget(self.add_input)
        self.add_btn = QPushButton("添加")
        self.add_btn.setFixedWidth(52)
        self.add_btn.clicked.connect(self._add_stock)
        add_row.addWidget(self.add_btn)
        left_layout.addLayout(add_row)

        self.del_btn = QPushButton("删除所选")
        self.del_btn.clicked.connect(self._delete_stock)
        left_layout.addWidget(self.del_btn)

        splitter.addWidget(left)

        # ── Right: results panel ──
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 0, 0, 0)

        res_label = QLabel("扫描结果")
        res_label.setFont(QFont("", 12, QFont.Bold))
        right_layout.addWidget(res_label)

        self.result_list = QListWidget()
        self.result_list.setFont(QFont("Courier", 13))
        right_layout.addWidget(self.result_list)

        self.last_scan_lbl = QLabel("最后扫描: —")
        self.last_scan_lbl.setStyleSheet("color: gray; font-size: 11px;")
        right_layout.addWidget(self.last_scan_lbl)

        self.scan_btn = QPushButton("开始扫描")
        self.scan_btn.setFixedHeight(40)
        self.scan_btn.setFont(QFont("", 13, QFont.Bold))
        self.scan_btn.clicked.connect(self._start_scan)
        right_layout.addWidget(self.scan_btn)

        splitter.addWidget(right)
        splitter.setSizes([180, 520])
        root.addWidget(splitter)

        # ── Status bar ──
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("就绪")

    # ── Watchlist ops ──
    def _refresh_watchlist(self):
        self.wl_list.clear()
        for s in self.stocks:
            self.wl_list.addItem(s["code"])

    def _add_stock(self):
        code = self.add_input.text().strip()
        if not code:
            return
        if not code.isdigit() or len(code) != 6:
            QMessageBox.warning(self, "格式错误", "请输入6位股票代码（如：688090）")
            return
        if any(s["code"] == code for s in self.stocks):
            QMessageBox.information(self, "已存在", f"{code} 已在自选股中")
            return

        self.add_btn.setEnabled(False)
        self.add_input.setEnabled(False)
        self.status.showMessage(f"正在验证 {code}…")

        self._valid_worker = ValidateWorker(code)
        self._valid_worker.done.connect(self._on_validate_done)
        self._valid_worker.start()

    def _on_validate_done(self, code: str, yf_symbol):
        self.add_btn.setEnabled(True)
        self.add_input.setEnabled(True)
        if yf_symbol is None:
            self.status.showMessage("就绪")
            QMessageBox.warning(self, "验证失败", f"找不到股票代码 {code}，请检查后重试")
            return
        self.stocks.append({"code": code, "yf_symbol": yf_symbol})
        save_watchlist(self.stocks)
        self._refresh_watchlist()
        self.add_input.clear()
        self.status.showMessage(f"已添加 {code}（{yf_symbol}）")

    def _delete_stock(self):
        selected = self.wl_list.currentRow()
        if selected < 0:
            QMessageBox.information(self, "提示", "请先选择要删除的股票")
            return
        code = self.stocks[selected]["code"]
        reply = QMessageBox.question(self, "确认删除", f"删除 {code}？",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.stocks.pop(selected)
            save_watchlist(self.stocks)
            self._refresh_watchlist()
            self.status.showMessage(f"已删除 {code}")

    # ── Scan ops ──
    def _start_scan(self):
        if not self.stocks:
            QMessageBox.information(self, "提示", "自选股为空，请先添加股票")
            return
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("扫描中…")
        self.result_list.clear()
        self.status.showMessage(f"正在扫描 {len(self.stocks)} 支股票…")

        self._scan_worker = ScanWorker(self.stocks)
        self._scan_worker.result_ready.connect(self._on_result)
        self._scan_worker.finished.connect(self._on_scan_done)
        self._scan_worker.start()

    def _on_result(self, res: dict):
        if res.get("error"):
            return  # silently skip errors
        if res["result"] is None:
            return  # no signal — don't show
        item = QListWidgetItem()
        code  = res["code"]
        label = "买入" if res["result"] == "BUY" else "卖出"
        item.setText(f"{code}   {label}")
        if res["result"] == "BUY":
            item.setForeground(QColor("#00c853"))  # green
        else:
            item.setForeground(QColor("#ff1744"))  # red
        self.result_list.addItem(item)

    def _on_scan_done(self):
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("开始扫描")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.last_scan_lbl.setText(f"最后扫描: {now}")
        count = self.result_list.count()
        if count == 0:
            self.status.showMessage("扫描完成 — 今日无信号")
            no_sig = QListWidgetItem("今日无信号")
            no_sig.setForeground(QColor("gray"))
            self.result_list.addItem(no_sig)
        else:
            self.status.showMessage(f"扫描完成 — {count} 支有信号")

    # ── About ──
    def _show_about(self):
        dlg = AboutDialog(self)
        dlg.exec_()


# ── Entry ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("A股扫描器")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())
