import React, { useState, useEffect, useCallback } from "react";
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
  const [loading, setLoading] = useState(false);

  const fallbackAppointments = [
    {
      id: 1,
      customer_name: "Sarah Connor",
      customer_phone: "+15559876543",
      service_type: "General Consultation",
      appointment_time: new Date(
        Date.now() + 86400000
      ).toISOString(),
      status: "confirmed",
    },
    {
      id: 2,
      customer_name: "David Miller",
      customer_phone: "+15554321098",
      service_type: "Product Inquiry",
      appointment_time: new Date(
        Date.now() + 172800000
      ).toISOString(),
      status: "scheduled",
    },
  ];

  const formatDate = (date) =>
    new Date(date).toLocaleString([], {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });

  const getBadgeClass = (status = "") => {
    switch (status.toLowerCase()) {
      case "confirmed":
        return "badge-success";
      case "completed":
        return "badge-success";
      case "cancelled":
        return "badge-danger";
      case "pending":
        return "badge-warning";
      default:
        return "badge-scheduled";
    }
  };

  const loadAppointments = useCallback(async () => {
    setLoading(true);

    try {
      const response = await fetchAppointments();

      if (
        response &&
        Array.isArray(response.appointments)
      ) {
        setAppointments(response.appointments);
      } else {
        setAppointments([]);
      }
    } catch (error) {
      console.error("Failed to load appointments:", error);
      setAppointments(fallbackAppointments);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let mounted = true;

    const load = async () => {
      if (!mounted) return;
      await loadAppointments();
    };

    load();

    return () => {
      mounted = false;
    };
  }, [loadAppointments]);

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          <Calendar size={20} color="#6366f1" />
          Scheduled Appointments
        </h2>

        <button
          className="btn btn-secondary"
          onClick={loadAppointments}
          disabled={loading}
          style={{ padding: "0.45rem 0.9rem" }}
        >
          <RefreshCw
            size={15}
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
              <th>Date & Time</th>
              <th>Status</th>
            </tr>
          </thead>

          <tbody>
            {loading ? (
              <tr>
                <td
                  colSpan="5"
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
                  colSpan="5"
                  style={{
                    textAlign: "center",
                    color: "var(--text-muted)",
                    padding: "2rem",
                  }}
                >
                  No scheduled appointments found.
                </td>
              </tr>
            ) : (
              appointments.map((appointment) => (
                <tr
                  key={
                    appointment.id ??
                    appointment.customer_phone
                  }
                >
                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".5rem",
                        fontWeight: 600,
                      }}
                    >
                      <User
                        size={15}
                        color="#94a3b8"
                      />
                      {appointment.customer_name}
                    </div>
                  </td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".4rem",
                        color: "var(--text-muted)",
                      }}
                    >
                      <Phone size={14} />
                      {appointment.customer_phone}
                    </div>
                  </td>

                  <td>{appointment.service_type}</td>

                  <td>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: ".4rem",
                      }}
                    >
                      <Clock
                        size={14}
                        color="#6366f1"
                      />
                      {formatDate(
                        appointment.appointment_time
                      )}
                    </div>
                  </td>

                  <td>
                    <span
                      className={`badge ${getBadgeClass(
                        appointment.status
                      )}`}
                    >
                      <Check size={12} />
                      {appointment.status ||
                        "Scheduled"}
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