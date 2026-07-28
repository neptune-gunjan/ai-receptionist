/**
 * API client to connect React frontend to FastAPI backend endpoints.
 */

const API_BASE = '/api';

export async function fetchBusinessProfile() {
  const res = await fetch(`${API_BASE}/receptionist/business-profile/`);
  if (!res.ok) throw new Error('Failed to fetch business profile');
  return res.json();
}

export async function saveBusinessProfile(data) {
  const res = await fetch(`${API_BASE}/receptionist/business-profile/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error('Failed to save business profile');
  return res.json();
}

export async function fetchAppointments() {
  const res = await fetch(`${API_BASE}/receptionist/appointments/`);
  if (!res.ok) throw new Error('Failed to fetch appointments');
  return res.json();
}

export async function fetchMessages() {
  const res = await fetch(`${API_BASE}/receptionist/messages/`);
  if (!res.ok) throw new Error('Failed to fetch caller messages');
  return res.json();
}

export async function initiateCall({ name, phone }) {
  const res = await fetch(`${API_BASE}/receptionist/call/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, phone }),
  });
  if (!res.ok) throw new Error('Failed to start AI Call');
  return res.json();
}

export async function fetchCallSessions() {
  const res = await fetch(`${API_BASE}/sessions/`);
  if (!res.ok) throw new Error('Failed to fetch call sessions');
  return res.json();
}

export async function fetchCampaigns() {
  const res = await fetch(`${API_BASE}/campaigns/`);
  if (!res.ok) throw new Error('Failed to fetch campaigns');
  return res.json();
}
