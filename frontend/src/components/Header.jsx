import React, { useEffect, useMemo, useState } from "react";
import {
  PhoneCall,
  Building2,
  Calendar,
  MessageSquare,
  Activity,
  Megaphone,
} from "lucide-react";

import { fetchBusinessProfile } from "../api/client";

export default function Header({
  activeTab,
  setActiveTab,
  aiStatus = "online",
}) {
  const [companyName, setCompanyName] = useState("AI Receptionist");

  useEffect(() => {
    loadBusinessProfile();
  }, []);

  async function loadBusinessProfile() {
    try {
      const profile = await fetchBusinessProfile();

      setCompanyName(
        profile.company_name || "AI Receptionist"
      );
    } catch (error) {
      console.error(error);
    }
  }

  const navTabs = useMemo(
    () => [
      {
        id: "simulator",
        label: "AI Receptionist",
        icon: PhoneCall,
      },
      {
        id: "profile",
        label: "Business Profile",
        icon: Building2,
      },
      {
        id: "appointments",
        label: "Appointments",
        icon: Calendar,
      },
      {
        id: "messages",
        label: "Caller Messages",
        icon: MessageSquare,
      },
      {
        id: "sessions",
        label: "Call Sessions",
        icon: Activity,
      },
    ],
    []
  );

  const isOnline = aiStatus.toLowerCase() === "online";

  return (
    <header className="app-header">
      <div className="header-container">
        {/* Brand */}
        <div className="brand">
          <div className="brand-icon">
            <PhoneCall size={20} />
          </div>

          <div className="brand-details">
            <h2 className="brand-title">
              {companyName}
            </h2>

            <small className="brand-subtitle">
              AI Receptionist Dashboard
            </small>
          </div>
        </div>

        {/* Navigation */}
        <nav className="nav-tabs">
          {navTabs.map((tab) => {
            const Icon = tab.icon;

            return (
              <button
                key={tab.id}
                type="button"
                aria-label={tab.label}
                className={`nav-tab ${
                  activeTab === tab.id ? "active" : ""
                }`}
                onClick={() =>
                  setActiveTab(tab.id)
                }
              >
                <Icon size={17} />

                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>

        {/* AI Status */}
        <div className="status-indicator">
          <span
            className={
              isOnline
                ? "dot-live"
                : "dot-offline"
            }
          />

          <span className="status-text">
            {isOnline
              ? "AI Online"
              : "AI Offline"}
          </span>
        </div>
      </div>
    </header>
  );
}