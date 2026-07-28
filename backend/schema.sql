-- =============================================================================
-- AI Receptionist & Voice Agent System — PostgreSQL Database Schema DDL
-- Database: PostgreSQL 13+
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Call Sessions Table
CREATE TABLE IF NOT EXISTS chat_callsession (
    id SERIAL PRIMARY KEY,
    call_sid VARCHAR(100) DEFAULT '' NOT NULL,
    candidate_name VARCHAR(200) DEFAULT 'Caller' NOT NULL,
    candidate_phone VARCHAR(20) DEFAULT '' NOT NULL,
    job_description TEXT DEFAULT '',
    resume_text TEXT DEFAULT '',
    transcript JSONB DEFAULT '[]'::jsonb NOT NULL,
    notes JSONB DEFAULT '{}'::jsonb NOT NULL,
    summary TEXT DEFAULT '',
    intent_score INTEGER NULL,
    call_outcome VARCHAR(30) DEFAULT '',
    call_channel VARCHAR(20) DEFAULT 'web',
    call_type VARCHAR(30) DEFAULT 'receptionist', -- 'receptionist' or 'screening'
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL,
    ended_at TIMESTAMPTZ NULL,
    interview_context JSONB DEFAULT '{}'::jsonb NOT NULL,
    dimension_scores JSONB NULL,
    eval_confidence DOUBLE PRECISION NULL,
    eval_reasoning TEXT DEFAULT '',
    candidate_summary JSONB NULL,
    session_token VARCHAR(36) DEFAULT '' NOT NULL,
    session_data JSONB DEFAULT '{}'::jsonb NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_callsession_call_sid ON chat_callsession(call_sid);
CREATE INDEX IF NOT EXISTS idx_chat_callsession_candidate_phone ON chat_callsession(candidate_phone);
CREATE INDEX IF NOT EXISTS idx_chat_callsession_session_token ON chat_callsession(session_token);
CREATE INDEX IF NOT EXISTS idx_chat_callsession_call_type ON chat_callsession(call_type);


-- 2. Business Profile Table (AI Receptionist Business Context)
CREATE TABLE IF NOT EXISTS business_profile (
    id SERIAL PRIMARY KEY,
    company_name VARCHAR(200) DEFAULT 'Acme Corp' NOT NULL,
    business_hours VARCHAR(500) DEFAULT 'Mon-Fri 9:00 AM - 5:00 PM' NOT NULL,
    address VARCHAR(500) DEFAULT '123 Innovation Way, Tech Suite 100' NOT NULL,
    phone_number VARCHAR(50) DEFAULT '',
    voice_id VARCHAR(50) DEFAULT 'priya',
    greeting_message TEXT DEFAULT '',
    services_and_faqs JSONB DEFAULT '{"services": [], "faqs": []}'::jsonb NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL
);


-- 3. Appointments Table (Scheduled by AI Receptionist)
CREATE TABLE IF NOT EXISTS appointment (
    id SERIAL PRIMARY KEY,
    call_session_id INTEGER REFERENCES chat_callsession(id) ON DELETE SET NULL NULL,
    customer_name VARCHAR(200) NOT NULL,
    customer_phone VARCHAR(50) NOT NULL,
    service_type VARCHAR(200) DEFAULT 'General Consultation' NOT NULL,
    appointment_time TIMESTAMPTZ NOT NULL,
    notes TEXT DEFAULT '',
    status VARCHAR(50) DEFAULT 'scheduled' NOT NULL, -- 'scheduled', 'completed', 'cancelled'
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_appointment_call_session_id ON appointment(call_session_id);
CREATE INDEX IF NOT EXISTS idx_appointment_status ON appointment(status);
CREATE INDEX IF NOT EXISTS idx_appointment_time ON appointment(appointment_time);


-- 4. Call Messages Table (Messages logged by AI Receptionist)
CREATE TABLE IF NOT EXISTS call_message (
    id SERIAL PRIMARY KEY,
    call_session_id INTEGER REFERENCES chat_callsession(id) ON DELETE SET NULL NULL,
    caller_name VARCHAR(200) NOT NULL,
    caller_phone VARCHAR(50) DEFAULT '',
    recipient VARCHAR(200) DEFAULT 'Front Desk' NOT NULL,
    message TEXT NOT NULL,
    urgency VARCHAR(20) DEFAULT 'normal' NOT NULL, -- 'normal', 'urgent'
    status VARCHAR(20) DEFAULT 'unread' NOT NULL, -- 'unread', 'read', 'archived'
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_call_message_call_session_id ON call_message(call_session_id);
CREATE INDEX IF NOT EXISTS idx_call_message_urgency ON call_message(urgency);
CREATE INDEX IF NOT EXISTS idx_call_message_status ON call_message(status);


-- 5. Outbound Campaigns Table
CREATE TABLE IF NOT EXISTS chat_campaign (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    job_description TEXT DEFAULT '',
    voice_id VARCHAR(50) DEFAULT 'priya',
    delay_seconds INTEGER DEFAULT 30,
    status VARCHAR(20) DEFAULT 'draft' NOT NULL, -- 'draft', 'running', 'paused', 'completed'
    total_uploaded INTEGER DEFAULT 0,
    valid_count INTEGER DEFAULT 0,
    invalid_count INTEGER DEFAULT 0,
    duplicate_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL,
    started_at TIMESTAMPTZ NULL,
    completed_at TIMESTAMPTZ NULL
);


-- 6. Campaign Candidates Table
CREATE TABLE IF NOT EXISTS chat_campaigncandidate (
    id SERIAL PRIMARY KEY,
    campaign_id INTEGER REFERENCES chat_campaign(id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    status VARCHAR(20) DEFAULT 'pending' NOT NULL, -- 'pending', 'calling', 'completed', 'failed'
    call_sid VARCHAR(100) DEFAULT '',
    call_duration INTEGER DEFAULT 0,
    call_outcome VARCHAR(50) DEFAULT '',
    transcript JSONB DEFAULT '[]'::jsonb NOT NULL,
    notes JSONB DEFAULT '{}'::jsonb NOT NULL,
    ai_summary TEXT DEFAULT '',
    interest_level VARCHAR(30) DEFAULT '',
    is_valid BOOLEAN DEFAULT TRUE,
    is_duplicate BOOLEAN DEFAULT FALSE,
    validation_error VARCHAR(200) DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP NOT NULL,
    called_at TIMESTAMPTZ NULL,
    ended_at TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_campaigncandidate_campaign_id ON chat_campaigncandidate(campaign_id);
CREATE INDEX IF NOT EXISTS idx_chat_campaigncandidate_status ON chat_campaigncandidate(status);
