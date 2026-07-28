import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_healthcheck():
    res = client.get("/health/")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_business_profile():
    res = client.get("/api/receptionist/business-profile/")
    assert res.status_code == 200
    data = res.json()
    assert "company_name" in data

    update_payload = {
        "company_name": "Test Receptionist Clinic",
        "business_hours": "Mon-Sat 8:00 AM - 6:00 PM",
        "address": "456 Health Ave",
        "voice_id": "priya",
    }
    update_res = client.post("/api/receptionist/business-profile/", json=update_payload)
    assert update_res.status_code == 200
    assert update_res.json()["profile"]["company_name"] == "Test Receptionist Clinic"


def test_appointments():
    list_res = client.get("/api/receptionist/appointments/")
    assert list_res.status_code == 200
    assert "appointments" in list_res.json()

    create_payload = {
        "customer_name": "Jane Doe",
        "customer_phone": "+15559876543",
        "service_type": "General Consultation",
        "appointment_time": "2026-08-01T10:00:00Z",
        "notes": "First time patient",
    }
    create_res = client.post("/api/receptionist/appointments/", json=create_payload)
    assert create_res.status_code == 201
    assert create_res.json()["customer_name"] == "Jane Doe"


def test_call_messages():
    list_res = client.get("/api/receptionist/messages/")
    assert list_res.status_code == 200
    assert "messages" in list_res.json()

    create_payload = {
        "caller_name": "Bob Martin",
        "caller_phone": "+15551239876",
        "recipient": "Dr. Smith",
        "message": "Please call back regarding test results",
        "urgency": "urgent",
    }
    create_res = client.post("/api/receptionist/messages/", json=create_payload)
    assert create_res.status_code == 201
    assert create_res.json()["caller_name"] == "Bob Martin"


if __name__ == "__main__":
    pytest.main(["-v", __file__])
