import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./components/AuthContext";
import { AlertsPage } from "./pages/AlertsPage";
import { AnalysisPage } from "./pages/AnalysisPage";
import { AuditAndSettingsPage } from "./pages/AuditAndSettingsPage";
import { CoordinationPage } from "./pages/CoordinationPage";
import { EventWorkspacePage } from "./pages/EventWorkspacePage";
import { EventsPage } from "./pages/EventsPage";
import { EvidencePage } from "./pages/EvidencePage";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { PlanningPage } from "./pages/PlanningPage";
import { PrioritiesPage } from "./pages/PrioritiesPage";

function AppShell() {
  const { user, signOut } = useAuth();

  return (
    <>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <header className="app-header">
        <div className="brand-group">
          <div className="brand-mark" aria-hidden="true">R</div>
          <div className="brand-copy">
            <h1>Disaster ResQ</h1>
            <span>Decision Intelligence</span>
          </div>
          <span
            className="disclaimer-pill"
            role="note"
            title="Decision-support software only — never autonomously dispatches emergency services, certifies route safety, or sends unapproved public alerts."
          >
            Decision-support software only · Human approval required
          </span>
        </div>

        <nav className="header-nav" aria-label="Primary navigation">
          <NavLink to="/" end>
            Overview
          </NavLink>
          {user && <NavLink to="/events">Events</NavLink>}
          {user && <NavLink to="/audit">Audit &amp; Models</NavLink>}
          {!user ? (
            <NavLink to="/login">Sign In</NavLink>
          ) : (
            <div className="user-pill">
              <span>
                {user.display_name} · <strong>{user.roles.join(", ")}</strong>
              </span>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => void signOut()}>
                Sign Out
              </button>
            </div>
          )}
        </nav>
      </header>

      <main id="main-content" className="container">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/events" element={<EventsPage />} />
          <Route path="/events/:eventId" element={<EventWorkspacePage />} />
          <Route path="/events/:eventId/evidence" element={<EvidencePage />} />
          <Route path="/events/:eventId/analysis" element={<AnalysisPage />} />
          <Route path="/events/:eventId/priorities" element={<PrioritiesPage />} />
          <Route path="/events/:eventId/planning" element={<PlanningPage />} />
          <Route path="/events/:eventId/coordination" element={<CoordinationPage />} />
          <Route path="/events/:eventId/alerts" element={<AlertsPage />} />
          <Route path="/audit" element={<AuditAndSettingsPage />} />
        </Routes>
      </main>
    </>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppShell />
      </AuthProvider>
    </BrowserRouter>
  );
}
