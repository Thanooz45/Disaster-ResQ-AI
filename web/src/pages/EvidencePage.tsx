import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, EventRecord, EvidenceRecord, ReferenceLayerRecord } from "../api/client";
import { useAuth } from "../components/AuthContext";
import { EventSubnav } from "../components/EventSubnav";
import { DataModeBadge, FreshnessBadge } from "../components/ProvenanceBadge";

export function EvidencePage() {
  const { eventId } = useParams<{ eventId: string }>();
  const { hasRole } = useAuth();
  const [event, setEvent] = useState<EventRecord | null>(null);
  const [evidence, setEvidence] = useState<EvidenceRecord[]>([]);
  const [layers, setLayers] = useState<ReferenceLayerRecord[]>([]);
  const [showUpload, setShowUpload] = useState(false);
  const [showRefForm, setShowRefForm] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [sourceName, setSourceName] = useState("analyst_upload");
  const [dataMode, setDataMode] = useState("uploaded");
  const [capturedAt, setCapturedAt] = useState("");
  const [refType, setRefType] = useState("critical_facility");
  const [refName, setRefName] = useState("");
  const [refLon, setRefLon] = useState("77.59");
  const [refLat, setRefLat] = useState("12.97");
  const [refCategory, setRefCategory] = useState("shelter");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Tap-to-view Lightbox state for uploaded images/GeoJSON
  const [previewAsset, setPreviewAsset] = useState<EvidenceRecord | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewText, setPreviewText] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eventId) return;
    const [ev, evi, lay] = await Promise.all([
      api.getEvent(eventId),
      api.listEvidence(eventId),
      api.listReferenceLayers(eventId),
    ]);
    setEvent(ev);
    setEvidence(evi.items);
    setLayers(lay.items);
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const handleOpenPreview = async (asset: EvidenceRecord) => {
    setPreviewError(null);
    setPreviewText(null);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
    }
    setPreviewAsset(asset);
    try {
      const url = await api.fetchEvidenceBlobUrl(asset.id);
      if (asset.media_type.includes("json")) {
        const resp = await fetch(url);
        setPreviewText(await resp.text());
        URL.revokeObjectURL(url);
      } else {
        setPreviewUrl(url);
      }
    } catch (err) {
      setPreviewError(
        err instanceof Error
          ? `${err.message} (Seeded demo fixtures without a file on disk cannot be previewed.)`
          : "Unable to preview asset."
      );
    }
  };

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventId || !file) return;
    setError(null);
    setSuccess(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("source_name", sourceName);
    fd.append("data_mode", dataMode);
    if (capturedAt) {
      const captureDate = new Date(capturedAt);
      if (!Number.isFinite(captureDate.getTime())) {
        setError("Enter a valid capture time.");
        return;
      }
      fd.append("captured_at", captureDate.toISOString());
    }
    try {
      const created = await api.uploadEvidence(eventId, fd);
      setSuccess(`Uploaded ${created.filename} — tap it below to preview.`);
      setFile(null);
      setCapturedAt("");
      setShowUpload(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload rejected.");
    }
  };

  const handleAddRef = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventId) return;
    setError(null);
    setSuccess(null);
    try {
      await api.createReferenceLayer(eventId, {
        layer_type: refType,
        name: refName,
        geometry: { type: "Point", coordinates: [Number(refLon), Number(refLat)] },
        properties: refType === "critical_facility" ? { category: refCategory } : { population: 1000 },
        data_mode: "uploaded",
        source_name: "analyst_reference_import",
        observed_at: new Date().toISOString(),
        licence: "Local Import",
      });
      setRefName("");
      setShowRefForm(false);
      setSuccess("Reference feature added.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add reference feature.");
    }
  };

  return (
    <div>
      <EventSubnav event={event} />

      {error && (
        <div role="alert" className="alert-box alert-err">
          {error}
        </div>
      )}
      {success && (
        <div role="status" className="alert-box alert-ok">
          {success}
        </div>
      )}

      <section className="card">
        <div className="toolbar">
          <h3>Evidence Assets ({evidence.length})</h3>
          {hasRole("analyst", "coordinator") && (
            <button type="button" className="btn btn-sm" onClick={() => setShowUpload((v) => !v)}>
              {showUpload ? "Close" : "+ Upload Evidence"}
            </button>
          )}
        </div>

        {showUpload && (
          <form onSubmit={(e) => void handleUpload(e)} style={{ marginBottom: "0.85rem" }}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="ev-file">File (GeoJSON / PNG / JPG / TIFF)</label>
                <input id="ev-file" type="file" required onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </div>
              <div className="field">
                <label htmlFor="ev-captured-at">Capture time (local; optional)</label>
                <input
                  id="ev-captured-at"
                  type="datetime-local"
                  value={capturedAt}
                  onChange={(e) => setCapturedAt(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="ev-src">Source</label>
                <input id="ev-src" required value={sourceName} onChange={(e) => setSourceName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="ev-dm">Mode</label>
                <select id="ev-dm" value={dataMode} onChange={(e) => setDataMode(e.target.value)}>
                  <option value="uploaded">uploaded</option>
                  <option value="demo">demo</option>
                </select>
              </div>
            </div>
            <button type="submit" className="btn" disabled={!file}>
              Upload
            </button>
          </form>
        )}

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">File (Tap to View)</th>
                <th scope="col">Type / Size</th>
                <th scope="col">SHA-256</th>
                <th scope="col">Provenance</th>
                <th scope="col">Preview</th>
              </tr>
            </thead>
            <tbody>
              {evidence.map((a) => (
                <tr key={a.id}>
                  <td>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => void handleOpenPreview(a)}
                    >
                      {a.filename}
                    </button>
                  </td>
                  <td className="muted">
                    {a.media_type} · {a.size_bytes} B
                  </td>
                  <td>
                    <code>{a.sha256.slice(0, 12)}…</code>
                  </td>
                  <td>
                    <DataModeBadge mode={a.data_mode} /> <FreshnessBadge freshness={a.freshness} />
                  </td>
                  <td>
                    <button type="button" className="btn btn-sm" onClick={() => void handleOpenPreview(a)}>
                      Tap to View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {previewAsset && (
        <section className="card" role="dialog" aria-labelledby="preview-modal-title">
          <div className="toolbar">
            <div>
              <h3 id="preview-modal-title" style={{ margin: 0 }}>
                Evidence Preview: {previewAsset.filename}
              </h3>
              <span className="muted">
                {previewAsset.source_name} · {previewAsset.media_type}
              </span>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setPreviewAsset(null);
                if (previewUrl) {
                  URL.revokeObjectURL(previewUrl);
                  setPreviewUrl(null);
                }
              }}
            >
              Close Preview
            </button>
          </div>
          {previewError && (
            <div role="alert" className="alert-box alert-warn">
              {previewError}
            </div>
          )}
          {previewUrl && (
            <div style={{ textAlign: "center", background: "#0f172a", padding: "0.75rem", borderRadius: "8px" }}>
              <img
                src={previewUrl}
                alt={`Uploaded evidence ${previewAsset.filename}`}
                style={{ maxWidth: "100%", maxHeight: "480px", borderRadius: "6px" }}
              />
            </div>
          )}
          {previewText && (
            <pre
              style={{
                background: "var(--surface-muted)",
                padding: "0.75rem",
                borderRadius: "8px",
                overflowX: "auto",
                maxHeight: "340px",
                fontSize: "0.8rem",
              }}
            >
              {previewText}
            </pre>
          )}
        </section>
      )}

      <section className="card">
        <div className="toolbar">
          <h3>Reference Layers ({layers.length})</h3>
          {hasRole("analyst", "coordinator") && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowRefForm((v) => !v)}>
              {showRefForm ? "Close" : "+ Add Reference Feature"}
            </button>
          )}
        </div>

        {showRefForm && (
          <form onSubmit={(e) => void handleAddRef(e)} style={{ marginBottom: "0.85rem" }}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="ref-type">Layer Type</label>
                <select id="ref-type" value={refType} onChange={(e) => setRefType(e.target.value)}>
                  <option value="critical_facility">critical_facility</option>
                  <option value="population_grid">population_grid</option>
                  <option value="road_network">road_network</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="ref-name">Name</label>
                <input id="ref-name" required value={refName} onChange={(e) => setRefName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="ref-lon">Lon</label>
                <input id="ref-lon" type="number" step="0.0001" value={refLon} onChange={(e) => setRefLon(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="ref-lat">Lat</label>
                <input id="ref-lat" type="number" step="0.0001" value={refLat} onChange={(e) => setRefLat(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="ref-cat">Category</label>
                <input id="ref-cat" value={refCategory} onChange={(e) => setRefCategory(e.target.value)} />
              </div>
            </div>
            <button type="submit" className="btn">
              Add Feature
            </button>
          </form>
        )}

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Type</th>
                <th scope="col">Name</th>
                <th scope="col">Source</th>
              </tr>
            </thead>
            <tbody>
              {layers.map((l) => (
                <tr key={l.id}>
                  <td>
                    <code>{l.layer_type}</code>
                  </td>
                  <td>{l.name}</td>
                  <td>
                    <DataModeBadge mode={l.data_mode} /> {l.source_name}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
