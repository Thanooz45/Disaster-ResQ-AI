import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { App } from "../App";
import { AssistantPanel } from "../components/AssistantPanel";
import { AuthProvider } from "../components/AuthContext";
import { EventMap } from "../components/EventMap";
import { EventsPage } from "../pages/EventsPage";
import { EventRecord } from "../api/client";

// Mock Leaflet canvas/map calls cleanly in jsdom
vi.mock("leaflet", () => {
  const layerMock = {
    addTo: vi.fn().mockReturnThis(),
    on: vi.fn().mockReturnThis(),
    clearLayers: vi.fn(),
    getLayers: vi.fn(() => []),
    getBounds: vi.fn(() => ({ pad: vi.fn(() => ({})) })),
  };
  return {
    default: {
      map: vi.fn(() => ({
        fitBounds: vi.fn(),
        remove: vi.fn(),
        removeLayer: vi.fn(),
        setView: vi.fn(),
        on: vi.fn(),
        off: vi.fn(),
        getCenter: vi.fn(() => ({ lat: 12.97, lng: 77.6 })),
      })),
      tileLayer: vi.fn(() => layerMock),
      layerGroup: vi.fn(() => layerMock),
      featureGroup: vi.fn(() => layerMock),
      geoJSON: vi.fn(() => layerMock),
      circleMarker: vi.fn(() => layerMock),
    },
  };
});

describe("SDP Frontend Accessibility & Core States", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders decision-support disclaimer, skip link, and API capabilities honestly", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(
          JSON.stringify({
            status: "ok",
            service: "SDP",
            version: "1.0.0",
            environment: "development",
            data_mode_default: "demo",
            timestamp: new Date().toISOString(),
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/ready")) {
        return new Response(
          JSON.stringify({
            status: "ready",
            checks: { database: "ok", dialect: "sqlite", postgis: "not_applicable_sqlite" },
            capabilities: {},
            timestamp: new Date().toISOString(),
          }),
          { status: 200 }
        );
      }
      return new Response(
        JSON.stringify({
          flood_segmentation: { state: "not_configured", note: "No weights configured." },
          damage_detection: { state: "not_configured", note: "Optional capability." },
          alert_delivery: { state: "mock_only", note: "Mock outbox only." },
        }),
        { status: 200 }
      );
    });

    render(<App />);

    expect(screen.getByText(/Skip to main content/i)).toBeInTheDocument();
    expect(screen.getByText(/Decision-support software only/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("flood_segmentation")).toBeInTheDocument();
    });
    expect(screen.getAllByText("not_configured").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("mock_only")).toBeInTheDocument();
  });

  it("displays accessible error alert when API is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Connection refused"));
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Connection refused/i);
    });
  });

  it("provides map legend and accessible table alternative on EventMap", () => {
    const sampleEvent: EventRecord = {
      id: "ev-1",
      name: "Demo Flood",
      hazard_type: "flood",
      status: "active",
      area_of_interest: {
        type: "Polygon",
        coordinates: [[[77.58, 12.96], [77.6, 12.96], [77.6, 12.98], [77.58, 12.98], [77.58, 12.96]]],
      } as GeoJSON.Polygon,
      started_at: "2026-12-06T04:00:00Z",
      observed_at: "2026-12-06T04:30:00Z",
      received_at: "2026-12-06T05:00:00Z",
      freshness: "current",
      source_name: "synthetic_training_scenario",
      data_mode: "demo",
      description: "Synthetic",
      limitations: [],
      version: 1,
    };

    render(
      <EventMap
        event={sampleEvent}
        areas={[]}
        referenceLayers={[]}
        risks={[]}
        teams={[]}
        routes={[]}
      />
    );

    expect(screen.getByText(/Map Legend/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Satellite \(Real Buildings\)/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Custom Directions & Reroute/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Estimate Building\/Infra Cost/i })).toBeInTheDocument();
    expect(screen.getByText(/Esri World Imagery/i)).toBeInTheDocument();
    expect(screen.getByText(/Suggested Route \(Unverified Safety\)/i)).toBeInTheDocument();

    const tableBtn = screen.getByRole("button", { name: /Accessible Table View/i });
    fireEvent.click(tableBtn);

    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("Demo Flood")).toBeInTheDocument();
  });

  it("preserves entered form inputs when event creation returns validation error", async () => {
    localStorage.setItem("sdp_access_token", "fake-token");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: { id: "u1", email: "analyst@demo.local", display_name: "Demo Analyst", is_active: true, roles: ["analyst"] },
            enable_demo_auth: true,
            data_mode_default: "demo",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/events") && init?.method === "POST") {
        return new Response(
          JSON.stringify({ error: { code: "INVALID_GEOMETRY", message: "Self-intersection detected" } }),
          { status: 422 }
        );
      }
      return new Response(JSON.stringify({ items: [] }), { status: 200 });
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <EventsPage />
        </AuthProvider>
      </MemoryRouter>
    );

    const nameInput = await screen.findByLabelText(/Event Name/i);
    fireEvent.change(nameInput, { target: { value: "My Unsaved Flood Draft" } });
    fireEvent.click(screen.getByRole("button", { name: /Create Event/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Self-intersection detected/i);
    });
    expect((screen.getByLabelText(/Event Name/i) as HTMLInputElement).value).toBe("My Unsaved Flood Draft");
  });

  it("renders NRSC 4-agent assistant cards when AssistantPanel runs", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          label: "GENERATED — Grounded in saved event records; human review required",
          mode: "multi_agent_deterministic_grounded",
          prompt_version: "nrsc-agentic-v2",
          model_used: "nrsc-agentic-v2",
          answer: "Brief",
          agents: [
            {
              agent_name: "Imagery & EO Detection Agent",
              role: "SAR / Optical / UAV",
              status: "reviewed",
              findings: ["1 evidence asset registered."],
              recommendation: "Verify pending polygons.",
            },
            {
              agent_name: "Damage & Rebuild Cost Agent",
              role: "Infrastructure Loss & Rebuild",
              status: "computed",
              findings: ["Rebuild baseline INR 5,000,000."],
              recommendation: "Scan OSM buildings on Map.",
            },
          ],
          reasoning_chain: ["Event active."],
          next_steps: ["Verify route before departure."],
        }),
        { status: 200 }
      )
    );

    render(<AssistantPanel eventId="ev-1" />);
    fireEvent.click(screen.getByRole("button", { name: /Run Agents/i }));

    await waitFor(() => {
      expect(screen.getByText("Imagery & EO Detection Agent")).toBeInTheDocument();
    });
    expect(screen.getByText("Damage & Rebuild Cost Agent")).toBeInTheDocument();
    expect(screen.getByText(/Rebuild baseline INR 5,000,000/i)).toBeInTheDocument();
  });
});
