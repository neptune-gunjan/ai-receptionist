# ⚡ Vox AI Receptionist — Realtime Voice AI Front Desk Agent

Vox AI Receptionist is an enterprise-grade, multi-lingual, real-time AI Front Desk Receptionist powered by **FastAPI**, **Gemini 2.0/3.1 Multimodal Live API**, **Twilio Voice Media Streams**, and a modern **React + Vite** dashboard.

It seamlessly handles caller inquiries, books appointment dates, takes detailed caller messages, answers business FAQs, and streams low-latency bi-directional voice audio across multiple regional languages.

---

## ✨ Features

- 🎙️ **Real-Time Bi-Directional Voice Streaming**: Ultra-low latency voice conversations powered by Gemini Live WebSockets & G.711 / PCM audio transcoding.
- 🌐 **Multi-Lingual Voice Personas**:
  - **Priya**: Warm Front Desk Receptionist — *Indian English* (`en-IN`)
  - **Sarah**: Professional Front Desk Receptionist — *American English* (`en-US`)
  - **Maitri**: Professional Front Desk Receptionist — *Marathi* (`mr-IN` - मराठी)
  - **Hetal**: Friendly Front Desk Receptionist — *Gujarati* (`gu-IN` - ગુજરાતી)
  - **Noor**: Energetic Front Desk Receptionist — *Punjabi* (`pa-IN` - ਪੰਜਾਬੀ)
- 🏢 **Dynamic Business Profile**: Edit company hours, address, services offered, and custom FAQs in real time without restarting services.
- 📅 **Automated Appointment Booking**: Collects customer names, service requests, dates, and times into SQLite/PostgreSQL models.
- 📥 **Caller Message Logging**: Captures caller messages, callback phone numbers, recipient departments, and urgency levels.
- 💻 **Modern React Dashboard**: Sleek glassmorphism UI built with React 18, Vite 5, Vanilla CSS design system, and Lucide icons.
- 🛡️ **Resilient Caching**: Redis cache wrapper with automatic, transparent in-memory dictionary fallback when Redis is offline.
- 🐳 **Production Containerized**: Single multi-stage `Dockerfile` and `docker-compose.yml` for instant cloud deployment.

---

## 📁 Repository Structure

```
Ai Receptionist/
├── Dockerfile                  # Multi-stage production build (Node 20 + Python 3.11)
├── docker-compose.yml          # Container orchestration (App + Redis)
├── README.md                   # System documentation
├── .env.example                # Template environment variables
├── .gitignore                  # Git ignore rules
│
├── backend/                    # Python FastAPI Async Backend
│   ├── main.py                 # FastAPI application routes & WebSocket stream server
│   ├── models.py               # SQLAlchemy Async database models
│   ├── database.py             # Async engine & session factory
│   ├── config.py               # Pydantic settings & environment manager
│   ├── cache.py                # Async Redis cache with in-memory fallback
│   ├── test_receptionist.py    # Pytest unit & API integration test suite
│   ├── requirements.txt        # Python backend dependencies
│   ├── pytest.ini              # Pytest configuration
│   └── chat/                   # AI Agent & Voice Engine
│       ├── agent.py            # System prompts & multi-accent voice profiles
│       ├── gemini_recruiter.py # Realtime Gemini Live WebSocket audio bridge
│       └── retry_manager.py    # Outbound call retry & scheduling manager
│
└── frontend/                   # React 18 + Vite 5 Web Dashboard
    ├── package.json            # React dependencies & Vite build scripts
    ├── vite.config.js          # Vite dev server & proxy settings
    ├── index.html              # HTML entry point
    └── src/
        ├── App.jsx             # Main dashboard view
        ├── index.css           # Glassmorphism design system
        ├── api/client.js       # Fetch API client for FastAPI endpoints
        └── components/         # React UI Components
            ├── Header.jsx          # Navbar & live status indicator
            ├── CallSimulator.jsx   # Interactive AI Voice Call simulator
            ├── BusinessProfile.jsx # Knowledge base & persona selector
            ├── Appointments.jsx    # Scheduled appointments table
            ├── CallerMessages.jsx  # Caller message log table
            ├── CallSessions.jsx    # Live & past call session history
            └── Campaigns.jsx       # Automated AI call campaigns
```

---

## 🛠️ Quick Start Guide

### Prerequisites
- Python 3.10+
- Node.js 18+
- Gemini API Key (Get free from [Google AI Studio](https://aistudio.google.com/))

---

### 1. Environment Setup

Create `.env` inside `backend/.env`:

```env
# Database & Cache
DATABASE_URL=sqlite+aiosqlite:///./receptionist.db
REDIS_URL=redis://localhost:6379/0
DEBUG=False
SECRET_KEY=change-me-in-production
ALLOWED_ORIGINS=*

# Gemini API Key
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_SUMMARY_MODEL=gemini-2.0-flash

# Twilio Telephony (Optional for real phone calls)
TWILIO_ACCOUNT_SID=your_twilio_account_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_PHONE_NUMBER=+18005550199
PUBLIC_URL=https://your-domain.ngrok-free.app
```

---

## 🌐 Setting Up `PUBLIC_URL` (For Twilio & Real Phone Calls)

`PUBLIC_URL` is the publicly accessible HTTP/HTTPS domain of your backend server. Twilio requires `PUBLIC_URL` to send incoming call webhooks and stream live bi-directional audio.

### Option A: Local Testing via ngrok (Recommended for Development)

1. Start your backend server locally on port `8000`:
   ```bash
   python3 -m uvicorn backend.main:app --reload --port 8000
   ```

2. Open a separate terminal and start **ngrok**:
   ```bash
   ngrok http 8000
   ```

3. Copy the generated HTTPS forwarding URL (e.g. `https://a1b2c3d4.ngrok-free.app`).

4. Add `PUBLIC_URL` to your `backend/.env`:
   ```env
   PUBLIC_URL=https://a1b2c3d4.ngrok-free.app
   ```

5. Configure Webhooks in **Twilio Console**:
   - Go to **Twilio Console** → **Phone Numbers** → **Active Numbers**.
   - Under **Voice & Fax** → **A Call Comes In**:
     - Select **Webhook**.
     - Set URL to: `https://a1b2c3d4.ngrok-free.app/outgoing-call/` (HTTP POST).
   - Save changes. Now, any call to your Twilio phone number will trigger **Maya AI Receptionist** live!

---

### Option B: Production Server Domain

In production, set `PUBLIC_URL` to your server's registered domain name:

```env
PUBLIC_URL=https://receptionist.yourcompany.com
```

- Ensure your domain has an active SSL/TLS certificate (HTTPS is mandatory for Twilio WebSockets).

### 2. Local Development

#### Start Backend (Terminal 1):
```bash
python3 -m uvicorn backend.main:app --reload --port 8000
```
*API running at `http://127.0.0.1:8000`*

#### Start Frontend (Terminal 2):
```bash
cd frontend
npm install
npm run dev
```
*React Dashboard running at `http://localhost:5173`*

---

### 3. Production Deployment with Docker

Build and run using Docker Compose:

```bash
docker compose up -d --build
```
*Access production dashboard at `http://localhost:8000`*

---

## 🧪 Testing

Run the automated Pytest suite:

```bash
.venv/bin/pytest backend/test_receptionist.py -v
```

**Passing Output**:
```
backend/test_receptionist.py::test_healthcheck PASSED        [ 25%]
backend/test_receptionist.py::test_business_profile PASSED   [ 50%]
backend/test_receptionist.py::test_appointments PASSED       [ 75%]
backend/test_receptionist.py::test_call_messages PASSED      [100%]
======================== 4 passed in 8.41s ========================
```

---

## 🔗 Key API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health/` | API Healthcheck |
| `GET` | `/api/receptionist/business-profile/` | Fetch Business Profile & Knowledge Base |
| `POST` | `/api/receptionist/business-profile/` | Update Business Profile & Persona Settings |
| `GET` | `/api/receptionist/appointments/` | List Scheduled Customer Appointments |
| `POST` | `/api/receptionist/appointments/` | Create New Appointment |
| `GET` | `/api/receptionist/messages/` | List Logged Caller Messages |
| `POST` | `/api/receptionist/messages/` | Save New Caller Message |
| `POST` | `/api/receptionist/call/` | Initiate AI Voice Call Session |
| `WS` | `/ws` | Real-Time Gemini Live Audio Stream |

---

## 📄 License
MIT License. Built for production AI Receptionist workflows.
