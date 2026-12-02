import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import LoadingScreen from "./components/LoadingScreen.jsx";
import { useAuth } from "./auth.jsx";
import Login from "./pages/Login.jsx";
import Signup from "./pages/Signup.jsx";
import Placeholder from "./pages/Placeholder.jsx";
import CockpitDashboard from "./pages/CockpitDashboard.jsx";
import Scheduler from "./pages/Scheduler.jsx";
import Family from "./pages/Family.jsx";
import VariantDetail from "./pages/VariantDetail.jsx";
import Analytics from "./pages/Analytics.jsx";
import Chronicle from "./pages/Chronicle.jsx";
import Edge from "./pages/Edge.jsx";
import Clock from "./pages/Clock.jsx";
import WhatIf from "./pages/WhatIf.jsx";
import Regime from "./pages/Regime.jsx";
import Funnel from "./pages/Funnel.jsx";
import Combos from "./pages/Combos.jsx";
import TimeMachine from "./pages/TimeMachine.jsx";
import ChartDesk from "./pages/ChartDesk.jsx";
import AIAnalyst from "./pages/AIAnalyst.jsx";
import Settings from "./pages/Settings.jsx";
import LiveControl from "./pages/LiveControl.jsx";
import Charts from "./pages/Charts.jsx";
import Backtest from "./pages/Backtest.jsx";
import Brokers from "./pages/Brokers.jsx";
import RiskAudit from "./pages/RiskAudit.jsx";
import Organization from "./pages/Organization.jsx";

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen />;
  if (!user) return <Navigate to="/login" replace />;
  return <Layout>{children}</Layout>;
}
function PublicOnly({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen />;
  if (user) return <Navigate to="/" replace />;
  return children;
}

// Every cockpit page is now built — no styled placeholders remain.
const PLACEHOLDER_ROUTES = [];

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
      <Route path="/signup" element={<PublicOnly><Signup /></PublicOnly>} />

      {PLACEHOLDER_ROUTES.map((p) => (
        <Route key={p} path={p} element={<Protected><Placeholder /></Protected>} />
      ))}

      <Route path="/" element={<Protected><CockpitDashboard /></Protected>} />
      <Route path="/nifty" element={<Protected><Family index="NIFTY" /></Protected>} />
      <Route path="/sensex" element={<Protected><Family index="SENSEX" /></Protected>} />
      <Route path="/variant/:id" element={<Protected><VariantDetail /></Protected>} />
      <Route path="/analytics" element={<Protected><Analytics /></Protected>} />
      <Route path="/chronicle" element={<Protected><Chronicle /></Protected>} />
      <Route path="/edge" element={<Protected><Edge /></Protected>} />
      <Route path="/clock" element={<Protected><Clock /></Protected>} />
      <Route path="/what-if" element={<Protected><WhatIf /></Protected>} />
      <Route path="/regime" element={<Protected><Regime /></Protected>} />
      <Route path="/funnel" element={<Protected><Funnel /></Protected>} />
      <Route path="/combos" element={<Protected><Combos /></Protected>} />
      <Route path="/time-machine" element={<Protected><TimeMachine /></Protected>} />
      <Route path="/chart-desk" element={<Protected><ChartDesk /></Protected>} />
      <Route path="/ai" element={<Protected><AIAnalyst /></Protected>} />
      <Route path="/settings" element={<Protected><Settings /></Protected>} />
      <Route path="/live" element={<Protected><LiveControl /></Protected>} />
      <Route path="/charts" element={<Protected><Charts /></Protected>} />
      <Route path="/scheduler" element={<Protected><Scheduler /></Protected>} />
      <Route path="/backtest" element={<Protected><Backtest /></Protected>} />
      <Route path="/brokers" element={<Protected><Brokers /></Protected>} />
      <Route path="/risk" element={<Protected><RiskAudit /></Protected>} />
      <Route path="/org" element={<Protected><Organization /></Protected>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
