import React, { useState, useEffect, useCallback } from "react";
import {
  Building2,
  Save,
  CheckCircle,
} from "lucide-react";
import {
  fetchBusinessProfile,
  saveBusinessProfile,
} from "../api/client";

const initialProfile = {
  company_name: "",
  business_hours: "",
  address: "",
  phone_number: "",
  voice_id: "priya",
  greeting_message: "",
  services: "",
  faqs: "",
};

export default function BusinessProfile() {
  const [profile, setProfile] = useState(initialProfile);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  const loadProfile = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const data = await fetchBusinessProfile();

      setProfile({
        company_name: data.company_name || "",
        business_hours: data.business_hours || "",
        address: data.address || "",
        phone_number: data.phone_number || "",
        voice_id: data.voice_id || "priya",
        greeting_message: data.greeting_message || "",

        services: Array.isArray(data.services)
          ? data.services.join("\n")
          : "",

        faqs: Array.isArray(data.faqs)
          ? data.faqs.join("\n")
          : "",
      });
    } catch (err) {
      console.error(err);
      setError("Unable to load Business Profile.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  function handleChange(e) {
    const { name, value } = e.target;

    setProfile((prev) => ({
      ...prev,
      [name]: value,
    }));
  }

  async function handleSubmit(e) {
    e.preventDefault();

    try {
      setSaving(true);
      setError("");

      await saveBusinessProfile({
        company_name: profile.company_name,
        business_hours: profile.business_hours,
        address: profile.address,
        phone_number: profile.phone_number,
        voice_id: profile.voice_id,
        greeting_message: profile.greeting_message,

        services: profile.services
          .split("\n")
          .map((x) => x.trim())
          .filter(Boolean),

        faqs: profile.faqs
          .split("\n")
          .map((x) => x.trim())
          .filter(Boolean),
      });

      setSaved(true);

      setTimeout(() => setSaved(false), 3000);
    } catch (err) {
      console.error(err);
      setError("Failed to save profile.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div
        className="card"
        style={{
          textAlign: "center",
          padding: "3rem",
        }}
      >
        Loading Business Profile...
      </div>
    );
  }

  return (
    <div
      className="card"
      style={{
        maxWidth: "900px",
        margin: "0 auto",
      }}
    >
      <div className="card-header">
        <h2 className="card-title">
          <Building2 size={20} color="#6366f1" />
          Business Profile
        </h2>

        {saved && (
          <span
            className="badge badge-success"
            style={{
              display: "flex",
              alignItems: "center",
              gap: ".4rem",
            }}
          >
            <CheckCircle size={15} />
            Saved
          </span>
        )}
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

      <form onSubmit={handleSubmit}>

        <div className="grid-2">

          <div className="form-group">
            <label className="form-label">
              Company Name
            </label>

            <input
              className="form-input"
              name="company_name"
              value={profile.company_name}
              onChange={handleChange}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label">
              Phone Number
            </label>

            <input
              className="form-input"
              name="phone_number"
              value={profile.phone_number}
              onChange={handleChange}
            />
          </div>

        </div>

        <div className="grid-2">

          <div className="form-group">
            <label className="form-label">
              Business Hours
            </label>

            <input
              className="form-input"
              name="business_hours"
              value={profile.business_hours}
              onChange={handleChange}
            />
          </div>

          <div className="form-group">
            <label className="form-label">
              Voice
            </label>

            <select
              className="form-select"
              name="voice_id"
              value={profile.voice_id}
              onChange={handleChange}
            >
              <option value="priya">Priya</option>
              <option value="sarah">Sarah</option>
              <option value="maitri">Maitri</option>
              <option value="hetal">Hetal</option>
              <option value="noor">Noor</option>
            </select>

          </div>

        </div>

        <div className="form-group">
          <label className="form-label">
            Address
          </label>

          <textarea
            className="form-textarea"
            rows={2}
            name="address"
            value={profile.address}
            onChange={handleChange}
          />
        </div>

        <div className="form-group">
          <label className="form-label">
            Greeting Message
          </label>

          <textarea
            className="form-textarea"
            rows={3}
            name="greeting_message"
            value={profile.greeting_message}
            onChange={handleChange}
          />
        </div>

        <div className="form-group">
          <label className="form-label">
            Services (One per line)
          </label>

          <textarea
            className="form-textarea"
            rows={5}
            name="services"
            value={profile.services}
            onChange={handleChange}
          />
        </div>

        <div className="form-group">
          <label className="form-label">
            FAQs (One per line)
          </label>

          <textarea
            className="form-textarea"
            rows={5}
            name="faqs"
            value={profile.faqs}
            onChange={handleChange}
          />
        </div>

        <button
          className="btn"
          type="submit"
          disabled={saving}
          style={{
            width: "100%",
            marginTop: "12px",
          }}
        >
          <Save size={18} />

          {saving ? "Saving..." : "Save Business Profile"}
        </button>

      </form>
    </div>
  );
}