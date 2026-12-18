import { NavLink, Route, Routes } from "react-router-dom";
import CostLab from "./pages/CostLab.jsx";
import FraudPulse from "./pages/FraudPulse.jsx";
import AbuseRings from "./pages/AbuseRings.jsx";
import Chargebacks from "./pages/Chargebacks.jsx";
import ChargebackDetail from "./pages/ChargebackDetail.jsx";
import Overview from "./pages/Overview.jsx";
import PaymentDetail from "./pages/PaymentDetail.jsx";
import Payments from "./pages/Payments.jsx";
import ReviewQueue from "./pages/ReviewQueue.jsx";
import RiskCheck from "./pages/RiskCheck.jsx";

const NAV = [
  { to: "/", label: "Overview" },
  { to: "/payments", label: "Payments" },
  { to: "/risk-check", label: "Risk Check" },
  { to: "/review-queue", label: "Review Queue" },
  { to: "/cost-lab", label: "Cost Lab" },
  { to: "/fraud-pulse", label: "Fraud Pulse" },
  { to: "/abuse-rings", label: "Abuse Rings" },
  { to: "/chargebacks", label: "Chargebacks" },
];

export default function App() {
  return (
    <div className="flex min-h-screen">
      <aside className="w-56 shrink-0 border-r border-slate-200 bg-white">
        <div className="flex items-center gap-2 px-5 py-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 font-bold text-white">P</div>
          <div>
            <p className="font-semibold text-slate-900">PayShield</p>
            <p className="text-xs text-slate-500">Fraud + Recovery</p>
          </div>
        </div>
        <p className="px-6 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Fraud</p>
        <nav className="space-y-1 px-3">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.to === "/"}
              className={({ isActive }) =>
                `block rounded-lg px-3 py-2 text-sm font-medium ${
                  isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100"}`}>
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <main className="flex-1 overflow-x-hidden p-8">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/payments" element={<Payments />} />
          <Route path="/payments/:id" element={<PaymentDetail />} />
          <Route path="/risk-check" element={<RiskCheck />} />
          <Route path="/review-queue" element={<ReviewQueue />} />
          <Route path="/cost-lab" element={<CostLab />} />
          <Route path="/fraud-pulse" element={<FraudPulse />} />
          <Route path="/abuse-rings" element={<AbuseRings />} />
          <Route path="/chargebacks" element={<Chargebacks />} />
          <Route path="/chargebacks/:id" element={<ChargebackDetail />} />
        </Routes>
      </main>
    </div>
  );
}
