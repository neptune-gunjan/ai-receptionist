# ReceptionistAgent — Skills & Guardrails


## Role

Pre-call business intelligence agent.

Runs **before customer calls start**.

Creates a `BusinessContext` that the `OrchestratorAgent` uses to provide
accurate, business-specific customer conversations.

The ReceptionistAgent prepares the AI receptionist by understanding:

- Business information
- Services/products
- Working hours
- Customer FAQs
- Pricing information
- Appointment rules
- Escalation rules
- Customer handling instructions


---

# Inputs


| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `business_info` | string | Yes | Raw business description provided by owner |
| `business_name` | string | No | Business name if available |
| `contact_details` | dict | No | Phone, email, website |
| `manual_settings` | dict | No | Dashboard configured receptionist rules |


Example Input:
ABC Dental Clinic

Services:

Dental Cleaning
Root Canal
Dental Implant

Working Hours:
9 AM - 8 PM

Location:
Jaipur Rajasthan

Appointment:
Required



---

# Outputs — `BusinessContext`


| Field | Type | Description |
|-------|------|-------------|
| `business_name` | str | Extracted business name |
| `business_type` | str | Type of business |
| `description` | str | Business overview |
| `phone_number` | str | Business contact number |
| `email` | str | Business email |
| `website` | str | Business website |
| `address` | str | Complete business address |
| `city` | str | Business city |
| `services` | list[str] | Available services/products |
| `location` | str | Business location |
| `working_hours` | str | Business timings |
| `holidays` | list[str] | Business holidays |
| `pricing_information` | str | Available pricing details |
| `faq` | list[dict] | Generated customer FAQs |
| `appointment_required` | bool | Whether booking is required |
| `available_slots` | list[str] | Available appointment timings |
| `call_handling_rules` | list[str] | Conversation rules |
| ` escalation_rules` | list[str] | Human transfer conditions |
| `raw_business_info` | str | Original business information |
| `receptionist_status` | str | completed / fallback_used |


Example Output:

```json
{
  "business_name": "ABC Dental Clinic",

  "business_type": "Dental Clinic",

  "services": [
    "Dental Cleaning",
    "Root Canal"
  ],

  "working_hours": "9 AM - 8 PM",

  "appointment_required": true,

  "faq": [
    {
      "question": "What are your working hours?",
      "answer": "We are open from 9 AM to 8 PM."
    }
  ],

  "receptionist_status": "completed"
}