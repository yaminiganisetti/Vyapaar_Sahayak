import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  CheckSquare,
  ExternalLink,
  ListChecks,
  Plus,
  Square,
  Trash2,
} from "lucide-react";

import api from "../services/api";
import Sidebar from "../components/Sidebar";
import Header from "../components/Header";

function ActionPlans() {
  const navigate = useNavigate();

  const [plans, setPlans] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [goalInput, setGoalInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .get("assistant/action-plans/")
      .then((res) => {
        if (!active) return;
        const items = Array.isArray(res.data) ? res.data : [];
        setPlans(items);
        if (items.length > 0) setSelectedId(items[0].id);
      })
      .catch(() => {
        if (active) setError("Unable to load saved action plans.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const activePlan = plans.find((p) => p.id === selectedId) || plans[0] || null;

  const handleGenerate = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const res = await api.post("assistant/action-plans/", {
        business_goal: goalInput.trim(),
      });
      setPlans((prev) => [res.data, ...prev]);
      setSelectedId(res.data.id);
      setGoalInput("");
      setMessage("Personalized business action plan created and saved.");
    } catch (err) {
      setError(err.response?.data?.error || "Could not create action plan.");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleStep = async (stepNumber) => {
    if (!activePlan) return;
    const updatedSteps = (activePlan.steps || []).map((s) =>
      s.step === stepNumber ? { ...s, completed: !s.completed } : s
    );
    try {
      const res = await api.patch(`assistant/action-plans/${activePlan.id}/`, {
        steps: updatedSteps,
      });
      setPlans((prev) =>
        prev.map((p) => (p.id === activePlan.id ? res.data : p))
      );
    } catch {
      setError("Could not update step progress.");
    }
  };

  const handleDelete = async (id) => {
    try {
      await api.delete(`assistant/action-plans/${id}/`);
      const remaining = plans.filter((p) => p.id !== id);
      setPlans(remaining);
      setSelectedId(remaining[0]?.id || null);
      setMessage("Action plan deleted.");
    } catch {
      setError("Could not delete action plan.");
    }
  };

  const handleStartApplication = async (serviceSlug) => {
    try {
      await api.post("applications/", { service_slug: serviceSlug });
      navigate("/applications");
    } catch {
      navigate("/applications");
    }
  };

  return (
    <div className="dashboard-layout">
      <Sidebar />

      <main className="dashboard-main">
        <Header title="Business Action Plans" />

        <div className="dashboard-content">
          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Personalized Action Planner</h2>
                <p>
                  Convert your business goals, profile, and eligibility rules
                  into a step-by-step execution roadmap.
                </p>
              </div>
            </div>

            <form className="checklist-gen-bar" onSubmit={handleGenerate}>
              <input
                type="text"
                value={goalInput}
                onChange={(e) => setGoalInput(e.target.value)}
                placeholder="Describe your goal (e.g., Launch a bakery in Hyderabad, Start a paper bag unit)..."
                style={{
                  flex: 1,
                  minWidth: 240,
                  padding: "11px 12px",
                  border: "1px solid #cbd5e1",
                  borderRadius: 8,
                  fontSize: 14,
                }}
              />
              <button
                type="submit"
                className="voice-start-button link-btn"
                style={{ border: 0, cursor: "pointer" }}
                disabled={busy}
              >
                <Plus size={16} />{" "}
                {busy ? "Generating..." : "Create Action Plan"}
              </button>
            </form>

            {message && (
              <div className="success-message" style={{ marginTop: 12 }}>
                {message}
              </div>
            )}
            {error && (
              <div className="error-message" style={{ marginTop: 12 }}>
                {error}
              </div>
            )}
          </section>

          {loading ? (
            <p className="dashboard-message">Loading action plans...</p>
          ) : !activePlan ? (
            <div className="empty-state">
              <ListChecks
                size={34}
                style={{ color: "#2563eb", marginBottom: 8 }}
              />
              <h3>No saved action plans yet</h3>
              <p>
                Enter your business goal above and click{" "}
                <strong>Create Action Plan</strong> to generate a tailored
                setup, registration, and growth roadmap.
              </p>
            </div>
          ) : (
            <div className="checklist-page-grid">
              <aside className="assistant-history-panel">
                <div className="assistant-history-header">
                  <h3>Saved Plans</h3>
                </div>
                <div className="assistant-history-list">
                  {plans.map((plan) => (
                    <div
                      key={plan.id}
                      className={`history-item ${
                        activePlan.id === plan.id ? "active" : ""
                      }`}
                      onClick={() => setSelectedId(plan.id)}
                      role="button"
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") setSelectedId(plan.id);
                      }}
                    >
                      <div className="history-item-text">
                        <strong>{plan.title}</strong>
                        <span>
                          {plan.progress?.completed_count || 0}/
                          {plan.progress?.total_count || 0} steps (
                          {plan.progress?.percentage || 0}%)
                        </span>
                      </div>
                      <button
                        type="button"
                        className="history-delete-btn"
                        aria-label="Delete action plan"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDelete(plan.id);
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  ))}
                </div>
              </aside>

              <section className="dashboard-section">
                <div className="section-heading">
                  <div>
                    <h2>{activePlan.title}</h2>
                    <p>
                      Goal: {activePlan.business_goal} ·{" "}
                      {activePlan.progress?.percentage || 0}% complete
                    </p>
                  </div>
                </div>

                <div className="progress-track" style={{ marginBottom: 18 }}>
                  <div
                    className="progress-fill"
                    style={{ width: `${activePlan.progress?.percentage || 0}%` }}
                  />
                </div>

                {activePlan.setup_considerations?.length > 0 && (
                  <div style={{ marginBottom: 18 }}>
                    <h3 className="profile-section-title">
                      Key Setup Considerations
                    </h3>
                    <ul className="detail-checklist">
                      {activePlan.setup_considerations.map((item, idx) => (
                        <li key={idx}>
                          <span>• {item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {activePlan.recommended_services?.length > 0 && (
                  <div style={{ marginBottom: 20 }}>
                    <h3 className="profile-section-title">
                      Applicable Registrations &amp; Licenses
                    </h3>
                    <div className="doc-req-list" style={{ marginTop: 10 }}>
                      {activePlan.recommended_services.map((svc) => (
                        <div className="doc-req-card" key={svc.slug}>
                          <div className="doc-req-top">
                            <strong>{svc.name}</strong>
                            <span className="service-status available">
                              {svc.eligibility_status.replace(/_/g, " ")}
                            </span>
                          </div>
                          <p>{svc.reason}</p>
                          <div
                            style={{
                              display: "flex",
                              gap: 10,
                              flexWrap: "wrap",
                              marginTop: 6,
                            }}
                          >
                            <button
                              type="button"
                              className="secondary-button"
                              onClick={() => handleStartApplication(svc.slug)}
                            >
                              Start Workflow <ArrowRight size={14} />
                            </button>
                            <button
                              type="button"
                              className="secondary-button"
                              onClick={() =>
                                navigate(`/documents?service=${svc.slug}`)
                              }
                            >
                              Checklist
                            </button>
                            <a
                              href={svc.official_portal_url}
                              target="_blank"
                              rel="noreferrer"
                              className="service-official-link"
                            >
                              Official Portal <ExternalLink size={13} />
                            </a>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <h3 className="profile-section-title">Action Steps</h3>
                <div className="steps-grid">
                  {(activePlan.steps || []).map((step) => (
                    <div
                      key={step.step}
                      className={`step-card clickable ${
                        step.completed ? "completed-item" : ""
                      }`}
                      onClick={() => handleToggleStep(step.step)}
                      role="button"
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") handleToggleStep(step.step);
                      }}
                    >
                      {step.completed ? (
                        <CheckSquare
                          size={22}
                          color="#16a34a"
                          style={{ flexShrink: 0 }}
                        />
                      ) : (
                        <Square
                          size={22}
                          color="#64748b"
                          style={{ flexShrink: 0 }}
                        />
                      )}
                      <div>
                        <h3 className={step.completed ? "item-done-text" : ""}>
                          Step {step.step}: {step.title}
                        </h3>
                        <p>{step.description}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default ActionPlans;
