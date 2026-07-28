import React, { useState } from 'react';
import Header from './components/Header';
import CallSimulator from './components/CallSimulator';
import BusinessProfile from './components/BusinessProfile';
import Appointments from './components/Appointments';
import CallerMessages from './components/CallerMessages';
import CallSessions from './components/CallSessions';
import Campaigns from './components/Campaigns';

export default function App() {
  const [activeTab, setActiveTab] = useState('simulator');

  const renderTabContent = () => {
    switch (activeTab) {
      case 'simulator':
        return <CallSimulator />;
      case 'profile':
        return <BusinessProfile />;
      case 'appointments':
        return <Appointments />;
      case 'messages':
        return <CallerMessages />;
      case 'sessions':
        return <CallSessions />;
      case 'campaigns':
        return <Campaigns />;
      default:
        return <CallSimulator />;
    }
  };

  return (
    <>
      <Header activeTab={activeTab} setActiveTab={setActiveTab} />
      <main className="app-content">{renderTabContent()}</main>
    </>
  );
}
