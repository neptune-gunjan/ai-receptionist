import React, { useState, useEffect, useCallback } from "react";
import {
  MessageSquare,
  RefreshCw,
  AlertCircle,
  Phone,
  User,
  Clock,
} from "lucide-react";
import { fetchMessages } from "../api/client";

export default function CallerMessages() {
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadMessages = useCallback(async (refresh = false) => {
    try {
      if (refresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      const response = await fetchMessages();

      setMessages(response.messages || []);
    } catch (err) {
      console.error(err);
      setError("Unable to load caller messages.");
      setMessages([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadMessages();
  }, [loadMessages]);

  const getUrgencyBadge = (urgency = "normal") => {
    switch (urgency.toLowerCase()) {
      case "urgent":
        return "badge-danger";

      case "normal":
      default:
        return "badge-success";
    }
  };

  const getStatusBadge = (status = "unread") => {
    switch (status.toLowerCase()) {
      case "read":
        return "badge-success";

      case "archived":
        return "badge-secondary";

      default:
        return "badge-warning";
    }
  };

  const formatDate = (date) => {
    if (!date) return "-";

    return new Date(date).toLocaleString([], {
      month: "short",
      day: "numeric",
      year: "numeric",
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
        Loading caller messages...
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          <MessageSquare size={20} color="#6366f1" />
          Caller Messages
        </h2>

        <button
          className="btn btn-secondary"
          onClick={() => loadMessages(true)}
          disabled={refreshing}
        >
          <RefreshCw
            size={15}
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
              <th>Status</th>
              <th>Created</th>
            </tr>
          </thead>

          <tbody>
            {messages.length === 0 ? (
              <tr>
                <td
                  colSpan="7"
                  style={{
                    textAlign: "center",
                    padding: "2rem",
                  }}
                >
                  No caller messages found.
                </td>
              </tr>
            ) : (
              messages.map((message) => (
                <tr key={message.id}>
                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".5rem",
                      }}
                    >
                      <User size={15} />
                      {message.caller_name}
                    </div>
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".5rem",
                      }}
                    >
                      <Phone size={14} />
                      {message.caller_phone}
                    </div>
                  </td>

                  <td>{message.recipient}</td>

                  <td
                    style={{
                      maxWidth: "350px",
                      whiteSpace: "pre-wrap",
                    }}
                  >
                    {message.message}
                  </td>

                  <td>
                    <span
                      className={`badge ${getUrgencyBadge(
                        message.urgency
                      )}`}
                    >
                      {message.urgency === "urgent" && (
                        <AlertCircle size={12} />
                      )}

                      {message.urgency}
                    </span>
                  </td>

                  <td>
                    <span
                      className={`badge ${getStatusBadge(
                        message.status
                      )}`}
                    >
                      {message.status}
                    </span>
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".4rem",
                      }}
                    >
                      <Clock size={14} />
                      {formatDate(message.created_at)}
                    </div>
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