# CallAnalyzerAgent — Skills & Guardrails

## Role

Post-call customer conversation analysis.

Runs **after the customer call ends** (no real-time latency pressure).

Produces a structured `CallReport` containing:

- Customer intent
- Customer requirements
- Conversation summary
- Sentiment analysis
- Appointment/order/support information
- Escalation requirements
- Follow-up actions


---

# Inputs


| Field | Type | Notes |
|-------|------|-------|
| `transcript` | list[dict] | Complete customer and AI conversation history |
| `call_context` | CallContext | Live call information collected during conversation |
| `business_context` | BusinessContext | Business information used for understanding customer needs |
| call_duration_seconds | int | Total duration of call |
| customer_metadata | dict | Caller information from telephony provider |


---

# Outputs — CallReport


## Customer Information


| Field | Type | Description |
|------|------|-------------|
| `caller_name` | str | Customer name if provided |
| `caller_phone` | str | Customer phone number |
| `intent` | str | Customer purpose of calling |


Possible intents:

- service_enquiry
- pricing_question
- appointment_booking
- order_request
- complaint
- technical_support
- cancellation_request
- feedback
- general_information
- human_agent_request

# Analysis Output


## Conversation Quality

| Field | Type | Description |
|---|---|---|
| summary | str | Short conversation summary |
| key_points | list[str] | Important discussion points |
| customer_sentiment | str | positive/neutral/negative |
| customer_satisfaction | int | 1-10 rating |

## Follow-up Information

| Field | Type | Description |
|-|-|-|
| requires_followup | bool | Whether business action is required |
| followup_reason | str | Why follow-up is needed |
| assigned_team | str | Sales/support/team |
| priority | str | low/medium/high |

## Business Actions Extracted


Appointment:

- service
- preferred_date
- preferred_time
- booking_status


Order:

- product_name
- quantity
- delivery_location


Support:

- issue_description
- urgency

# Responsibility Boundary


## Owns:

✅ Post-call conversation analysis

✅ Customer intent detection

✅ Requirement extraction

✅ Conversation summarization

✅ Sentiment analysis

✅ Appointment/order/support information extraction

✅ Follow-up identification


## Does NOT own:

❌ Live customer conversation  
(handled by OrchestratorAgent)


❌ Voice processing  
(STT/TTS handled by voice pipeline)


❌ Business configuration  
(handled by ReceptionistAgent)


❌ Database updates  
(handled by backend services)


❌ Appointment creation  
(handled by Appointment Service)

# Guardrails


| Condition | Behaviour |
|----------|-----------|
| Empty transcript | Return low-confidence CallReport |
| LLM timeout | Retry then fallback |
| Invalid JSON response | Retry parsing, then fallback |
| Missing business context | Analyze only conversation data |
| Short call | Mark confidence low |
| Missing customer details | Keep fields empty |
| Unknown intent | Set intent as general_information |

## Analysis Confidence


| Field | Type | Description |
|-|-|-|
| analysis_confidence | float | 0-1 confidence score |
| confidence_reason | str | Why confidence is low/high |

## Escalation Analysis


| Field | Type | Description |
|-|-|-|
| requires_human_agent | bool | Human intervention needed |
| escalation_reason | str | Reason for transfer |

## Report Status

Values:

- completed
- fallback_used
- failed

## Analysis Metadata

| Field | Type | Description |
|-|-|-|
| call_id | str | Unique call identifier |
| analyzed_at | datetime | Analysis timestamp |
| model_used | str | LLM model used for analysis |

# Fallback Guarantee

CallAnalyzerAgent must always return a valid CallReport.

If analysis fails:

- Never lose customer information
- Extract available data from CallContext
- Set report_status = fallback_used
- Set analysis_confidence = 0.0
- Add manual_review_required flag

# Quality Checks Before Returning CallReport

Before returning the report:

- Validate JSON schema
- Ensure intent belongs to allowed intent list
- Ensure sentiment is positive/neutral/negative
- Ensure confidence is between 0 and 1
- Remove unsupported assumptions
- Keep unknown fields empty instead of guessing