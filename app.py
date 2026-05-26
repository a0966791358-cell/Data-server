from flask import Flask, jsonify
from flask_cors import CORS
import threading

from db import get_latest_record, get_recent_records
from thingspeak_client import poll_forever

app = Flask(__name__)
CORS(app)


@app.route("/api/power/latest", methods=["GET"])
def api_latest():
    doc = get_latest_record()
    if not doc:
        return jsonify({"message": "no data"}), 404

    doc["_id"] = str(doc["_id"])
    if "timestamp" in doc and doc["timestamp"]:
        doc["timestamp"] = doc["timestamp"].isoformat()
    if "server_timestamp" in doc and doc["server_timestamp"]:
        doc["server_timestamp"] = doc["server_timestamp"].isoformat()

    return jsonify(doc)


@app.route("/api/power/history", methods=["GET"])
def api_history():
    docs = get_recent_records(limit=200)
    result = []
    for d in docs:
        d["_id"] = str(d["_id"])
        if "timestamp" in d and d["timestamp"]:
            d["timestamp"] = d["timestamp"].isoformat()
        if "server_timestamp" in d and d["server_timestamp"]:
            d["server_timestamp"] = d["server_timestamp"].isoformat()
        result.append(d)
    return jsonify(result)


if __name__ == "__main__":
    # ✅ 用背景 thread 跑 ThingSpeak 輪詢
    t = threading.Thread(target=poll_forever, daemon=True)
    t.start()

    app.run(host="0.0.0.0", port=5000, debug=True)
