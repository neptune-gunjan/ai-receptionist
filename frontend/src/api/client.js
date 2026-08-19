/**
 * API client for Vox AI Receptionist
 * Matches backend/main.py
 */

const API_BASE = "/api";

// Set only if backend requires X-VOX-API-KEY
const API_KEY = "";

async function request(url, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(API_KEY ? { "X-VOX-API-KEY": API_KEY } : {}),
    ...(options.headers || {}),
  };

  const response = await fetch(url, {
    ...options,
    headers,
  });

  let data = {};

  try {
    data = await response.json();
  } catch (_) {}

  if (!response.ok) {
    throw new Error(data.detail || "Request failed");
  }

  return data;
}

/* -------------------------------------------------------------------------- */
/* Business Profile */
/* -------------------------------------------------------------------------- */

export function fetchBusinessProfile() {
  return request(`${API_BASE}/receptionist/business-profile/`);
}

export function saveBusinessProfile(profile) {
  return request(`${API_BASE}/receptionist/business-profile/`, {
    method: "POST",
    body: JSON.stringify({
      company_name: profile.company_name,
      business_hours: profile.business_hours,
      address: profile.address,
      phone_number: profile.phone_number,
      voice_id: profile.voice_id,
      greeting_message: profile.greeting_message,
      services: profile.services || [],
      faq: profile.faq || [], // backend expects faq
    }),
  });
}

/* -------------------------------------------------------------------------- */
/* Appointments */
/* -------------------------------------------------------------------------- */

export function fetchAppointments(status = "") {
  const url = status
    ? `${API_BASE}/receptionist/appointments/?status_filter=${encodeURIComponent(status)}`
    : `${API_BASE}/receptionist/appointments/`;

  return request(url);
}

export function createAppointment(data) {
  return request(`${API_BASE}/receptionist/appointments/`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function updateAppointment(id, data) {
  return request(`${API_BASE}/receptionist/appointments/${id}/`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

/* -------------------------------------------------------------------------- */
/* Messages */
/* -------------------------------------------------------------------------- */

export function fetchMessages() {
  return request(`${API_BASE}/receptionist/messages/`);
}

export function createMessage(data) {
  return request(`${API_BASE}/receptionist/messages/`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function updateMessage(id, data) {
  return request(`${API_BASE}/receptionist/messages/${id}/`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

/* -------------------------------------------------------------------------- */
/* Web Simulator Call */
/* -------------------------------------------------------------------------- */

export function initiateCall({ name, phone }) {
  return request(`${API_BASE}/receptionist/call/`, {
    method: "POST",
    body: JSON.stringify({
      name,
      phone,
    }),
  });
}

/* -------------------------------------------------------------------------- */
/* Twilio Phone Call */
/* -------------------------------------------------------------------------- */

export function startTwilioCall({
  to_number,
  caller_name,
  host_url,
  voice_id = "priya",
  business_context = {},
}) {
  return request(`/outgoing-call/`, {
    method: "POST",
    body: JSON.stringify({
      to_number,
      caller_name,
      host_url,
      voice_id,
      business_context,
    }),
  });
}

/* -------------------------------------------------------------------------- */
/* Call Status */
/* -------------------------------------------------------------------------- */

export function getCallStatus(callSid) {
  return request(`${API_BASE}/session/${callSid}/`);
}

/* -------------------------------------------------------------------------- */
/* Call Sessions */
/* -------------------------------------------------------------------------- */

export function fetchCallSessions(limit = 50, offset = 0) {
  return request(
    `${API_BASE}/sessions/?limit=${limit}&offset=${offset}`
  );
}

export function fetchSession(callSid) {
  return request(`${API_BASE}/session/${callSid}/`);
}

export function endCall(callSid) {
  return request(`${API_BASE}/call/${callSid}/end/`, {
    method: "POST",
  });
}

/* -------------------------------------------------------------------------- */
/* Voices */
/* -------------------------------------------------------------------------- */

export function fetchVoices() {
  return request(`${API_BASE}/voices/`);
}