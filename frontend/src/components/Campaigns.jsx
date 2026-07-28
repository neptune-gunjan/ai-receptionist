import React, { useState, useEffect, useCallback } from "react";
import {
  Megaphone,
  Play,
  Pause,
  RefreshCw,
  Users,
  PhoneCall,
} from "lucide-react";
import { fetchCampaigns } from "../api/client";

export default function Campaigns() {
  const [campaigns, setCampaigns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadCampaigns = useCallback(async (isRefresh = false) => {
    try {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      const response = await fetchCampaigns();

      if (
        response?.campaigns &&
        Array.isArray(response.campaigns)
      ) {
        setCampaigns(response.campaigns);
      } else if (Array.isArray(response)) {
        setCampaigns(response);
      } else {
        setCampaigns([]);
      }
    } catch (err) {
      console.error(
        "Failed to load campaigns:",
        err
      );

      setError(
        err.message || "Unable to load campaigns."
      );

      setCampaigns([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadCampaigns();
  }, [loadCampaigns]);


  const getStatusClass = (status = "") => {
    switch (status.toLowerCase()) {
      case "active":
        return "badge-scheduled";

      case "paused":
        return "badge-pending";

      case "completed":
        return "badge-success";

      case "failed":
        return "badge-danger";

      default:
        return "badge-normal";
    }
  };


  const handleCampaignAction = (campaign) => {
    if (campaign.status === "active") {
      console.log(
        "Pause campaign:",
        campaign.id
      );

      // Add API call here
      // await pauseCampaign(campaign.id)

    } else {
      console.log(
        "Resume campaign:",
        campaign.id
      );

      // Add API call here
      // await resumeCampaign(campaign.id)
    }
  };


  if (loading) {
    return (
      <div
        className="card"
        style={{
          textAlign: "center",
          padding: "3rem",
        }}
      >
        Loading campaigns...
      </div>
    );
  }


  return (
    <div className="card">

      <div className="card-header">

        <h2 className="card-title">
          <Megaphone
            size={20}
            color="#6366f1"
          />
          AI Voice Campaigns
        </h2>


        <button
          className="btn btn-secondary"
          onClick={() =>
            loadCampaigns(true)
          }
          disabled={refreshing}
          style={{
            padding: "0.4rem 0.9rem",
          }}
        >
          <RefreshCw
            size={14}
            className={
              refreshing
                ? "spin"
                : ""
            }
          />

          {refreshing
            ? "Refreshing..."
            : "Refresh"}

        </button>

      </div>


      {error && (
        <div
          style={{
            background: "#fee2e2",
            color: "#b91c1c",
            padding: "12px",
            borderRadius: "8px",
            marginBottom: "15px",
          }}
        >
          {error}
        </div>
      )}


      <div className="table-responsive">

        <table className="data-table">

          <thead>
            <tr>
              <th>
                Campaign Name
              </th>

              <th>
                Status
              </th>

              <th>
                Audience Size
              </th>

              <th>
                Progress
              </th>

              <th>
                Actions
              </th>
            </tr>
          </thead>


          <tbody>

            {campaigns.length === 0 ? (

              <tr>
                <td
                  colSpan="5"
                  style={{
                    textAlign: "center",
                    padding: "2rem",
                    color:
                      "var(--text-muted)",
                  }}
                >
                  No campaigns found.
                </td>
              </tr>

            ) : (

              campaigns.map((campaign) => (

                <tr
                  key={
                    campaign.id ||
                    campaign.campaign_id
                  }
                >

                  <td
                    style={{
                      fontWeight: 600,
                    }}
                  >
                    {campaign.name ||
                      campaign.title ||
                      "Unnamed Campaign"}
                  </td>


                  <td>

                    <span
                      className={`badge ${getStatusClass(
                        campaign.status
                      )}`}
                    >
                      {campaign.status ||
                        "Unknown"}

                    </span>

                  </td>


                  <td>

                    <div
                      style={{
                        display: "flex",
                        alignItems:
                          "center",
                        gap: ".3rem",
                        color:
                          "var(--text-muted)",
                      }}
                    >

                      <Users size={14} />

                      {
                        campaign.total_candidates ??
                        0
                      }{" "}
                      Contacts

                    </div>

                  </td>


                  <td>

                    <div
                      style={{
                        display: "flex",
                        alignItems:
                          "center",
                        gap: ".5rem",
                      }}
                    >

                      <PhoneCall
                        size={14}
                        color="#6366f1"
                      />


                      <span>

                        {
                          campaign.completed_calls ??
                          0
                        }

                        {" / "}

                        {
                          campaign.total_candidates ??
                          0
                        }

                        {" Calls"}

                      </span>

                    </div>

                  </td>


                  <td>

                    <button
                      className={
                        campaign.status ===
                        "active"
                          ? "btn btn-secondary"
                          : "btn btn-accent"
                      }

                      onClick={() =>
                        handleCampaignAction(
                          campaign
                        )
                      }

                      style={{
                        padding:
                          "0.3rem 0.6rem",
                        fontSize:
                          "0.8rem",
                      }}
                    >

                      {
                        campaign.status ===
                        "active" ? (
                          <>
                            <Pause size={12} />
                            Pause
                          </>
                        ) : (
                          <>
                            <Play size={12} />
                            Resume
                          </>
                        )
                      }

                    </button>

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