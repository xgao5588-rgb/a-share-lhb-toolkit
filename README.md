# A股龙虎榜工具包 · a-share-lhb-toolkit

抓取 A 股每日龙虎榜（个股总览 + 每只上榜股的买卖席位明细），并滚动维护一份
游资席位档案：新席位建卡、30 天滚动统计、次日溢价补算。

> A small toolkit for China's A-share "Dragon-Tiger List" (龙虎榜, the daily
> exchange disclosure of top brokerage seats behind abnormal price moves):
> fetch the daily list with per-seat buy/sell detail, and maintain a rolling
> archive of brokerage-seat behaviour.

## 功能

- **交易日判断**：非交易日直接返回 `trading_day=false`，方便定时任务调用
- **双边席位合并**：买入端与卖出端分别抓取后按席位名合并，算出每席位净额
  （上游接口默认只给单边，这是本工具处理的一个坑）
- **席位档案滚动更新**：新席位自动建卡，老席位追加上榜记录；重算近 30 天
  上榜次数与净买入；用“上榜后 1 日”涨幅补算净买入席位的次日平均溢价
- **席位归属匹配**：可选的 `seats.json` 对照表把公开营业部席位映射到
  游资/席位组，并标注级别与风格（锁仓型 / 接力型 / 趋势型等）
- **匹配防误判**：席位名归一化时保留“分公司”——去掉它会让
  “国泰海通上海分公司”误匹配所有国泰海通上海系营业部

## 安装

```bash
pip install -r requirements.txt
```

依赖 [AKShare](https://github.com/akfamily/akshare)（数据源为东方财富龙虎榜）
与 pandas。需要 Python 3.10+。

## 用法

```bash
# 抓取当日龙虎榜，存为 data/YYYYMMDD.json（可传日期参数回补历史）
python3 fetch_lhb.py
python3 fetch_lhb.py 20261211

# 滚动更新席位档案 seat_archive.json
python3 update_archive.py
python3 update_archive.py 20261211
```

数据目录可用环境变量覆盖：`LHB_DATA_DIR=/path/to/data python3 fetch_lhb.py`

席位对照表：把 `seats.example.json` 复制为 `seats.json` 后自行维护；
没有该文件时档案更新照常运行，只是席位归属记为“未知”。

## 输出格式

`data/YYYYMMDD.json`：

```json
{
  "ok": true, "trading_day": true, "date": "20261211", "count": 61,
  "stocks": [{
    "代码": "000001", "名称": "示例股份", "收盘价": 10.0, "涨跌幅": 9.98,
    "龙虎榜净买额": 12345678.0, "换手率": 12.3, "上榜原因": "日涨幅偏离值达7%",
    "席位": [{"席位": "示例证券上海示例路证券营业部", "买入": 0.0,
              "卖出": 0.0, "净额": 0.0, "类型": "买入"}]
  }]
}
```

`seat_archive.json` 以席位名为键，记录归属、级别、风格、上榜记录、
近 30 天统计与次日平均溢价。

## 说明

- 本工具自 2026 年 10 月起在作者的每日龙虎榜复盘流程中持续运行，
  每个交易日收盘后抓取并更新档案。
- 数据来自公开披露与第三方接口，可能有延迟或口径变化；使用前请自行核对。
- 本项目仅供研究与学习，**不构成任何投资建议**。

## License

MIT
