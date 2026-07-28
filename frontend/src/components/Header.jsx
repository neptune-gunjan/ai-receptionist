import React from "react";
import {
  PhoneCall,
  Building2,
  Calendar,
  MessageSquare,
  Activity,
  Megaphone,
} from "lucide-react";


const NAV_TABS = [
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
  {
    id: "campaigns",
    label: "Campaigns",
    icon: Megaphone,
  },
];


export default function Header({
  activeTab,
  setActiveTab,
  companyName = "Vox AI Receptionist",
  aiStatus = "online",
}) {


  const isOnline =
    aiStatus?.toLowerCase() === "online";


  return (
    <header className="app-header">

      <div className="header-container">


        {/* Brand */}
        <div className="brand">

          <div className="brand-icon">
            <PhoneCall size={20} />
          </div>


          <span className="brand-text">
            {companyName}
          </span>

        </div>



        {/* Navigation */}
        <nav className="nav-tabs">

          {NAV_TABS.map((tab) => {

            const Icon = tab.icon;

            const active =
              activeTab === tab.id;


            return (

              <button
                key={tab.id}
                className={`nav-tab ${
                  active
                    ? "active"
                    : ""
                }`}
                onClick={() =>
                  setActiveTab(tab.id)
                }
              >

                <Icon size={16} />

                <span>
                  {tab.label}
                </span>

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

          <span>
            {isOnline
              ? "AI Online"
              : "AI Offline"}
          </span>

        </div>


      </div>

    </header>
  );
}