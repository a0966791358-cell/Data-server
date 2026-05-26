import os
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Optional, Dict, List, Tuple

import requests
import mysql.connector
from dotenv import load_dotenv


# =========================
# 1. 路徑與環境變數
# =========================
BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

load_dotenv(ENV_PATH)


# =========================
# 2. Logging 設定
# =========================
log_file = LOG_DIR / "ingest_thingspeak.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

logger.info(f"ENV_PATH = {ENV_PATH}")
logger.info(f".env exists: {ENV_PATH.exists()}")


# =========================
# 3. 工具函式
# =========================
def to_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def parse_ts_time(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def fetch_feeds(channel_id: int, read_key: str, results: int) -> Dict[str, Any]:
    url = f"https://api.thingspeak.com/channels/{channel_id}/feeds.json"
    r = requests.get(url, params={"api_key": read_key, "results": results}, timeout=20)
    r.raise_for_status()
    return r.json()


# =========================
# 4. 主程式
# =========================
def main():
    read_key = os.getenv("THINGSPEAK_READ_API_KEY", "")
    results = int(os.getenv("THINGSPEAK_RESULTS", "5"))

    mysql_host = os.getenv("MYSQL_HOST")
    mysql_port = int(os.getenv("MYSQL_PORT", "3306"))
    mysql_db = os.getenv("MYSQL_DB")
    mysql_user = os.getenv("MYSQL_USER")
    mysql_password = os.getenv("MYSQL_PASSWORD", "")

    if not mysql_host or not mysql_db or not mysql_user:
        raise RuntimeError("MySQL 環境變數未讀到")

    logger.info(f"MYSQL_HOST = {mysql_host}")
    logger.info(f"RESULTS = {results}")

    conn = mysql.connector.connect(
        host=mysql_host,
        port=mysql_port,
        user=mysql_user,
        password=mysql_password,
        database=mysql_db,
        autocommit=False,
    )

    total_inserted = 0

    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT device_id, thingspeak_channel_id
            FROM devices
            WHERE thingspeak_channel_id IS NOT NULL
            ORDER BY device_id
        """)

        devices = cur.fetchall()

        if not devices:
            raise RuntimeError("devices 表沒有 channel")

        logger.info(f"devices to ingest = {len(devices)}")

        for device_id, channel_id in devices:
            logger.info(f"Start ingest | device_id={device_id}, channel_id={channel_id}")

            data = fetch_feeds(int(channel_id), read_key, results)
            feeds = data.get("feeds", [])

            logger.info(f"Fetched feeds = {len(feeds)}")

            insert_rows: List[Tuple] = []
            latest = None

            for f in feeds:
                entry_id = f.get("entry_id")
                created_at = f.get("created_at")
                if entry_id is None or created_at is None:
                    continue

                measured_at = parse_ts_time(created_at)

                v = to_float(f.get("field1"))
                c = to_float(f.get("field2"))
                p = to_float(f.get("field3"))
                e = to_float(f.get("field4"))
                hz = to_float(f.get("field5"))
                pf = to_float(f.get("field6"))
                co2 = to_float(f.get("field7"))

                insert_rows.append(
                    (device_id, int(entry_id), measured_at, v, c, p, e, hz, pf, co2)
                )

                if latest is None or measured_at > latest[0]:
                    latest = (measured_at, v, c, p, e, hz, pf, co2)

            if insert_rows:
                cur.executemany("""
                    INSERT INTO measurements (
                        device_id, entry_id, measured_at,
                        voltage_v, current_a, power_w,
                        energy_kwh, frequency_hz,
                        power_factor, co2e_kg
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON DUPLICATE KEY UPDATE measured_at = measured_at
                """, insert_rows)

            if latest:
                m_at, v, c, p, e, hz, pf, co2 = latest

                cur.execute("""
                    INSERT INTO device_latest (
                        device_id, measured_at,
                        voltage_v, current_a, power_w,
                        energy_kwh, frequency_hz,
                        power_factor, co2e_kg
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON DUPLICATE KEY UPDATE
                        measured_at = VALUES(measured_at),
                        voltage_v = VALUES(voltage_v),
                        current_a = VALUES(current_a),
                        power_w = VALUES(power_w),
                        energy_kwh = VALUES(energy_kwh),
                        frequency_hz = VALUES(frequency_hz),
                        power_factor = VALUES(power_factor),
                        co2e_kg = VALUES(co2e_kg)
                """, (device_id, m_at, v, c, p, e, hz, pf, co2))

            conn.commit()
            logger.info(f"Done | device_id={device_id}, inserted_or_ignored={len(insert_rows)}")
            total_inserted += len(insert_rows)

        logger.info(f"ALL DONE | total inserted_or_ignored = {total_inserted}")

    except Exception as e:
        conn.rollback()
        logger.exception(f"INGEST FAILED: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()