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
  voice_id: "",
  services: "",
};

export default function BusinessProfile() {
  const [profile, setProfile] = useState(initialProfile);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  // Load profile from API
  const loadProfile = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const data = await fetchBusinessProfile();

      setProfile({
        company_name: data?.company_name ?? "",
        business_hours: data?.business_hours ?? "",
        address: data?.address ?? "",
        voice_id: data?.voice_id ?? "priya",
        services: Array.isArray(data?.services)
          ? data.services.join("\n")
          : data?.services ?? "",
      });
    } catch (err) {
      console.error("Failed to load profile:", err);
      setError("Unable to load business profile.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  // Handle input changes
  const handleChange = ({ target }) => {
    const { name, value } = target;

    setProfile((prev) => ({
      ...prev,
      [name]: value,
    }));
  };

  // Save profile
  const handleSubmit = async (e) => {
    e.preventDefault();

    try {
      setSaving(true);
      setError("");

      await saveBusinessProfile({
        ...profile,
        services: profile.services
          .split("\n")
          .map((service) => service.trim())
          .filter(Boolean),
      });

      setSaved(true);

      setTimeout(() => {
        setSaved(false);
      }, 3000);
    } catch (err) {
      console.error(err);
      setError(err.message || "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div
        className="card"
        style={{
          maxWidth: "800px",
          margin: "0 auto",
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
        maxWidth: "800px",
        margin: "0 auto",
      }}
    >
      <div className="card-header">
        <h2 className="card-title">
          <Building2 size={20} color="#6366f1" />
          Business Profile & AI Knowledge Base
        </h2>

        {saved && (
          <span
            className="badge badge-scheduled"
            style={{
              display: "flex",
              alignItems: "center",
              gap: ".35rem",
            }}
          >
            <CheckCircle size={14} />
            Saved Successfully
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
              type="text"
              name="company_name"
              value={profile.company_name}
              onChange={handleChange}
              placeholder="Enter company name"
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label">
              Business Hours
            </label>

            <input
              className="form-input"
              type="text"
              name="business_hours"
              value={profile.business_hours}
              onChange={handleChange}
              placeholder="Mon-Fri 9:00 AM - 5:00 PM"
              required
            />
          </div>
        </div>

        <div className="grid-2">
          <div className="form-group">
            <label className="form-label">
              Office Address
            </label>

            <input
              className="form-input"
              type="text"
              name="address"
              value={profile.address}
              onChange={handleChange}
              placeholder="Enter business address"
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label">
              AI Voice Persona
            </label>

            <select
              className="form-select"
              name="voice_id"
              value={profile.voice_id}
              onChange={handleChange}
            >
              <option value="">Select Voice</option>

              <option value="priya">
                Priya (Indian English)
              </option>

              <option value="sarah">
                Sarah (American English)
              </option>

              <option value="maitri">
                Maitri (Marathi)
              </option>

              <option value="hetal">
                Hetal (Gujarati)
              </option>

              <option value="noor">
                Noor (Punjabi)
              </option>
            </select>
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">
            Services Offered (One service per line)
          </label>

          <textarea
            className="form-textarea"
            rows={6}
            name="services"
            value={profile.services}
            onChange={handleChange}
            placeholder={`General Consultation
Appointment Booking
Customer Support
Billing Questions`}
          />
        </div>

        <button
          type="submit"
          className="btn"
          disabled={saving}
          style={{
            width: "100%",
            marginTop: "12px",
          }}
        >
          <Save size={18} />

          {saving
            ? "Saving..."
            : "Save Business Profile"}
        </button>
      </form>
    </div>
  );
}