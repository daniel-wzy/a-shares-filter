# A股扫描器

基于技术指标的A股每日信号扫描工具。

A daily signal scanner for Chinese A-share stocks based on technical indicators.

---

## 功能 / Features

- 管理自选股（添加 / 删除，自动验证代码）
- 每日扫描信号：**买入** / **卖出**
- 基于三大指标： KDJ DEADCROSS · BULLISH DIVERGENCE  · ZIG
- 信号逻辑：2个及以上买入指标触发 → 买入；2个及以上卖出指标触发 → 卖出
- 显示最后扫描时间

---

Manage your watchlist (add/delete with validation), scan daily signals (BUY/SELL) using LDZN, MABS, and BS indicators. A signal is shown only when 2 or more indicators agree.

---

## 安装 / Installation

```bash
pip install -r requirements.txt
```

## 运行 / Run

```bash
python main.py
```

---

## 免责声明 / Disclaimer

仅供参考，不构成任何投资建议。  
For reference only. Not financial advice.

---

## 作者 / Author

[[@daniel-wzy](https://github.com/daniel-wzy)](https://github.com/daniel-wzy)
