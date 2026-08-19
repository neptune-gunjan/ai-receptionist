import { useState } from "react";
import { Phone, PhoneOff } from "lucide-react";
import { startTwilioCall } from "../api/client";

export default function CallSimulator() {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [calling, setCalling] = useState(false);
  const [callSid, setCallSid] = useState("");

  async function startCall(e) {
    e.preventDefault();

    try {
      setCalling(true);

      const result = await startTwilioCall({
        to_number: phone,
        caller_name: name,
      });

      setCallSid(result.call_sid);

      alert("Calling " + phone);
    } catch (err) {
      alert(err.message);
      setCalling(false);
    }
  }

  async function endCall() {
    await fetch(`/api/call/${callSid}/end/`, {
      method: "POST",
    });

    setCalling(false);
  }

  return (
    <form onSubmit={startCall}>
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="Name"
      />

      <input
        value={phone}
        onChange={(e) => setPhone(e.target.value)}
        placeholder="+919876543210"
      />

      {!calling ? (
        <button>
          <Phone size={16} />
          Start Call
        </button>
      ) : (
        <button type="button" onClick={endCall}>
          <PhoneOff size={16} />
          End Call
        </button>
      )}
    </form>
  );
}