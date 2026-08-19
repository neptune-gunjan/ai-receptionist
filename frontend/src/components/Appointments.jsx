import React, { useEffect, useState } from "react";
import {
  Calendar,
  RefreshCw,
  Clock,
  Phone,
  User,
  Check,
} from "lucide-react";

import { fetchAppointments } from "../api/client";

export default function Appointments() {
  const [appointments, setAppointments] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadAppointments = async () => {
    setLoading(true);

    try {
      const response = await fetchAppointments();

      setAppointments(response.appointments || []);
    } catch (err) {
      console.error("Unable to load appointments", err);
      setAppointments([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAppointments();
  }, []);

  const formatDate = (date) => {
    if (!date) return "-";

    return new Date(date).toLocaleString([], {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const badgeClass = (status = "") => {
    switch (status.toLowerCase()) {
      case "completed":
        return "badge-success";

      case "cancelled":
        return "badge-danger";

      case "scheduled":
        return "badge-primary";

      default:
        return "badge-warning";
    }
  };

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Calendar size={20} />
          Scheduled Appointments
        </h2>

        <button
          className="btn btn-secondary"
          onClick={loadAppointments}
          disabled={loading}
        >
          <RefreshCw
            size={16}
            className={loading ? "spin" : ""}
          />
          {loading ? "Loading..." : "Refresh"}
        </button>
      </div>

      <div className="table-responsive">
        <table className="data-table">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Phone</th>
              <th>Service</th>
              <th>Appointment Time</th>
              <th>Status</th>
            </tr>
          </thead>

          <tbody>
            {loading ? (
              <tr>
                <td
                  colSpan={5}
                  style={{
                    textAlign: "center",
                    padding: "2rem",
                  }}
                >
                  Loading appointments...
                </td>
              </tr>
            ) : appointments.length === 0 ? (
              <tr>
                <td
                  colSpan={5}
                  style={{
                    textAlign: "center",
                    padding: "2rem",
                  }}
                >
                  No appointments found.
                </td>
              </tr>
            ) : (
              appointments.map((appointment) => (
                <tr key={appointment.id}>
                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "8px",
                      }}
                    >
                      <User size={16} />
                      {appointment.customer_name}
                    </div>
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "8px",
                      }}
                    >
                      <Phone size={16} />
                      {appointment.customer_phone}
                    </div>
                  </td>

                  <td>{appointment.service_type}</td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "8px",
                      }}
                    >
                      <Clock size={16} />
                      {formatDate(
                        appointment.appointment_time
                      )}
                    </div>
                  </td>

                  <td>
                    <span
                      className={`badge ${badgeClass(
                        appointment.status
                      )}`}
                    >
                      <Check size={12} />
                      {appointment.status}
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