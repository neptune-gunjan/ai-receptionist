import React, { useState, useEffect, useCallback } from "react";
import {
  MessageSquare,
  RefreshCw,
  AlertCircle,
  Phone,
  User,
} from "lucide-react";
import { fetchMessages } from "../api/client";

export default function CallerMessages() {
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadMessages = useCallback(async (isRefresh = false) => {
    try {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      const response = await fetchMessages();

      if (response?.messages && Array.isArray(response.messages)) {
        setMessages(response.messages);
      } else if (Array.isArray(response)) {
        setMessages(response);
      } else {
        setMessages([]);
      }
    } catch (err) {
      console.error("Failed to load messages:", err);
      setError(err.message || "Unable to load caller messages.");
      setMessages([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadMessages();
  }, [loadMessages]);

  const getBadgeClass = (urgency = "") => {
    switch (urgency.toLowerCase()) {
      case "urgent":
      case "high":
        return "badge-urgent";

      case "medium":
        return "badge-warning";

      case "low":
      case "normal":
      default:
        return "badge-normal";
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
        Loading caller messages...
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          <MessageSquare size={20} color="#6366f1" />
          Caller Messages Log
        </h2>

        <button
          className="btn btn-secondary"
          onClick={() => loadMessages(true)}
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
              <th>Caller</th>
              <th>Phone</th>
              <th>Recipient</th>
              <th>Message</th>
              <th>Urgency</th>
            </tr>
          </thead>

          <tbody>
            {messages.length === 0 ? (
              <tr>
                <td
                  colSpan="5"
                  style={{
                    textAlign: "center",
                    padding: "2rem",
                    color: "var(--text-muted)",
                  }}
                >
                  No caller messages found.
                </td>
              </tr>
            ) : (
              messages.map((message) => (
                <tr
                  key={
                    message.id ||
                    `${message.caller_phone}-${message.recipient}`
                  }
                >
                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".5rem",
                        fontWeight: 600,
                      }}
                    >
                      <User
                        size={15}
                        color="#94a3b8"
                      />
                      {message.caller_name || "-"}
                    </div>
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".4rem",
                        color: "var(--text-muted)",
                      }}
                    >
                      <Phone size={14} />
                      {message.caller_phone || "-"}
                    </div>
                  </td>

                  <td>
                    {message.recipient || "-"}
                  </td>

                  <td
                    style={{
                      maxWidth: "400px",
                      whiteSpace: "pre-wrap",
                      lineHeight: 1.5,
                    }}
                  >
                    {message.message || "-"}
                  </td>

                  <td>
                    <span
                      className={`badge ${getBadgeClass(
                        message.urgency
                      )}`}
                    >
                      {message.urgency?.toLowerCase() ===
                        "urgent" && (
                        <AlertCircle size={12} />
                      )}

                      {message.urgency || "Normal"}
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