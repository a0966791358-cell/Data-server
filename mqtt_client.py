import os 
import json
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

from db import insert_power_record

load_dotenv()

MQTT_BROKER_HOST = os.getenv("MQTT_BROKER_HOST", "127.0.0.1")
MQTT_BROKER_PORT = int(os.getenv("MQTT_BROKER_PORT", 1883))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "H707/power")
CLASSROOM_ID = os.getenv("CLASSROOM_ID", "H707")

client = mqtt.Client()


def on_connect(client, userdata, flags, reason_code, properties=None):
    print("✅ MQTT connected:", reason_code)
    client.subscribe(MQTT_TOPIC)
    print(f"✅ Subscribed: {MQTT_TOPIC}")


def on_message(client, userdata, msg):
    try:
        payload_str = msg.payload.decode("utf-8")
        data = json.loads(payload_str)  # 感測器請傳 JSON

        # 這裡之後可以依你實際欄位調整
        voltage = float(data.get("voltage", 0))
        current = float(data.get("current", 0))
        pf = float(data.get("pf", 1))  # power factor
        power = voltage * current * pf

        record = {
            "classroom": CLASSROOM_ID,
            "topic": msg.topic,
            "voltage": voltage,
            "current": current,
            "pf": pf,
            "power": power,
            "raw": data,
            "timestamp": datetime.now(timezone.utc),
        }

        insert_power_record(record)
        print("💾 Saved:", record)

    except Exception as e:
        print("Error processing MQTT message:", e)


def start_mqtt():
    """在背景 thread 啟動 MQTT 迴圈"""
    client.on_connect = on_connect
    client.on_message = on_message

    client.connect(MQTT_BROKER_HOST, MQTT_BROKER_PORT, 60)
    client.loop_start()
    print("🚀 MQTT loop started")