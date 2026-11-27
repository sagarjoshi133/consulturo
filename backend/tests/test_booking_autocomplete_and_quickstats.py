"""Iteration: Unified Encounters pathway — booking auto-completion,
worklist merge, and owner quick-stats.

Seeds TEST_ bookings directly in Mongo (to avoid booking-notification
side-effects), drives encounters via the public API, and cleans up
ONLY the ids it created.
"""
import os
import uuid
from datetime import datetime, timezone, timedelta

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://urology-pro.preview.emergentagent.com").rstrip("/")
TOKEN = os.environ.get("TEST_OWNER_TOKEN", "test_session_1781009714553")
CLINIC_ID = "clinic_a97b903f2fb2"
HEADERS = {"Authorization": f"Bearer {TOKEN}", "X-Clinic-Id": CLINIC_ID, "Content-Type": "application/json"}

_mc = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
mdb = _mc[os.environ.get("DB_NAME", "consulturo")]

CREATED = {"bookings": [], "encounters": [], "receipts": [], "prescriptions": []}


def _ist_today():
    return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")


def _seed_booking(status="confirmed"):
    bid = f"bk_TEST_ac_{uuid.uuid4().hex[:10]}"
    mdb.bookings.insert_one({
        "booking_id": bid, "clinic_id": CLINIC_ID,
        "patient_name": f"TEST_AutoComplete {bid[-4:]}", "patient_phone": "9000000" + uuid.uuid4().hex[:3].translate(str.maketrans("abcdef", "123456")),
        "patient_age": 50, "patient_gender": "Male", "reason": "TEST_ LUTS",
        "booking_date": _ist_today(), "booking_time": "23:50", "mode": "in-person",
        "status": status, "created_at": datetime.now(timezone.utc),
    })
    CREATED["bookings"].append(bid)
    return bid


def _booking_status(bid):
    return (mdb.bookings.find_one({"booking_id": bid}, {"_id": 0, "status": 1}) or {}).get("status")


@pytest.fixture(scope="module")
def s():
    r = requests.get(f"{BASE_URL}/api/auth/me", headers=HEADERS, timeout=20)
    if r.status_code != 200:
        pytest.skip("owner token not valid")
    sess = requests.Session()
    sess.headers.update(HEADERS)
    yield sess
    # cleanup by ids
    if CREATED["receipts"]:
        mdb.receipts.delete_many({"receipt_id": {"$in": CREATED["receipts"]}})
    if CREATED["prescriptions"]:
        mdb.prescriptions.delete_many({"prescription_id": {"$in": CREATED["prescriptions"]}})
    if CREATED["encounters"]:
        mdb.encounters.delete_many({"encounter_id": {"$in": CREATED["encounters"]}})
    if CREATED["bookings"]:
        names = [b["patient_name"] for b in mdb.bookings.find({"booking_id": {"$in": CREATED["bookings"]}}, {"patient_name": 1})]
        mdb.bookings.delete_many({"booking_id": {"$in": CREATED["bookings"]}})
        # reg_no allocation upserts a patients row per test phone — remove ours
        if names:
            mdb.patients.delete_many({"name": {"$in": names}})


def _create_enc(s, bid):
    bk = mdb.bookings.find_one({"booking_id": bid}, {"_id": 0})
    r = s.post(f"{BASE_URL}/api/encounters", json={
        "patient_name": bk["patient_name"], "patient_phone": bk["patient_phone"],
        "patient_age": "50", "patient_sex": "Male", "chief_complaint": "TEST_ LUTS",
        "booking_id": bid,
    }, timeout=30)
    assert r.status_code == 200, r.text
    e = r.json()
    CREATED["encounters"].append(e["encounter_id"])
    assert e["booking_id"] == bid
    assert e["booking_date"] == bk["booking_date"]
    return e


def _worklist(s):
    r = s.get(f"{BASE_URL}/api/encounters/worklist", timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


# ── Worklist merge ────────────────────────────────────────────────────
def test_worklist_to_start_then_encounter(s):
    bid = _seed_booking()
    wl = _worklist(s)
    rows = [i for i in wl["items"] if i.get("booking_id") == bid]
    assert len(rows) == 1 and rows[0]["stage"] == "to_start" and rows[0]["kind"] == "booking"
    e = _create_enc(s, bid)
    wl = _worklist(s)
    rows = [i for i in wl["items"] if i.get("booking_id") == bid]
    assert len(rows) == 1, rows
    assert rows[0]["kind"] == "encounter" and rows[0]["stage"] == "open"
    assert rows[0]["encounter_id"] == e["encounter_id"]
    assert _booking_status(bid) == "confirmed"  # not completed yet


# ── Finish paths → booking completed ──────────────────────────────────
def test_close_completes_booking(s):
    bid = _seed_booking()
    e = _create_enc(s, bid)
    r = s.post(f"{BASE_URL}/api/encounters/{e['encounter_id']}/close", timeout=30)
    assert r.status_code == 200 and r.json()["stage"] == "closed"
    assert _booking_status(bid) == "completed"
    assert mdb.bookings.find_one({"booking_id": bid}).get("completed_at") is not None
    # completed booking must not reappear as to_start
    wl = _worklist(s)
    assert not any(i.get("booking_id") == bid and i["stage"] == "to_start" for i in wl["items"])


def test_waive_completes_booking(s):
    bid = _seed_booking()
    e = _create_enc(s, bid)
    r = s.post(f"{BASE_URL}/api/encounters/{e['encounter_id']}/waive", timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["payment_status"] == "waived"
    g = s.get(f"{BASE_URL}/api/encounters/{e['encounter_id']}", timeout=30).json()
    assert g["stage"] == "closed"
    assert _booking_status(bid) == "completed"


def test_final_rx_completes_booking(s):
    bid = _seed_booking()
    e = _create_enc(s, bid)
    r = s.post(f"{BASE_URL}/api/prescriptions", json={
        "patient_name": e["patient_name"], "patient_phone": e["patient_phone"],
        "visit_date": _ist_today(), "chief_complaints": "TEST_ LUTS",
        "medicines": [{"name": "TEST_Tamsulosin", "dosage": "0.4mg", "frequency": "OD", "duration": "30d"}],
        "status": "final", "encounter_id": e["encounter_id"],
    }, timeout=30)
    assert r.status_code == 200, r.text
    rx = r.json()
    CREATED["prescriptions"].append(rx["prescription_id"])
    g = s.get(f"{BASE_URL}/api/encounters/{e['encounter_id']}", timeout=30).json()
    assert g["stage"] == "completed" and g["prescription_id"] == rx["prescription_id"]
    assert _booking_status(bid) == "completed"


def test_draft_rx_does_not_complete_booking(s):
    bid = _seed_booking()
    e = _create_enc(s, bid)
    r = s.post(f"{BASE_URL}/api/prescriptions", json={
        "patient_name": e["patient_name"], "patient_phone": e["patient_phone"],
        "visit_date": _ist_today(), "chief_complaints": "TEST_ draft",
        "status": "draft", "encounter_id": e["encounter_id"],
    }, timeout=30)
    assert r.status_code == 200, r.text
    CREATED["prescriptions"].append(r.json()["prescription_id"])
    assert _booking_status(bid) == "confirmed"


def test_full_payment_receipt_completes_booking(s):
    bid = _seed_booking()
    e = _create_enc(s, bid)
    r = s.post(f"{BASE_URL}/api/receipts", json={
        "patient_name": e["patient_name"], "patient_phone": e["patient_phone"],
        "items": [{"description": "TEST_ Consultation", "qty": 1, "amount": 500}],
        "mode": "Cash", "encounter_id": e["encounter_id"],
    }, timeout=30)
    assert r.status_code == 200, r.text
    CREATED["receipts"].append(r.json()["receipt_id"])
    g = s.get(f"{BASE_URL}/api/encounters/{e['encounter_id']}", timeout=30).json()
    assert g["payment_status"] == "paid" and g["stage"] == "closed"
    assert _booking_status(bid) == "completed"


def test_partial_payment_does_not_complete_booking(s):
    bid = _seed_booking()
    e = _create_enc(s, bid)
    r = s.post(f"{BASE_URL}/api/receipts", json={
        "patient_name": e["patient_name"], "patient_phone": e["patient_phone"],
        "items": [{"description": "TEST_ Consultation", "qty": 1, "amount": 500}],
        "paid": 100, "mode": "Cash", "encounter_id": e["encounter_id"],
    }, timeout=30)
    assert r.status_code == 200, r.text
    CREATED["receipts"].append(r.json()["receipt_id"])
    g = s.get(f"{BASE_URL}/api/encounters/{e['encounter_id']}", timeout=30).json()
    assert g["payment_status"] == "pending"
    assert _booking_status(bid) == "confirmed"


@pytest.mark.parametrize("st", ["cancelled", "rejected"])
def test_cancelled_rejected_not_overwritten(s, st):
    bid = _seed_booking()
    e = _create_enc(s, bid)
    mdb.bookings.update_one({"booking_id": bid}, {"$set": {"status": st}})
    r = s.post(f"{BASE_URL}/api/encounters/{e['encounter_id']}/close", timeout=30)
    assert r.status_code == 200
    assert _booking_status(bid) == st


# ── Quick stats ───────────────────────────────────────────────────────
def test_quick_stats_primary_owner_is_staff(s):
    r = s.get(f"{BASE_URL}/api/profile/quick-stats", timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["role"] == "staff"
    labels = [t["label"] for t in d["tiles"]]
    assert labels == ["Today", "Pending"]
    assert all(isinstance(t["value"], int) for t in d["tiles"])
