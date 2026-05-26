import os
import time
import requests
from datetime import datetime, timezone
from dotenv import load_dotenv

from db import insert_power_record

load_dotenv()

CHANNEL_ID = os.getenv("THINGSPEAK_CHANNEL_ID")
READ_API_KEY = os.getenv("THINGSPEAK_READ_API_KEY", "").strip()
RESULTS = int(os.getenv("THINGSPEAK_RESULTS", "1"))
POLL_SECONDS = int(os.getenv("THINGSPEAK_POLL_SECONDS", "15"))

CLASSROOM_ID = os.getenv("CLASSROOM_ID", "H707")
SOURCE = os.getenv("SOURCE", "thingspeak")

_last_entry_id = None


def _to_float(x):
    try:
        if x is None or x == "":
            return None
        return float(x)
    except Exception:
        return None


def fetch_latest_feeds():
    """
    讀取 ThingSpeak 最新 feeds
    API: https://api.thingspeak.com/channels/{channel_id}/feeds.json?api_key=...&results=...
    """
    if not CHANNEL_ID:
        raise RuntimeError("THINGSPEAK_CHANNEL_ID is not set in .env")

    url = f"https://api.thingspeak.com/channels/{CHANNEL_ID}/feeds.json"
    params = {"results": RESULTS}
    if READ_API_KEY:
        params["api_key"] = READ_API_KEY

    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def normalize_and_save(payload: dict):
    """
    payload 為 ThingSpeak feeds.json 的回傳
    我們將每筆 feed 存入 MongoDB
    """
    global _last_entry_id

    feeds = payload.get("feeds", [])
    if not feeds:
        return

    for feed in feeds:
        entry_id = feed.get("entry_id")
        if entry_id is None:
            continue

        if _last_entry_id is not None and entry_id <= _last_entry_id:
            continue

        created_at = feed.get("created_at")
        if created_at:
            try:
                ts = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            except Exception:
                ts = datetime.now(timezone.utc)
        else:
            ts = datetime.now(timezone.utc)

        # 先用示範 mapping，之後你提供 field 名稱我再幫你精準對應
        record = {
            "source": SOURCE,
            "classroom": CLASSROOM_ID,
            "channel_id": int(CHANNEL_ID),
            "entry_id": entry_id,
            "timestamp": ts,
            "server_timestamp": datetime.now(timezone.utc),
            "raw": feed,

            # 示範：field1~field7 對應 7 種數值（之後可改）
            "value1": _to_float(feed.get("field1")),
            "value2": _to_float(feed.get("field2")),
            "value3": _to_float(feed.get("field3")),
            "value4": _to_float(feed.get("field4")),
            "value5": _to_float(feed.get("field5")),
            "value6": _to_float(feed.get("field6")),
            "value7": _to_float(feed.get("field7")),
        }

        insert_power_record(record)
        _last_entry_id = entry_id
        print(f"💾 Saved ThingSpeak entry_id={entry_id}")


def poll_forever():
    """
    背景輪詢：每 POLL_SECONDS 拉一次最新資料
    """
    print(f"🚀 ThingSpeak poller started: every {POLL_SECONDS}s")
    while True:
        try:
            payload = fetch_latest_feeds()
            normalize_and_save(payload)
        except Exception as e:
            print("❌ ThingSpeak poll error:", e)

        time.sleep(POLL_SECONDS)
