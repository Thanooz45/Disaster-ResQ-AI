import { useCallback, useEffect, useState } from "react";
import { api, AuditRecord, CapabilitiesResponse, ProviderStatusRecord } from "../api/client";
import { useAuth } from "../components/AuthContext";
import { badgeClassForValue } from "../components/ProvenanceBadge";

export function AuditAndSettingsPage() {
  const { hasRole } = useAuth();
  const [audit, setAudit] = useState<AuditRecord[]>([]);
  const [models, setModels] = useState<Array<{ id: string; name: string; version: string; task: string; status: string; limitations: string[] | null }>>([]);
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse>({});
  const [providers, setProviders] = useState<ProviderStatusRecord[]>([]);
  const [auditError, setAuditError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [caps, mods, providerStatus] = await Promise.all([
      api.capabilities(),
      api.listModels(),
      api.providersStatus(),
    ]);
    setCapabilities(caps);
    setModels(mods.items);
    setProviders(providerStatus.items);
    if (hasRole("coordinator", "approver")) {
      try {
        const res = await api.listAuditLog();
        setAudit(res.items);
      } catch (err) {
        setAuditError(err instanceof Error ? err.message : "Audit log access denied.");
      }
    }
  }, [hasRole]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <section className="card">
        <h2>Model Registry &amp; Capability Settings</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col">Task</th>
                <th scope="col">Status</th>
                <th scope="col">Limitations</th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={m.id}>
                  <td>
                    <strong>{m.name}</strong> <code>{m.version}</code>
                  </td>
                  <td>{m.task}</td>
                  <td>
                    <span className={badgeClassForValue(m.status)}>{m.status}</span>
                  </td>
                  <td>{m.limitations?.join(" ") ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3 style={{ marginTop: "1rem" }}>Integration Flags</h3>
        <ul>
          {Object.entries(capabilities).map(([k, v]) => (
            <li key={k}>
              <code>{k}</code>: <span className={badgeClassForValue(v.state)}>{v.state}</span> — {v.note}
            </li>
          ))}
        </ul>
      </section>

      <section className="card">
        <h2>Provider &amp; Feed Status</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Integration</th>
                <th scope="col">Provider</th>
                <th scope="col">Status</th>
                <th scope="col">Freshness policy</th>
              </tr>
            </thead>
            <tbody>
              {providers.map((provider) => (
                <tr key={provider.name}>
                  <td><strong>{provider.name}</strong></td>
                  <td><code>{provider.provider}</code></td>
                  <td>
                    <span className={badgeClassForValue(provider.status)}>
                      {provider.status}
                    </span>
                  </td>
                  <td className="muted">{provider.freshness_policy}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h2>Immutable Audit Log</h2>
        {!hasRole("coordinator", "approver") ? (
          <p className="muted">Audit log viewing requires coordinator, approver, or admin role.</p>
        ) : auditError ? (
          <div className="alert-box alert-err">{auditError}</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Time</th>
                  <th scope="col">Actor</th>
                  <th scope="col">Action</th>
                  <th scope="col">Entity</th>
                  <th scope="col">Reason</th>
                </tr>
              </thead>
              <tbody>
                {audit.map((a) => (
                  <tr key={a.id}>
                    <td>{new Date(a.timestamp).toLocaleString()}</td>
                    <td>{a.actor_email ?? "system"}</td>
                    <td>
                      <code>{a.action}</code>
                    </td>
                    <td>
                      {a.entity_type}:{a.entity_id.slice(0, 8)}
                    </td>
                    <td>{a.reason ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
