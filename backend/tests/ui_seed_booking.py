"""Helper for UI test: seed / inspect / cleanup a TEST_ confirmed booking.
usage: python ui_seed_booking.py seed | status <bid> | cleanup <bid>"""
import sys, uuid, os
from datetime import datetime, timezone, timedelta
from pymongo import MongoClient

db = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "consulturo")]
cmd = sys.argv[1]
if cmd == "seed":
    bid = f"bk_TEST_ui_{uuid.uuid4().hex[:8]}"
    today = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")
    db.bookings.insert_one({"booking_id": bid, "clinic_id": "clinic_a97b903f2fb2", "patient_name": "TEST_UIFlow Patient",
                            "patient_phone": "9000011122", "patient_age": 55, "patient_gender": "Male", "reason": "TEST_ UI flow",
                            "booking_date": today, "booking_time": "23:55", "mode": "in-person", "status": "confirmed",
                            "created_at": datetime.now(timezone.utc)})
    print(bid)
elif cmd == "status":
    bid = sys.argv[2]
    b = db.bookings.find_one({"booking_id": bid}, {"_id": 0, "status": 1})
    e = list(db.encounters.find({"booking_id": bid}, {"_id": 0, "encounter_id": 1, "stage": 1, "payment_status": 1}))
    print(b, e)
elif cmd == "cleanup":
    bid = sys.argv[2]
    eids = [e["encounter_id"] for e in db.encounters.find({"booking_id": bid}, {"encounter_id": 1})]
    print(db.encounters.delete_many({"encounter_id": {"$in": eids}}).deleted_count,
          db.bookings.delete_one({"booking_id": bid}).deleted_count)
