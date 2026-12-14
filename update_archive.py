#!/usr/bin/env python3
"""游资席位档案每日更新：读取当日龙虎榜JSON，滚动更新 seat_archive.json。

用法: python3 update_archive.py [YYYYMMDD]（缺省为今天）
- 非交易日或当日无数据文件时直接退出（由调用方保证只在交易日有数据时运行）
- 更新内容：新席位建卡、老席位追加上榜记录、重算30天滚动统计、补算T-1席位次日溢价
- 输出JSON小结（含新增席位、风格变化），供调用方汇报
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta

import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVE = os.path.join(BASE, "seat_archive.json")
SEATS_JSON = os.path.join(BASE, "seats.json")
DATA_DIR = os.path.join(BASE, "data")
ROLL_DAYS = 30


def norm(n):
    # 注意：不要去掉“分公司”——否则“国泰海通上海分公司”会误匹配所有国泰海通上海系席位
    return re.sub(r"证券|股份有限公司|证券营业部|交易单元\(.*\)", "", n)


def load_yz():
    if not os.path.exists(SEATS_JSON):
        return {}
    seats_map = json.load(open(SEATS_JSON, encoding="utf-8"))
    norm2yz = {}
    for yz, info in seats_map.items():
        if yz.startswith("_"):
            continue
        for s in info["席位"]:
            norm2yz[norm(s)] = {"游资": yz, "级别": info["级别"], "风格": info["风格"]}
    return norm2yz


def match_yz(sname, norm2yz):
    ns = norm(sname)
    for k, v in norm2yz.items():
        if k and (k in ns or ns in k):
            return v
    return None


def main():
    date = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%Y%m%d")
    iso = f"{date[:4]}-{date[4:6]}-{date[6:8]}"
    data_path = os.path.join(DATA_DIR, f"{date}.json")
    if not os.path.exists(data_path):
        print(json.dumps({"ok": False, "reason": f"无当日数据文件 {date}.json"}))
        return
    lhb = json.load(open(data_path, encoding="utf-8"))
    if not lhb.get("trading_day") or not lhb.get("count"):
        print(json.dumps({"ok": True, "trading_day": False, "date": date}))
        return

    archive = json.load(open(ARCHIVE, encoding="utf-8")) if os.path.exists(ARCHIVE) else {
        "updated_at": iso, "seat_count": 0, "seats": {}}
    norm2yz = load_yz()
    seats = archive["seats"]

    new_seats, touched = [], set()
    cutoff = (datetime.strptime(iso, "%Y-%m-%d") - timedelta(days=ROLL_DAYS)).strftime("%Y-%m-%d")

    for st in lhb["stocks"]:
        code, name = str(st["代码"]), st["名称"]
        for e in st["席位"]:
            if "席位" not in e:
                continue
            sname = e["席位"]
            rec = seats.get(sname)
            if rec is None:
                m = match_yz(sname, norm2yz)
                rec = {
                    "席位名": sname,
                    "游资归属": m["游资"] if m else "未知",
                    "归属证据等级": "C-公开可验证" if m else "未评定",
                    "级别": m["级别"] if m else "未知",
                    "风格定性": m["风格"] if m else "待定",
                    "上榜记录": [], "次日平均溢价_pct": None,
                }
                seats[sname] = rec
                new_seats.append(sname)
            # 同一席位同一股票同一天去重
            if not any(r["日期"] == iso and r["代码"] == code for r in rec["上榜记录"]):
                rec["上榜记录"].append({
                    "日期": iso, "代码": code, "名称": name,
                    "买入_元": e["买入"], "卖出_元": e["卖出"],
                    "净额_元": round(e["净额"], 2),
                })
            touched.add(sname)

    # 滚动30天统计
    for sname in touched:
        rec = seats[sname]
        recs = [r for r in rec["上榜记录"] if r["日期"] >= cutoff]
        rec["近30天上榜次数"] = len(recs)
        rec["近30天净买入_万元"] = round(sum(r["净额_元"] for r in recs) / 10000, 1)
        rec["最近上榜日期"] = max(r["日期"] for r in recs)
        days = len({r["日期"] for r in rec["上榜记录"]})
        rec["统计窗口"] = f"{min(r['日期'] for r in rec['上榜记录'])}起（{days}天）"

    # 补算次日溢价：用当日 overview 的"上榜后1日"给 T-1 的净买入席位记分
    try:
        import akshare as ak
        prev = (datetime.strptime(iso, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y%m%d")
        d = ak.stock_lhb_detail_em(start_date=prev, end_date=prev)
        prem = {}
        for _, r in d.iterrows():
            v = pd.to_numeric(pd.Series([r["上榜后1日"]]), errors="coerce").iloc[0]
            if v == v:
                prem.setdefault(str(r["代码"]), float(v))
        prem_iso = f"{prev[:4]}-{prev[4:6]}-{prev[6:8]}"
        updated_prem = 0
        for rec in seats.values():
            vals = [prem[r["代码"]] for r in rec["上榜记录"]
                    if r["日期"] == prem_iso and r["净额_元"] > 0 and r["代码"] in prem]
            if vals:
                old = rec["上榜记录"]
                # 滚动平均：保留历史均值与样本数
                n_old = rec.get("_prem_n", 0)
                m_old = rec["次日平均溢价_pct"] or 0
                n_new = n_old + len(vals)
                rec["次日平均溢价_pct"] = round(
                    (m_old * n_old + sum(vals)) / n_new, 2)
                rec["_prem_n"] = n_new
                updated_prem += 1
    except Exception as e:
        updated_prem = f"跳过（{e}）"

    # 落盘（保留 _prem_n 供下次滚动平均）
    archive["updated_at"] = iso
    archive["seat_count"] = len(seats)
    json.dump(archive, open(ARCHIVE, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # 小结供汇报
    known_new = [s for s in new_seats if seats[s]["游资归属"] != "未知"]
    print(json.dumps({
        "ok": True, "date": date,
        "seat_count": len(seats),
        "new_seats": len(new_seats),
        "new_seats_known": known_new,
        "new_seats_sample": new_seats[:5],
        "touched": len(touched),
        "premium_updated": updated_prem,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
