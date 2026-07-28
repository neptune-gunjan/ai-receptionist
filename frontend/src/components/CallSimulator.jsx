import React, { useState, useRef, useEffect } from "react";
import {
  Phone,
  PhoneOff,
  Send,
  User,
  Bot,
  Sparkles,
} from "lucide-react";
import { initiateCall, fetchBusinessProfile  } from "../api/client";

export default function CallSimulator() {
  const [callerName, setCallerName] = useState("");
  const [callerPhone, setCallerPhone] = useState("");

  const [loading, setLoading] = useState(false);
  const [inCall, setInCall] = useState(false);

  const [userText, setUserText] = useState("");

  const [messages, setMessages] = useState([]);

  const [business, setBusiness] = useState({
    company_name: "",
    ai_name: "",
    welcome_message: "",
    business_hours: "",
  });

  const wsRef = useRef(null);
  const chatEndRef = useRef(null);

  useEffect(() => {
    const loadBusinessProfile = async () => {
      try {
        const profile = await fetchBusinessProfile();

        setBusiness(profile);

        setMessages([
          {
            sender: "agent",
            text:
              profile.welcome_message ||
              `Hello! Welcome to ${profile.company_name}. How may I help you today?`,
            time: new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            }),
          },
        ]);
      } catch (error) {
        console.error(
          "Business profile loading failed:",
          error
        );
      }
    };

    loadBusinessProfile();
  }, []);

  // Auto-scroll chat
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages]);

  // Cleanup socket
  useEffect(() => {
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  const addMessage = (sender, text) => {
    setMessages((prev) => [
      ...prev,
      {
        sender,
        text,
        time: new Date().toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
      },
    ]);
  };

  const connectWebSocket = (token, serverWsUrl) => {
    let wsUrl = serverWsUrl;
    if (!wsUrl) {
      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      const host = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1"
        ? `${window.location.hostname}:8000`
        : window.location.host;
      wsUrl = `${protocol}://${host}/ws?token=${token}`;
    }

    const socket = new WebSocket(wsUrl);
    wsRef.current = socket;

    socket.onopen = () => {
      setLoading(false);
      setInCall(true);

      addMessage(
        "agent",
        `[Line Connected] ${
          business.ai_name || "AI Receptionist"
        } is live. How can I help you today, ${callerName}?`
      );
    };

    socket.onmessage = ({ data }) => {
      try {
        const msg = JSON.parse(data);

        if (msg.text || msg.transcript) {
          addMessage(
            "agent",
            msg.text || msg.transcript
          );
        }
      } catch {
        if (typeof data === "string" && data.trim()) {
          addMessage("agent", data);
        }
      }
    };

    socket.onerror = (error) => {
      console.error("WebSocket Error:", error);
    };

    socket.onclose = () => {
      setInCall(false);
      wsRef.current = null;
    };
  };

  const handleStartCall = async (e) => {
    e.preventDefault();

    if (loading || inCall) return;

    try {
      setLoading(true);

      const response = await initiateCall({
        name: callerName,
        phone: callerPhone,
      });

      connectWebSocket(response.session_token, response.ws_url);
    } catch (err) {
      console.error(err);
      alert(err.message || "Unable to start call.");
      setLoading(false);
    }
  };

  const handleEndCall = () => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    setInCall(false);

    addMessage(
      "agent",
      "Call disconnected. Thank you for calling!"
    );
  };

  const handleSendUserMessage = (e) => {
    e.preventDefault();

    if (!userText.trim() || !inCall) return;

    const text = userText.trim();

    addMessage("user", text);
    setUserText("");

    if (
      wsRef.current &&
      wsRef.current.readyState === WebSocket.OPEN
    ) {
      wsRef.current.send(
        JSON.stringify({
          event: "user_text",
          text,
        })
      );
      return;
    }

    // Fallback reply
    setTimeout(() => {
      let reply =
        "I have noted that. Is there anything else I can help you with?";

      const lower = text.toLowerCase();

      if (
        lower.includes("appointment") ||
        lower.includes("book")
      ) {
        reply =
          `${business.company_name} appointment team will help you schedule a meeting. What date and time works best for you?`;
      } else if (
        lower.includes("hours") ||
        lower.includes("open")
      ) {
        reply =
          `Our office hours are ${business.business_hours}.`;
      }

      addMessage("agent", reply);
    }, 600);
  };

  return (
    <div className="grid-2">
      {/* Left Panel */}

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            <Phone size={20} color="#6366f1" />
            AI Call Simulator
          </h2>

          <span
            className={`badge ${
              inCall
                ? "badge-scheduled"
                : "badge-normal"
            }`}
          >
            {inCall ? "Call Connected" : "Ready"}
          </span>
        </div>

        <form onSubmit={handleStartCall}>
          <div className="form-group">
            <label className="form-label">
              Caller Full Name
            </label>

            <input
              className="form-input"
              type="text"
              value={callerName}
              onChange={(e) =>
                setCallerName(e.target.value)
              }
              required
              disabled={inCall}
            />
          </div>

          <div className="form-group">
            <label className="form-label">
              Caller Phone Number
            </label>

            <input
              className="form-input"
              type="tel"
              value={callerPhone}
              onChange={(e) =>
                setCallerPhone(e.target.value)
              }
              required
              disabled={inCall}
            />
          </div>

          {!inCall ? (
            <button
              className="btn btn-accent"
              type="submit"
              disabled={loading}
              style={{ width: "100%" }}
            >
              <Phone size={18} />
              {loading
                ? "Connecting..."
                : "Start AI Voice Call"}
            </button>
          ) : (
            <button
              className="btn"
              type="button"
              onClick={handleEndCall}
              style={{
                width: "100%",
                background: "var(--danger)",
              }}
            >
              <PhoneOff size={18} />
              Hang Up Call
            </button>
          )}
        </form>
      </div>

      {/* Right Panel */}

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            <Sparkles size={20} color="#10b981" />
            Live Voice Transcript
          </h2>

          {inCall && (
            <span className="badge badge-scheduled">
              Live Audio Line
            </span>
          )}
        </div>

        <div className="chat-container">
          {messages.map((message, index) => (
            <div
              key={index}
              className={`chat-bubble ${message.sender}`}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: ".4rem",
                  fontWeight: 600,
                  fontSize: ".8rem",
                  marginBottom: ".2rem",
                }}
              >
                {message.sender === "agent" ? (
                  <Bot size={14} />
                ) : (
                  <User size={14} />
                )}

                <span>
                  {message.sender === "agent"
                    ? `${business.ai_name || "AI Receptionist"}`
                    : callerName}
                </span>
              </div>

              <p>{message.text}</p>

              <div className="timestamp">
                {message.time}
              </div>
            </div>
          ))}

          <div ref={chatEndRef} />
        </div>

        {inCall && (
          <form
            onSubmit={handleSendUserMessage}
            style={{
              display: "flex",
              gap: ".5rem",
              marginTop: "1rem",
            }}
          >
            <input
              className="form-input"
              value={userText}
              onChange={(e) =>
                setUserText(e.target.value)
              }
              placeholder="Type your message..."
            />

            <button className="btn" type="submit">
              <Send size={16} />
            </button>
          </form>
        )}
      </div>
    </div>
  );
}