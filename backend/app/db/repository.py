from datetime import datetime, timezone

from pymongo import MongoClient, DESCENDING, UpdateOne
from app.core.config import settings


class MongoRepository:
    def __init__(self):
        self.client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
        database = self.client[settings.mongodb_database]
        self.urls = database.urls
        self.users = database.users

    def initialize(self):
        self.client.admin.command("ping")
        self.urls.create_index([("user_id", 1), ("created_at", DESCENDING)])
        # Older records counted every redirect in views; preserve that total.
        self.urls.update_many(
            {"views": {"$exists": True}},
            [{"$set": {"clicks": "$views"}}, {"$unset": "views"}],
        )

    def save_user(self, user):
        self.users.update_one(
            {"_id": user["sub"]},
            {"$set": {"email": user.get("email"), "name": user.get("name"),
                      "picture": user.get("picture")}}, upsert=True,
        )

    def get_user(self, user_id):
        return self.users.find_one({"_id": user_id})

    def create(self, alias, original_url, user_id):
        document = {"_id": alias, "original_url": original_url, "user_id": user_id,
                    "created_at": datetime.now(timezone.utc), "clicks": 0,
                    "redis_clicks_flushed": 0}
        self.urls.insert_one(document)
        return document

    def get(self, alias):
        return self.urls.find_one({"_id": alias})

    def list_for_user(self, user_id):
        return list(self.urls.find({"user_id": user_id}).sort("created_at", DESCENDING))

    def get_for_user(self, alias, user_id):
        return self.urls.find_one({"_id": alias, "user_id": user_id})

    def flush_clicks(self, counts):
        if not counts:
            return
        operations = []
        for alias, current in counts.items():
            previous = {"$ifNull": ["$redis_clicks_flushed", 0]}
            delta = {"$max": [0, {"$subtract": [current, previous]}]}
            operations.append(UpdateOne(
                {"_id": alias},
                [{"$set": {
                    "clicks": {"$add": ["$clicks", delta]},
                    "redis_clicks_flushed": {"$max": [current, previous]},
                }}],
            ))
        # Repeating a batch after a crash is safe: each document stores its
        # highest applied Redis count, and only the new difference is added.
        self.urls.bulk_write(operations, ordered=False)

    def delete_for_user(self, alias, user_id):
        return self.urls.delete_one({"_id": alias, "user_id": user_id}).deleted_count


db = MongoRepository()
