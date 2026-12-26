import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Building2,
  ClipboardCheck,
  FileCheck2,
  FileText,
  Landmark,
  ListChecks,
  ShieldCheck,
  Utensils,
  Store,
  ArrowRight,
  RefreshCw,
  Mic,
  MessageSquare,
  ExternalLink,
} from "lucide-react";

import api from "../services/api";
import Sidebar from "../components/Sidebar";
import Header from "../components/Header";
import VoiceAssistant from "../components/VoiceAssistant";
import ProgressiveProfilePrompt from "../components/ProgressiveProfilePrompt";

import "../App.css";

const SERVICE_META = {
  "udyam-registration": { icon: Building2, color: "blue" },
  "gst-registration": { icon: ShieldCheck, color: "green" },
  "fssai-registration": { icon: Utensils, color: "orange" },
  "shops-and-establishments": { icon: Store, color: "purple" },
};

function Dashboard() {
  const navigate = useNavigate();

  const [business, setBusiness] = useState(null);
  const [recentChats, setRecentChats] = useState([]);
  const [applications, setApplications] = useState([]);
  const [checklists, setChecklists] = useState([]);
  const [actionPlans, setActionPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchDashboardData = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const [profileRes, convRes, appsRes, docsRes, plansRes] = await Promise.all([
        api.get("accounts/profile/"),
        api.get("assistant/conversations/").catch(() => ({ data: [] })),
        api.get("applications/").catch(() => ({ data: { results: [] } })),
        api.get("documents/checklists/").catch(() => ({ data: [] })),
        api.get("assistant/action-plans/").catch(() => ({ data: [] })),
      ]);

      setBusiness(profileRes.data);
      const chats = Array.isArray(convRes.data)
        ? convRes.data
        : convRes.data?.results || [];
      setRecentChats(chats.slice(0, 3));
      setApplications(appsRes.data?.results || []);
      setChecklists(Array.isArray(docsRes.data) ? docsRes.data : []);
      setActionPlans(Array.isArray(plansRes.data) ? plansRes.data : []);
    } catch (err) {
      console.error("Dashboard profile error:", err);

      if (err.response?.status === 401) {
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
        navigate("/login", { replace: true });
        return;
      }

      setError(
        err.response?.data?.message ||
          "Unable to load your business information. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }, [navigate]);

  useEffect(() => {
    let active = true;

    Promise.all([
      api.get("accounts/profile/"),
      api.get("assistant/conversations/").catch(() => ({ data: [] })),
      api.get("applications/").catch(() => ({ data: { results: [] } })),
      api.get("documents/checklists/").catch(() => ({ data: [] })),
      api.get("assistant/action-plans/").catch(() => ({ data: [] })),
    ])
      .then(([profileRes, convRes, appsRes, docsRes, plansRes]) => {
        if (!active) return;
        setBusiness(profileRes.data);
        const chats = Array.isArray(convRes.data)
          ? convRes.data
          : convRes.data?.results || [];
        setRecentChats(chats.slice(0, 3));
        setApplications(appsRes.data?.results || []);
        setChecklists(Array.isArray(docsRes.data) ? docsRes.data : []);
        setActionPlans(Array.isArray(plansRes.data) ? plansRes.data : []);
        setError("");
      })
      .catch((err) => {
        if (!active) return;
        console.error("Dashboard profile error:", err);

        if (err.response?.status === 401) {
          localStorage.removeItem("access_token");
          localStorage.removeItem("refresh_token");
          navigate("/login", { replace: true });
          return;
        }

        setError(
          err.response?.data?.message ||
            "Unable to load your business information. Please try again."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [navigate]);

  const businessType = (value) => {
    if (!value) return "Not provided";
    return value.charAt(0).toUpperCase() + value.slice(1);
  };

  const recommendations = business?.recommendations || [];
  const completionPct = business?.completion_percentage ?? 0;
  const pendingDocsCount = checklists.reduce(
    (sum, cl) => sum + (cl.summary?.pending_count || 0),
    0
  );
  const inProgressAppsCount = applications.filter(
    (a) => !["approved", "rejected", "closed"].includes(a.status)
  ).length;

  return (
    <div className="dashboard-layout">
      <Sidebar />

      <main className="dashboard-main">
        <Header title="Dashboard" />

        <div className="dashboard-content">
          {/* Welcome banner */}
          <section className="dashboard-welcome welcome-flex">
            <div>
              <h1>
                Welcome
                {business?.user?.first_name
                  ? `, ${business.user.first_name}`
                  : " to Vyapaar Sahayak"}{" "}
                👋
              </h1>
              <p>
                Your AI Business Advisor for starting, registering, managing,
                and growing your Indian MSME.
              </p>
            </div>
            <button
              type="button"
              className="welcome-cta"
              onClick={() => navigate("/assistant")}
            >
              <Mic size={17} /> Ask Business Advisor
            </button>
          </section>

          {/* 5-Pillar Quick Advisor Hub */}
          <section className="advisor-hub-grid">
            <button
              type="button"
              className="advisor-hub-card"
              onClick={() => navigate("/assistant")}
            >
              <Mic size={20} className="blue-text" />
              <strong>Ask Business Advisor</strong>
              <span>Voice or text consultation</span>
            </button>
            <button
              type="button"
              className="advisor-hub-card"
              onClick={() => navigate("/government-services")}
            >
              <Landmark size={20} className="purple-text" />
              <strong>Explore Services</strong>
              <span>Udyam, GST, FSSAI &amp; more</span>
            </button>
            <button
              type="button"
              className="advisor-hub-card"
              onClick={() => navigate("/eligibility")}
            >
              <ClipboardCheck size={20} className="green-text" />
              <strong>Check Eligibility</strong>
              <span>Rule-based assessment</span>
            </button>
            <button
              type="button"
              className="advisor-hub-card"
              onClick={() => navigate("/applications")}
            >
              <FileText size={20} className="orange-text" />
              <strong>Manage Applications</strong>
              <span>{inProgressAppsCount} in progress</span>
            </button>
            <button
              type="button"
              className="advisor-hub-card"
              onClick={() => navigate("/action-plans")}
            >
              <ListChecks size={20} className="blue-text" />
              <strong>Action Plans</strong>
              <span>{actionPlans.length} saved plan(s)</span>
            </button>
          </section>

          {/* Business summary & completion */}
          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Your Business Profile</h2>
                <p>
                  Profile completion: {completionPct}% · Pending checklist docs:{" "}
                  {pendingDocsCount}
                </p>
              </div>

              <button
                type="button"
                className="secondary-button"
                onClick={() => navigate("/business-profile")}
              >
                Edit Profile <ArrowRight size={16} />
              </button>
            </div>

            {loading ? (
              <div className="dashboard-message">
                Loading business information...
              </div>
            ) : error ? (
              <div className="dashboard-error">
                <p>{error}</p>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={fetchDashboardData}
                >
                  <RefreshCw size={16} /> Retry
                </button>
              </div>
            ) : business ? (
              <>
                <div className="progress-track" style={{ marginBottom: 18 }}>
                  <div
                    className="progress-fill"
                    style={{ width: `${completionPct}%` }}
                  />
                </div>

                <div className="business-info-grid">
                  <div className="business-info-card">
                    <span>Business Name</span>
                    <h3>{business.business_name}</h3>
                  </div>

                  <div className="business-info-card">
                    <span>Business Type</span>
                    <h3>{businessType(business.business_type)}</h3>
                  </div>

                  <div className="business-info-card">
                    <span>Location</span>
                    <h3>
                      {business.district}, {business.state}
                    </h3>
                  </div>

                  <div className="business-info-card">
                    <span>Pending Documents</span>
                    <h3>{pendingDocsCount}</h3>
                  </div>
                </div>

                <ProgressiveProfilePrompt
                  nextQuestion={business.next_question}
                  completionPercentage={completionPct}
                  onSaved={(updatedProfile) => setBusiness(updatedProfile)}
                />
              </>
            ) : null}
          </section>

          {/* Personalized recommended services */}
          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Recommended Government Services</h2>
                <p>
                  Preliminary suggestions tailored to your business profile.
                  Always verify officially.
                </p>
              </div>

              <button
                type="button"
                className="secondary-button"
                onClick={() => navigate("/government-services")}
              >
                View All <ArrowRight size={16} />
              </button>
            </div>

            <div className="services-grid">
              {recommendations.map((service) => {
                const meta = SERVICE_META[service.slug] || {
                  icon: Building2,
                  color: "blue",
                };
                const Icon = meta.icon;

                return (
                  <div className="service-card" key={service.slug}>
                    <div className={`service-icon ${meta.color}`}>
                      <Icon size={24} />
                    </div>

                    <div className="service-card-content">
                      <div className="service-card-top">
                        <h3>{service.name}</h3>
                        <span
                          className={
                            service.priority === "high"
                              ? "service-status available"
                              : "service-status coming-soon"
                          }
                        >
                          {service.relevance}
                        </span>
                      </div>

                      <p>{service.reason}</p>

                      <div className="service-card-links">
                        <button
                          type="button"
                          className="service-link"
                          onClick={() =>
                            navigate(`/government-services/${service.slug}`)
                          }
                        >
                          Explore <ArrowRight size={15} />
                        </button>
                        {service.official_url && (
                          <a
                            href={service.official_url}
                            target="_blank"
                            rel="noreferrer"
                            className="service-official-link"
                          >
                            Official Portal <ExternalLink size={13} />
                          </a>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Recent conversations */}
          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Recent Advisor Conversations</h2>
                <p>Resume your saved voice and text guidance sessions.</p>
              </div>

              <button
                type="button"
                className="secondary-button"
                onClick={() => navigate("/conversations")}
              >
                All History <ArrowRight size={16} />
              </button>
            </div>

            {recentChats.length === 0 ? (
              <div className="application-overview">
                <div className="application-icon">
                  <MessageSquare size={26} />
                </div>
                <div>
                  <h3>No conversations yet</h3>
                  <p>
                    Ask the Business Advisor below about starting a business,
                    Udyam, GST, FSSAI, loans, pricing, or growth.
                  </p>
                </div>
              </div>
            ) : (
              <div className="recent-chats-grid">
                {recentChats.map((chat) => (
                  <div
                    className="recent-chat-card"
                    key={chat.id}
                    onClick={() =>
                      navigate(`/assistant?conversation=${chat.id}`)
                    }
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter")
                        navigate(`/assistant?conversation=${chat.id}`);
                    }}
                  >
                    <strong>{chat.title}</strong>
                    <p>{chat.last_message?.content || "Empty conversation"}</p>
                    <span>
                      {chat.language.toUpperCase()} · {chat.message_count || 0}{" "}
                      messages
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Applications & Action Plans overview */}
          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Preparation Progress</h2>
                <p>
                  {applications.length} application workflow(s) ·{" "}
                  {actionPlans.length} saved action plan(s) · {pendingDocsCount}{" "}
                  pending document(s)
                </p>
              </div>

              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => navigate("/documents")}
                >
                  <FileCheck2 size={15} /> Checklists
                </button>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => navigate("/applications")}
                >
                  Applications <ArrowRight size={16} />
                </button>
              </div>
            </div>

            <div className="application-overview">
              <div className="application-icon">
                <FileText size={28} />
              </div>

              <div>
                <h3>
                  {applications.length > 0
                    ? `${inProgressAppsCount} active workflow(s) in progress`
                    : "Start your first registration preparation workflow"}
                </h3>
                <p>
                  Track your document checklists, step-by-step preparation, and
                  official portal reference numbers in one place.
                </p>
              </div>
            </div>
          </section>

          {/* Quick embedded voice assistant */}
          <section className="dashboard-section">
            <VoiceAssistant />
          </section>

          {/* Information notice */}
          <div className="dashboard-notice">
            <ShieldCheck size={20} />
            <p>
              Vyapaar Sahayak provides business advisory and preparation
              guidance. Actual registrations and submissions must be completed
              through the relevant official government portals.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}

export default Dashboard;
