import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthcheck():
    response = client.get("/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_business_profile():
    response = client.get("/api/receptionist/business-profile/")

    assert response.status_code == 200

    data = response.json()
    assert "company_name" in data

    payload = {
        "company_name": "Test Receptionist Clinic",
        "business_hours": "Mon-Sat 8:00 AM - 6:00 PM",
        "address": "456 Health Ave",
        "voice_id": "priya",
    }

    response = client.post(
        "/api/receptionist/business-profile/",
        json=payload,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["profile"]["company_name"] == "Test Receptionist Clinic"


def test_appointments():
    response = client.get("/api/receptionist/appointments/")

    assert response.status_code == 200
    assert "appointments" in response.json()

    payload = {
        "customer_name": "Jane Doe",
        "customer_phone": "+15559876543",
        "service_type": "General Consultation",
        "appointment_time": "2026-08-01T10:00:00Z",
        "notes": "First time patient",
    }

    response = client.post(
        "/api/receptionist/appointments/",
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["customer_name"] == "Jane Doe"
    assert data["customer_phone"] == "+15559876543"


def test_call_messages():
    response = client.get("/api/receptionist/messages/")

    assert response.status_code == 200
    assert "messages" in response.json()

    payload = {
        "caller_name": "Bob Martin",
        "caller_phone": "+15551239876",
        "recipient": "Dr. Smith",
        "message": "Please call back regarding test results",
        "urgency": "urgent",
    }

    response = client.post(
        "/api/receptionist/messages/",
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["caller_name"] == "Bob Martin"
    assert data["recipient"] == "Dr. Smith"


if __name__ == "__main__":
    pytest.main(["-v"])