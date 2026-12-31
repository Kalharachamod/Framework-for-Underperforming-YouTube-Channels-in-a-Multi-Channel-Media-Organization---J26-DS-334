import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Loading } from "../../components/common/States";
import "./component1.css";

const DataCollectionPage = lazy(() => import("./pages/DataCollectionPage").then((m) => ({ default: m.DataCollectionPage })));
const ChannelPortfolioPage = lazy(() => import("./pages/ChannelPortfolioPage").then((m) => ({ default: m.ChannelPortfolioPage })));
const PredictionsPage = lazy(() => import("./pages/PredictionsPage").then((m) => ({ default: m.PredictionsPage })));
const MethodologyPage = lazy(() => import("./pages/MethodologyPage").then((m) => ({ default: m.MethodologyPage })));
const HoldoutPage = lazy(() => import("./pages/HoldoutPage").then((m) => ({ default: m.HoldoutPage })));
const PeersPage = lazy(() => import("./pages/PeersPage").then((m) => ({ default: m.PeersPage })));

/** Component 1 routes, mounted under /c1/*. The old mock-up paths redirect to the honest pages. */
export function C1Routes() {
  return (
    <Suspense fallback={<Loading variant="block" label="Loading Component 1…" />}>
      <Routes>
        <Route path="collection" element={<DataCollectionPage />} />
        <Route path="portfolio" element={<ChannelPortfolioPage />} />
        <Route path="predictions" element={<PredictionsPage />} />
        <Route path="methodology" element={<MethodologyPage />} />
        <Route path="holdout" element={<HoldoutPage />} />
        <Route path="peers" element={<PeersPage />} />
        {/* Links from the landing page, workspace switcher and portal still use these paths. */}
        <Route path="growth-prediction" element={<Navigate to="/c1/predictions" replace />} />
        <Route path="growth-evaluation" element={<Navigate to="/c1/methodology" replace />} />
        <Route path="niche-pooling" element={<Navigate to="/c1/methodology" replace />} />
        <Route path="*" element={<Navigate to="/c1/collection" replace />} />
      </Routes>
    </Suspense>
  );
}
