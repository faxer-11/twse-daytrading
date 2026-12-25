import json
import os
from datetime import datetime, timedelta
import urllib.request

DATA_FILE = "data.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; GitHubActions-TWSE-Tracker/1.0)"
}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def to_roc_date(dt: datetime) -> str:
    return f"{dt.year - 1911}/{dt.month:02d}/{dt.day:02d}"


def clean_num(val) -> int:
    return int(str(val).replace(",", "").strip())


def load_existing() -> dict:
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            items = json.load(f)
            return {item["date"]: item for item in items}
    return {}


def main():
    records = load_existing()
    today = datetime.utcnow() + timedelta(hours=8)  # 台灣時間 (UTC+8)
    date_str = today.strftime("%Y%m%d")
    roc_date = to_roc_date(today)

    # 1. 抓取大盤總成交股數 (FMTQIK)
    market_vol_map = {}
    try:
        fmtqik_url = f"https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={date_str}&response=json"
        fmt_data = fetch_json(fmtqik_url)
        if fmt_data.get("stat") == "OK":
            for row in fmt_data.get("data", []):
                # row[0]: 民國日期 (例如 115/12/24), row[1]: 成交股數
                d = row[0].strip()
                market_vol_map[d] = clean_num(row[1])
    except Exception as e:
        print(f"FMTQIK 抓取失敗: {e}")

    # 2. 抓取當日沖銷交易統計 (TWTB4U)
    try:
        twtb_url = f"https://www.twse.com.tw/rwd/zh/dayTrading/TWTB4U?date={date_str}&response=json"
        twtb_data = fetch_json(twtb_url)
        if twtb_data.get("stat") != "OK":
            print(f"{roc_date} 非交易日或資料尚未公告，略過更新。")
            return

        # TWTB4U 的 summary/tables 通常包含「當日沖銷交易總成交股數」、「買進成交金額」、「賣出成交金額」
        tables = twtb_data.get("tables", [])
        if tables and tables[0].get("data"):
            summary_row = tables[0]["data"][0]
            # summary_row 常見欄位：[當日沖銷交易總成交股數, 買進成交金額, 賣出成交金額]
            dt_volume = clean_num(summary_row[0])
            dt_buy_val = clean_num(summary_row[1]) if len(summary_row) > 1 else 0
            dt_sell_val = clean_num(summary_row[2]) if len(summary_row) > 2 else 0
            total_volume = market_vol_map.get(roc_date, 0)
            ratio = round((dt_volume / total_volume) * 100, 2) if total_volume > 0 else 0.0

            records[roc_date] = {
                "date": roc_date,
                "dtVolume": dt_volume,
                "totalVolume": total_volume,
                "ratio": ratio,
                "buyValue": dt_buy_val,
                "sellValue": dt_sell_val,
            }
            print(f"已更新 {roc_date}: 當沖股數={dt_volume:,}, 占比={ratio}%")
    except Exception as e:
        print(f"TWTB4U 抓取失敗: {e}")
        return

    # 依日期排序並寫回 data.json
    sorted_records = sorted(records.values(), key=lambda x: x["date"])
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted_records, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()