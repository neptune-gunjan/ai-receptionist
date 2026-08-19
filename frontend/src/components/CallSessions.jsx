import React, { useState, useEffect, useCallback } from "react";
import {
  Activity,
  RefreshCw,
  Phone,
  Clock,
  User,
} from "lucide-react";
import { fetchCallSessions } from "../api/client";

export default function CallSessions() {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadSessions = useCallback(async (refresh = false) => {
    try {
      if (refresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      const response = await fetchCallSessions();

      setSessions(response.sessions || []);
    } catch (err) {
      console.error(err);
      setError("Unable to load call sessions.");
      setSessions([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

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

  const getOutcomeBadge = (outcome = "") => {
    switch (outcome.toLowerCase()) {
      case "completed":
        return "badge-success";

      case "failed":
      case "busy":
      case "no-answer":
        return "badge-danger";

      case "in-progress":
      case "ongoing":
        return "badge-warning";

      default:
        return "badge-scheduled";
    }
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
        Loading Call Sessions...
      </div>
    );
  }

  return (
    <div className="card">

      <div className="card-header">

        <h2 className="card-title">
          <Activity size={20} color="#6366f1" />
          Call Sessions
        </h2>

        <button
          className="btn btn-secondary"
          onClick={() => loadSessions(true)}
          disabled={refreshing}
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
              <th>Caller</th>
              <th>Phone</th>
              <th>Channel</th>
              <th>Type</th>
              <th>Created</th>
              <th>Ended</th>
              <th>Outcome</th>
            </tr>
          </thead>

          <tbody>

            {sessions.length === 0 ? (
              <tr>
                <td
                  colSpan="8"
                  style={{
                    textAlign: "center",
                    padding: "2rem",
                  }}
                >
                  No call sessions found.
                </td>
              </tr>
            ) : (
              sessions.map((session) => (
                <tr key={session.id}>

                  <td
                    style={{
                      fontFamily: "monospace",
                      fontSize: ".82rem",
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
                      }}
                    >
                      <User size={14} />
                      {session.caller_name || "-"}
                    </div>
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".4rem",
                      }}
                    >
                      <Phone size={14} />
                      {session.caller_phone || "-"}
                    </div>
                  </td>

                  <td>{session.call_channel}</td>

                  <td
                    style={{
                      textTransform: "capitalize",
                    }}
                  >
                    {session.call_type}
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".3rem",
                      }}
                    >
                      <Clock size={13} />
                      {formatDate(session.created_at)}
                    </div>
                  </td>

                  <td>
                    {formatDate(session.ended_at)}
                  </td>

                  <td>
                    <span
                      className={`badge ${getOutcomeBadge(
                        session.call_outcome
                      )}`}
                    >
                      {session.call_outcome || "Pending"}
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