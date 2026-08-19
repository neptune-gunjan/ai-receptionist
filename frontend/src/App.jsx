import React, { useMemo, useState } from "react";

import Header from "./components/Header";
import CallSimulator from "./components/CallSimulator";
import BusinessProfile from "./components/BusinessProfile";
import Appointments from "./components/Appointments";
import CallerMessages from "./components/CallerMessages";
import CallSessions from "./components/CallSessions";
// import Campaigns from "./components/Campaigns";

export default function App() {
  const [activeTab, setActiveTab] = useState("simulator");

  const currentPage = useMemo(() => {
    switch (activeTab) {
      case "profile":
        return <BusinessProfile />;

      case "appointments":
        return <Appointments />;

      case "messages":
        return <CallerMessages />;

      case "sessions":
        return <CallSessions />;

      case "campaigns":
        return <Campaigns />;

      case "simulator":
      default:
        return <CallSimulator />;
    }
  }, [activeTab]);

  return (
    <div className="app">
      <Header
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        aiStatus="online"
      />

      <main className="app-content">
        {currentPage}
      </main>
    </div>
  );
}