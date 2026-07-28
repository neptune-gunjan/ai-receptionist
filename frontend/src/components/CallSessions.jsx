import React, { useState, useEffect, useCallback } from "react";
import {
  Activity,
  RefreshCw,
  PhoneIncoming,
  PhoneOutgoing,
  Clock,
} from "lucide-react";
import { fetchCallSessions } from "../api/client";

export default function CallSessions() {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadSessions = useCallback(async (isRefresh = false) => {
    try {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      const response = await fetchCallSessions();

      if (response?.sessions && Array.isArray(response.sessions)) {
        setSessions(response.sessions);
      } else if (Array.isArray(response)) {
        setSessions(response);
      } else {
        setSessions([]);
      }
    } catch (err) {
      console.error("Failed to load call sessions:", err);
      setError(err.message || "Unable to load call sessions.");
      setSessions([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const getStatusBadge = (status = "") => {
    switch (status.toLowerCase()) {
      case "completed":
        return "badge-success";

      case "in-progress":
      case "ongoing":
        return "badge-warning";

      case "failed":
      case "busy":
      case "no-answer":
        return "badge-danger";

      default:
        return "badge-scheduled";
    }
  };

  const formatDate = (date) => {
    if (!date) return "-";

    return new Date(date).toLocaleString([], {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  if (loading) {
    return (
      <div
        className="card"
        style={{
          textAlign: "center",
          padding: "3rem",
        }}
      >
        Loading call sessions...
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Activity size={20} color="#6366f1" />
          Call Sessions History
        </h2>

        <button
          className="btn btn-secondary"
          onClick={() => loadSessions(true)}
          disabled={refreshing}
          style={{ padding: "0.45rem 0.9rem" }}
        >
          <RefreshCw
            size={14}
            className={refreshing ? "spin" : ""}
          />
          {refreshing ? "Refreshing..." : "Refresh"}
        </button>
      </div>

      {error && (
        <div
          style={{
            background: "#fee2e2",
            color: "#b91c1c",
            padding: "12px",
            borderRadius: "8px",
            marginBottom: "16px",
          }}
        >
          {error}
        </div>
      )}

      <div className="table-responsive">
        <table className="data-table">
          <thead>
            <tr>
              <th>Call SID</th>
              <th>Direction</th>
              <th>From</th>
              <th>To</th>
              <th>Date & Time</th>
              <th>Status</th>
            </tr>
          </thead>

          <tbody>
            {sessions.length === 0 ? (
              <tr>
                <td
                  colSpan="6"
                  style={{
                    textAlign: "center",
                    padding: "2rem",
                    color: "var(--text-muted)",
                  }}
                >
                  No call sessions found.
                </td>
              </tr>
            ) : (
              sessions.map((session) => (
                <tr
                  key={session.id || session.call_sid}
                >
                  <td
                    style={{
                      fontFamily: "monospace",
                      fontSize: ".85rem",
                    }}
                  >
                    {session.call_sid || "-"}
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".4rem",
                        textTransform: "capitalize",
                      }}
                    >
                      {session.direction ===
                      "outbound" ? (
                        <PhoneOutgoing
                          size={15}
                          color="#6366f1"
                        />
                      ) : (
                        <PhoneIncoming
                          size={15}
                          color="#10b981"
                        />
                      )}

                      {session.direction || "Inbound"}
                    </div>
                  </td>

                  <td>
                    {session.from_number || "-"}
                  </td>

                  <td>{session.to_number || "-"}</td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".35rem",
                        color: "var(--text-muted)",
                      }}
                    >
                      <Clock size={13} />
                      {formatDate(session.created_at)}
                    </div>
                  </td>

                  <td>
                    <span
                      className={`badge ${getStatusBadge(
                        session.status
                      )}`}
                    >
                      {session.status || "Unknown"}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}