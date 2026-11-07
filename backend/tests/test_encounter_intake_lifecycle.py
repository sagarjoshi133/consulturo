"""Encounter INTAKE → Prescription Generated → Closed lifecycle (iteration 41).

Covers:
  · POST /api/encounters (intake: reg no, address, stage=open, payment pending)
  · POST /api/encounters/{id}/start-consultation (fee stamp, in_consultation)
  · POST /api/prescriptions (final, encounter_id) → stage=completed + prescription_id
  · POST /api/receipts (encounter_id, covers fee) → payment paid + stage closed
  · POST /api/encounters/{id}/waive (prescriber only; reception 403)
  · POST /api/encounters/{id}/close (manual close with pending payment)
"""
import os
import random
import uuid
import pytest
import requests


def _base_url() -> str:
    url = os.environ.get("EXPO_BACKEND_URL") or os.environ.get("EXPO_PUBLIC_BACKEND_URL")
    if not url:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("EXPO_PUBLIC_BACKEND_URL="):
                    url = line.split("=", 1)[1].strip().strip('"')
    return url.rstrip("/")


BASE_URL = _base_url()
CLINIC_ID = "clinic_a97b903f2fb2"
OWNER_TOKEN = "test_session_1781009714553"
RECEP_TOKEN = "TEST_recep_tok_t1"  # TEST_ reception user (can_prescribe=False) seeded via mongosh

CREATED = {"enc": [], "rx": [], "rcpt": []}


def _sess(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "X-Clinic-Id": CLINIC_ID,
                      "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def owner():
    s = _sess(OWNER_TOKEN)
    if s.get(f"{BASE_URL}/api/auth/me", timeout=20).status_code != 200:
        pytest.skip("owner token stale")
    yield s
    # Cleanup only the records we created (by id)
    for rid in CREATED["rcpt"]:
        s.delete(f"{BASE_URL}/api/receipts/{rid}", timeout=20)
    for rid in CREATED["rx"]:
        s.delete(f"{BASE_URL}/api/prescriptions/{rid}", timeout=20)
    for eid in CREATED["enc"]:
        s.delete(f"{BASE_URL}/api/encounters/{eid}", timeout=20)


@pytest.fixture(scope="module")
def recep():
    # Seed a TEST_ reception user (can_prescribe=False) + session + membership; torn down after.
    from datetime import datetime, timedelta, timezone
    from dotenv import dotenv_values
    from pymongo import MongoClient
    env = dotenv_values("/app/backend/.env")
    mdb = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
    uid = "TEST_recep_t1"
    now = datetime.now(timezone.utc)
    mdb.users.update_one({"user_id": uid}, {"$set": {"user_id": uid, "email": "test_recep_t1@example.com",
                         "name": "TEST Reception", "role": "reception", "can_prescribe": False,
                         "created_at": now}}, upsert=True)
    mdb.user_sessions.update_one({"session_token": RECEP_TOKEN}, {"$set": {"session_token": RECEP_TOKEN,
                                 "user_id": uid, "created_at": now, "expires_at": now + timedelta(days=1)}}, upsert=True)
    mdb.clinic_memberships.update_one({"membership_id": "mb_TEST_recep_t1"}, {"$set": {
        "membership_id": "mb_TEST_recep_t1", "user_id": uid, "clinic_id": CLINIC_ID,
        "role": "reception", "is_active": True}}, upsert=True)
    s = _sess(RECEP_TOKEN)
    if s.get(f"{BASE_URL}/api/auth/me", timeout=20).status_code != 200:
        pytest.skip("reception token not seeded")
    yield s
    mdb.users.delete_one({"user_id": uid})
    mdb.user_sessions.delete_one({"session_token": RECEP_TOKEN})
    mdb.clinic_memberships.delete_one({"membership_id": "mb_TEST_recep_t1"})


def _phone():
    return "90000" + "".join(random.choice("0123456789") for _ in range(5))


def _new_enc(s, **extra):
    payload = {
        "patient_name": f"TEST_Intake {uuid.uuid4().hex[:6]}",
        "patient_phone": _phone(),
        "patient_age": "58",
        "patient_sex": "Male",
        "patient_address": "TEST 12 MG Road, Pune",
        "chief_complaint": "Burning micturition",
        "vitals": {"bp": "130/80", "pulse": "78", "temp": "98.6", "spo2": "98", "weight": "72"},
    }
    payload.update(extra)
    r = s.post(f"{BASE_URL}/api/encounters", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED["enc"].append(d["encounter_id"])
    return d


def _get(s, eid):
    r = s.get(f"{BASE_URL}/api/encounters/{eid}", timeout=20)
    assert r.status_code == 200, r.text
    return r.json()


def _receipt(s, enc, amount):
    r = s.post(f"{BASE_URL}/api/receipts", json={
        "patient_name": enc["patient_name"], "patient_phone": enc["patient_phone"],
        "items": [{"description": "TEST_Consultation", "amount": amount}],
        "mode": "Cash", "encounter_id": enc["encounter_id"],
    }, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED["rcpt"].append(d.get("receipt_id"))
    return d


def _final_rx(s, enc, status="final"):
    r = s.post(f"{BASE_URL}/api/prescriptions", json={
        "patient_name": enc["patient_name"], "patient_phone": enc["patient_phone"],
        "patient_age": 58, "patient_gender": "Male", "visit_date": "2026-01-10",
        "chief_complaints": enc.get("chief_complaint", ""), "diagnosis": "TEST_UTI",
        "medicines": [], "status": status, "encounter_id": enc["encounter_id"],
    }, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED["rx"].append(d["prescription_id"])
    return d


# Intake creation
class TestIntake:
    def test_create_intake_fields(self, owner):
        d = _new_enc(owner)
        assert d["registration_no"], "registration_no not auto-generated"
        assert d["patient_address"] == "TEST 12 MG Road, Pune"
        assert d["stage"] == "open"
        assert d["payment_status"] == "pending"
        g = _get(owner, d["encounter_id"])
        assert g["registration_no"] == d["registration_no"]
        assert g["vitals"]["bp"] == "130/80"
        assert g["chief_complaint"] == "Burning micturition"

    def test_reception_can_create_intake(self, recep):
        d = _new_enc(recep)
        assert d["stage"] == "open" and d["registration_no"]


# Lifecycle: start → Rx → paid → closed
class TestLifecycle:
    def test_full_chain(self, owner):
        enc = _new_enc(owner)
        eid = enc["encounter_id"]
        r = owner.post(f"{BASE_URL}/api/encounters/{eid}/start-consultation", timeout=20)
        assert r.status_code == 200, r.text
        s = r.json()
        assert s["stage"] == "in_consultation"
        assert float(s["fee_amount"] or 0) > 0
        fee = float(s["fee_amount"])
        rx = _final_rx(owner, enc)
        g = _get(owner, eid)
        assert g["stage"] == "completed"
        assert g["prescription_id"] == rx["prescription_id"]
        assert g["payment_status"] == "pending"
        _receipt(owner, enc, fee)
        g = _get(owner, eid)
        assert g["payment_status"] == "paid"
        assert g["stage"] == "closed"

    def test_partial_payment_stays_pending(self, owner):
        enc = _new_enc(owner)
        eid = enc["encounter_id"]
        s = owner.post(f"{BASE_URL}/api/encounters/{eid}/start-consultation", timeout=20).json()
        fee = float(s["fee_amount"])
        _receipt(owner, enc, max(fee - 100, 1))
        g = _get(owner, eid)
        assert g["payment_status"] == "pending"
        assert g["stage"] != "closed"

    def test_draft_rx_by_reception_does_not_complete(self, owner, recep):
        enc = _new_enc(owner)
        _final_rx(recep, enc, status="final")  # reception forced to draft server-side
        g = _get(owner, enc["encounter_id"])
        assert g["stage"] == "open"

    def test_paid_before_rx_stays_closed(self, owner):
        """Payment collected first, then doctor finalises Rx → should NOT reopen."""
        enc = _new_enc(owner)
        eid = enc["encounter_id"]
        s = owner.post(f"{BASE_URL}/api/encounters/{eid}/start-consultation", timeout=20).json()
        _receipt(owner, enc, float(s["fee_amount"]))
        assert _get(owner, eid)["stage"] == "closed"
        _final_rx(owner, enc)
        g = _get(owner, eid)
        assert g["stage"] == "closed", f"stage regressed to {g['stage']} after Rx finalised on paid encounter"


# Waive + manual close
class TestWaiveClose:
    def test_waive_reception_forbidden(self, owner, recep):
        enc = _new_enc(owner)
        r = recep.post(f"{BASE_URL}/api/encounters/{enc['encounter_id']}/waive", timeout=20)
        assert r.status_code == 403, r.text
        assert _get(owner, enc["encounter_id"])["payment_status"] == "pending"

    def test_waive_owner(self, owner):
        enc = _new_enc(owner)
        r = owner.post(f"{BASE_URL}/api/encounters/{enc['encounter_id']}/waive", timeout=20)
        assert r.status_code == 200, r.text
        g = _get(owner, enc["encounter_id"])
        assert g["payment_status"] == "waived" and g["stage"] == "closed"

    def test_manual_close_pending(self, owner):
        enc = _new_enc(owner)
        r = owner.post(f"{BASE_URL}/api/encounters/{enc['encounter_id']}/close", timeout=20)
        assert r.status_code == 200, r.text
        g = _get(owner, enc["encounter_id"])
        assert g["stage"] == "closed" and g["payment_status"] == "pending"

    def test_reception_can_manual_close(self, owner, recep):
        enc = _new_enc(owner)
        r = recep.post(f"{BASE_URL}/api/encounters/{enc['encounter_id']}/close", timeout=20)
        assert r.status_code == 200, r.text

    def test_close_404(self, owner):
        r = owner.post(f"{BASE_URL}/api/encounters/enc_doesnotexist/close", timeout=20)
        assert r.status_code == 404

    def test_billing_summary(self, owner):
        enc = _new_enc(owner)
        r = owner.get(f"{BASE_URL}/api/encounters/{enc['encounter_id']}/billing", timeout=20)
        assert r.status_code == 200
        d = r.json()
        assert d["payment_status"] == "pending" and isinstance(d["linked_receipts"], list)
