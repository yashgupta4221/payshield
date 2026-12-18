import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  Activity, Calculator, ClipboardCheck, CreditCard, LayoutDashboard, Menu, Network,
  Database, FlaskConical, ListChecks, PackageX, Scale, ScanSearch, X,
} from "lucide-react";
import { api } from "./api.js";
import AbuseRings from "./pages/AbuseRings.jsx";
import ChargebackDetail from "./pages/ChargebackDetail.jsx";
import Chargebacks from "./pages/Chargebacks.jsx";
import CostLab from "./pages/CostLab.jsx";
import FraudPulse from "./pages/FraudPulse.jsx";
import ModelEvidence from "./pages/ModelEvidence.jsx";
import Overview from "./pages/Overview.jsx";
import PaymentDetail from "./pages/PaymentDetail.jsx";
import RealData from "./pages/RealData.jsx";
import Transactions from "./pages/Transactions.jsx";
import Payments from "./pages/Payments.jsx";
import ReturnsRisk from "./pages/ReturnsRisk.jsx";
import ReviewQueue from "./pages/ReviewQueue.jsx";
import RiskCheck from "./pages/RiskCheck.jsx";

// The menu, in groups. Add new pages here and they appear in the sidebar and the top bar.
const NAV = [
  { group: "Home", items: [{ to: "/", label: "Overview", icon: LayoutDashboard }] },
  { group: "Fraud decisions", items: [
    { to: "/payments", label: "Payments", icon: CreditCard },
    { to: "/risk-check", label: "Risk Check", icon: ScanSearch },
    { to: "/review-queue", label: "Review Queue", icon: ClipboardCheck },
    { to: "/cost-lab", label: "Cost Lab", icon: Calculator },
    { to: "/model-evidence", label: "Model Evidence", icon: FlaskConical },
  ] },
  { group: "Real data", items: [
    { to: "/real-data", label: "IEEE-CIS Evidence", icon: Database },
    { to: "/transactions", label: "Transactions", icon: ListChecks },
  ] },
  { group: "Monitoring", items: [
    { to: "/fraud-pulse", label: "Fraud Pulse", icon: Activity },
    { to: "/abuse-rings", label: "Abuse Rings", icon: Network },
  ] },
  { group: "Post-transaction", items: [
    { to: "/chargebacks", label: "Chargebacks", icon: Scale },
    { to: "/returns-risk", label: "Returns Risk", icon: PackageX },
  ] },
];

function currentPage(pathname) {
  for (const { group, items } of NAV) {
    for (const item of items) {
      if (item.to === "/" ? pathname === "/" : pathname.startsWith(item.to)) return { group, ...item };
    }
  }
  return { group: "", label: "" };
}

function Sidebar({ open, onClose }) {
  return (
    <>
      <div onClick={onClose}
        className={`fixed inset-0 z-30 bg-slate-900/30 transition-opacity lg:hidden ${open ? "opacity-100" : "pointer-events-none opacity-0"}`} />
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-slate-200 bg-white transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex h-16 items-center gap-3 border-b border-slate-200 px-5">
          <img src="/payshield-mark.png?v=2" alt="PayShield logo" className="h-8 w-8 rounded-md" />
          <div className="leading-tight">
            <p className="text-[15px] font-semibold tracking-tight text-slate-900">PayShield</p>
            <p className="text-[11px] text-slate-500">Risk &amp; Recovery Platform</p>
          </div>
          <button onClick={onClose} className="ml-auto rounded-md p-1 text-slate-500 hover:bg-slate-100 lg:hidden" aria-label="Close menu">
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-5">
          {NAV.map(({ group, items }) => (
            <div key={group}>
              <p className="px-3 pb-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">{group}</p>
              <div className="space-y-0.5">
                {items.map(({ to, label, icon: Icon }) => (
                  <NavLink key={to} to={to} end={to === "/"} onClick={onClose}
                    className={({ isActive }) =>
                      `relative flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${
                        isActive ? "bg-slate-100 font-medium text-slate-900" : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"}`}>
                    {({ isActive }) => (
                      <>
                        {isActive && <span className="absolute inset-y-2 left-0 w-0.5 rounded-r bg-brand-700" />}
                        <Icon className={`h-4 w-4 ${isActive ? "text-brand-700" : "text-slate-400"}`} strokeWidth={1.75} />
                        {label}
                      </>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-slate-200 px-5 py-4 text-[11px] leading-relaxed text-slate-500">
          Sandbox environment<br />Synthetic data only · v0.1
        </div>
      </aside>
    </>
  );
}

function TopBar({ onMenu }) {
  const { pathname } = useLocation();
  const page = currentPage(pathname);
  const [online, setOnline] = useState(null);

  // Check the API every 30 seconds so the status indicator stays accurate
  useEffect(() => {
    const check = () => api.health().then((h) => setOnline(h.database === "up")).catch(() => setOnline(false));
    check();
    const timer = setInterval(check, 30_000);
    return () => clearInterval(timer);
  }, []);

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white px-4 sm:px-6 lg:px-8">
      <button onClick={onMenu} className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden" aria-label="Open menu">
        <Menu className="h-5 w-5" />
      </button>
      <p className="truncate text-sm text-slate-500">
        {page.group && <span>{page.group}<span className="px-2 text-slate-300">/</span></span>}
        <span className="font-medium text-slate-900">{page.label}</span>
      </p>
      <div className="ml-auto flex items-center gap-4 text-xs text-slate-500">
        <span className="hidden rounded border border-slate-200 px-2 py-0.5 font-medium uppercase tracking-wide sm:inline">Sandbox</span>
        <span className="flex items-center gap-1.5">
          <span className={`h-1.5 w-1.5 rounded-full ${online === false ? "bg-rose-600" : online ? "bg-brand-600" : "bg-slate-300"}`} />
          {online === false ? "API unavailable" : online ? "All systems operational" : "Connecting…"}
        </span>
      </div>
    </header>
  );
}

export default function App() {
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="min-h-screen lg:flex">
      <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="min-w-0 flex-1">
        <TopBar onMenu={() => setMenuOpen(true)} />
        <main className="mx-auto max-w-[1400px] p-4 sm:p-6 lg:p-8">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/payments" element={<Payments />} />
            <Route path="/payments/:id" element={<PaymentDetail />} />
            <Route path="/risk-check" element={<RiskCheck />} />
            <Route path="/review-queue" element={<ReviewQueue />} />
            <Route path="/model-evidence" element={<ModelEvidence />} />
            <Route path="/real-data" element={<RealData />} />
            <Route path="/transactions" element={<Transactions />} />
            <Route path="/cost-lab" element={<CostLab />} />
            <Route path="/fraud-pulse" element={<FraudPulse />} />
            <Route path="/abuse-rings" element={<AbuseRings />} />
            <Route path="/chargebacks" element={<Chargebacks />} />
            <Route path="/chargebacks/:id" element={<ChargebackDetail />} />
            <Route path="/returns-risk" element={<ReturnsRisk />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
