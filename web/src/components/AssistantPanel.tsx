import { FormEvent, useState } from "react";
import { api, AssistantResponse } from "../api/client";
import { badgeClassForValue } from "./ProvenanceBadge";

const QUICK_PROMPTS = [
  "Give NRSC multi-agent brief & next steps",
  "Explain roadblock ahead and street rerouting",
  "Summarize destroyed building damage & rebuild cost",
  "Check EO imagery & human approval gates",
];

export function AssistantPanel({ eventId }: { eventId: string }) {
  const [question, setQuestion] = useState("Give NRSC multi-agent brief & next steps");
  const [res, setRes] = useState<AssistantResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runQuery = async (q: string) => {
    setLoading(true);
    setError(null);
    setQuestion(q);
    try {
      const out = await api.askAssistant(eventId, q);
      setRes(out);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assistant unavailable.");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    void runQuery(question);
  };

  return (
    <section className="card" aria-labelledby="ai-assistant-heading">
      <div className="toolbar">
        <div>
          <h3 id="ai-assistant-heading" style={{ margin: 0 }}>
            Agentic AI Decision Framework (NRSC / ISRO Aligned)
          </h3>
          <span className="muted">4 Specialized AI Agents grounded strictly in saved EO, roadblock &amp; rebuild records</span>
        </div>
        {res && <span className="badge badge-warn">{res.mode}</span>}
      </div>

      <div className="btn-group" style={{ marginBottom: "0.65rem" }}>
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            className="pill-toggle"
            disabled={loading}
            onClick={() => void runQuery(q)}
          >
            {q}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="btn-group" style={{ marginBottom: "0.75rem" }}>
        <input
          type="text"
          aria-label="Ask AI decision assistant"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask agents for street rerouting, building rebuild budget, or response priorities..."
          style={{ flex: 1, minWidth: "240px", padding: "0.45rem 0.65rem", borderRadius: "6px", border: "1px solid var(--border)" }}
        />
        <button type="submit" className="btn" disabled={loading}>
          {loading ? "Coordinating Agents..." : "Run Agents"}
        </button>
      </form>

      {error && (
        <div role="alert" className="alert-box alert-err">
          {error}
        </div>
      )}

      {res && (
        <div style={{ background: "var(--surface-muted)", borderRadius: "8px", padding: "0.85rem" }}>
          <div style={{ marginBottom: "0.6rem" }}>
            <span className="badge badge-warn">{res.label}</span>{" "}
            <span className="muted">({res.model_used})</span>
          </div>

          {res.agents && res.agents.length > 0 && (
            <div className="grid-2" style={{ marginBottom: "0.75rem" }}>
              {res.agents.map((ag) => (
                <div
                  key={ag.agent_name}
                  style={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    borderRadius: "6px",
                    padding: "0.65rem",
                  }}
                >
                  <div className="toolbar" style={{ marginBottom: "0.25rem" }}>
                    <strong style={{ fontSize: "0.88rem" }}>{ag.agent_name}</strong>
                    <span className={badgeClassForValue(ag.status)}>{ag.status}</span>
                  </div>
                  <div className="muted" style={{ fontSize: "0.76rem", marginBottom: "0.35rem" }}>
                    {ag.role}
                  </div>
                  <ul style={{ margin: "0 0 0.35rem", paddingLeft: "1.05rem", fontSize: "0.82rem" }}>
                    {ag.findings.map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>
                  <div style={{ fontSize: "0.81rem" }}>
                    <strong>Action:</strong> {ag.recommendation}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="grid-2" style={{ marginBottom: 0 }}>
            <div>
              <strong>Logical Reasoning Chain</strong>
              <ul style={{ margin: "0.35rem 0 0", paddingLeft: "1.15rem", fontSize: "0.85rem" }}>
                {res.reasoning_chain.map((step, idx) => (
                  <li key={idx} style={{ marginBottom: "0.25rem" }}>
                    {step}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <strong>Recommended Next Steps</strong>
              <ol style={{ margin: "0.35rem 0 0", paddingLeft: "1.2rem", fontSize: "0.85rem" }}>
                {res.next_steps.map((step, idx) => (
                  <li key={idx} style={{ marginBottom: "0.25rem" }}>
                    {step}
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
