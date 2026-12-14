#!/usr/bin/env python3
"""抓取当日龙虎榜：个股总览 + 每只票的买卖席位明细，存为 JSON。
用法: python3 fetch_lhb.py [YYYYMMDD]（缺省为今天）
非交易日直接输出 trading_day=false 并退出。
"""
import akshare as ak
import json
import os
import sys
from datetime import datetime

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("LHB_DATA_DIR", os.path.join(BASE_DIR, "data"))


def main():
    date = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%Y%m%d")

    # 交易日判断
    try:
        cal_fn = getattr(ak, "calendar_trade_date_hist_sina", None) or ak.tool_trade_date_hist_sina
        cal = cal_fn()
        trading_dates = set(cal["trade_date"].astype(str).str.replace("-", ""))
    except Exception as e:
        print(json.dumps({"ok": False, "error": "交易日历获取失败: " + str(e)}))
        return
    if date not in trading_dates:
        print(json.dumps({"ok": True, "trading_day": False, "date": date}))
        return

    overview = ak.stock_lhb_detail_em(start_date=date, end_date=date)
    stocks = []
    for _, row in overview.iterrows():
        code = str(row["代码"])
        try:
            # 买入端 + 卖出端分别抓取，按席位名合并
            merged = {}
            for flag in ("买入", "卖出"):
                d = ak.stock_lhb_stock_detail_em(symbol=code, date=date, flag=flag)
                for _, r in d.iterrows():
                    name = r["交易营业部名称"]
                    e = merged.setdefault(name, {"席位": name, "买入": 0.0, "卖出": 0.0,
                                                 "类型": r["类型"]})
                    b = pd.to_numeric(pd.Series([r["买入金额"]]),
                                      errors="coerce").iloc[0]
                    s = pd.to_numeric(pd.Series([r["卖出金额"]]),
                                      errors="coerce").iloc[0]
                    if b == b:
                        e["买入"] = float(b)
                    if s == s:
                        e["卖出"] = float(s)
            seats = []
            for e in merged.values():
                e["净额"] = e["买入"] - e["卖出"]
                seats.append(e)
            seats.sort(key=lambda x: abs(x["净额"]), reverse=True)
        except Exception as e:
            seats = [{"error": str(e)}]
        stocks.append(
            {
                "代码": code,
                "名称": row["名称"],
                "收盘价": row["收盘价"],
                "涨跌幅": row["涨跌幅"],
                "龙虎榜净买额": row["龙虎榜净买额"],
                "龙虎榜买入额": row["龙虎榜买入额"],
                "龙虎榜卖出额": row["龙虎榜卖出额"],
                "换手率": row["换手率"],
                "流通市值": row["流通市值"],
                "上榜原因": row["上榜原因"],
                "席位": seats,
            }
        )

    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, f"{date}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(
            {"ok": True, "trading_day": True, "date": date,
             "count": len(stocks), "stocks": stocks},
            f, ensure_ascii=False, default=str,
        )
    print(json.dumps({"ok": True, "trading_day": True,
                      "date": date, "count": len(stocks), "saved": path}))


if __name__ == "__main__":
    main()
