import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017")
MONGO_DB = os.getenv("MONGO_DB", "power_monitoring")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION", "power_data")

_client = MongoClient(MONGO_URI)
_db = _client[MONGO_DB]
_collection = _db[MONGO_COLLECTION]


def insert_power_record(record: dict):
    """寫入一筆電力紀錄到 MongoDB"""
    _collection.insert_one(record)


def get_latest_record():
    """取得最新一筆資料"""
    return _collection.find_one(sort=[("timestamp", -1)])


def get_recent_records(limit: int = 200):
    """取得最近多筆資料"""
    cursor = _collection.find().sort("timestamp", -1).limit(limit)
    return list(cursor)