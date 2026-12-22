import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router";

import { usingStubs } from "./api/client";
import { ClinicPicker, ClinicProvider } from "./clinic";
import { PatientsPage } from "./pages/PatientsPage";
import { FillPage } from "./pages/Placeholders";
import { TemplateReviewPage } from "./pages/TemplateReviewPage";
import { TemplatesPage } from "./pages/TemplatesPage";

const NAV = [
  { to: "/fill", label: "Fill a form" },
  { to: "/templates", label: "Templates" },
  { to: "/patients", label: "Patients" },
];

export function App() {
  return (
    <BrowserRouter>
      <ClinicProvider>
        <div className="app">
          <header className="topbar">
            <span className="brand">PA Autofill</span>
            <nav>
              {NAV.map((item) => (
                <NavLink key={item.to} to={item.to}>
                  {item.label}
                </NavLink>
              ))}
            </nav>
            <div className="topbar-right">
              {usingStubs && <span className="badge warn">Stub data</span>}
              <span className="badge">Synthetic data only</span>
              <ClinicPicker />
            </div>
          </header>
          <main>
            <Routes>
              <Route path="/" element={<Navigate to="/patients" replace />} />
              <Route path="/fill" element={<FillPage />} />
              <Route path="/templates" element={<TemplatesPage />} />
              <Route path="/templates/:id" element={<TemplateReviewPage />} />
              <Route path="/patients" element={<PatientsPage />} />
              <Route path="*" element={<Navigate to="/patients" replace />} />
            </Routes>
          </main>
        </div>
      </ClinicProvider>
    </BrowserRouter>
  );
}
