import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthcheck():
    response = client.get("/health/")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ok"
    assert "timestamp" in data
    assert "version" in data


def test_business_profile():
    response = client.get("/api/receptionist/business-profile/")

    assert response.status_code == 200

    payload = {
        "company_name": "Test Receptionist Clinic",
        "business_hours": "Mon-Sat 8:00 AM - 6:00 PM",
        "address": "456 Health Ave",
        "phone_number": "+15551234567",
        "voice_id": "priya",
        "greeting_message": "Welcome to our clinic.",
        "services": [
            "General Consultation",
            "Dental Care"
        ],
        "faqs": [
            {
                "question": "Do you accept walk-ins?",
                "answer": "Yes"
            }
        ]
    }

    response = client.post(
        "/api/receptionist/business-profile/",
        json=payload,
    )

    assert response.status_code == 200

    data = response.json()["profile"]

    assert data["company_name"] == payload["company_name"]
    assert data["business_hours"] == payload["business_hours"]
    assert data["address"] == payload["address"]
    assert data["phone_number"] == payload["phone_number"]
    assert data["voice_id"] == payload["voice_id"]
    assert data["services"] == payload["services"]
    assert data["faqs"] == payload["faqs"]


def test_create_and_list_appointments():

    payload = {
        "customer_name": "Jane Doe",
        "customer_phone": "+15559876543",
        "service_type": "General Consultation",
        "appointment_time": "2026-08-01T10:00:00Z",
        "notes": "First time patient"
    }

    response = client.post(
        "/api/receptionist/appointments/",
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["customer_name"] == payload["customer_name"]
    assert data["customer_phone"] == payload["customer_phone"]
    assert data["service_type"] == payload["service_type"]
    assert data["status"] == "scheduled"

    response = client.get("/api/receptionist/appointments/")

    assert response.status_code == 200

    appointments = response.json()["appointments"]

    assert isinstance(appointments, list)
    assert any(
        a["customer_phone"] == payload["customer_phone"]
        for a in appointments
    )


def test_create_and_list_messages():

    payload = {
        "caller_name": "Bob Martin",
        "caller_phone": "+15551239876",
        "recipient": "Dr. Smith",
        "message": "Please call back regarding test results",
        "urgency": "urgent"
    }

    response = client.post(
        "/api/receptionist/messages/",
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["caller_name"] == payload["caller_name"]
    assert data["recipient"] == payload["recipient"]
    assert data["message"] == payload["message"]
    assert data["urgency"] == payload["urgency"]

    response = client.get("/api/receptionist/messages/")

    assert response.status_code == 200

    messages = response.json()["messages"]

    assert isinstance(messages, list)
    assert any(
        m["caller_name"] == payload["caller_name"]
        for m in messages
    )


if __name__ == "__main__":
    pytest.main(["-v"])