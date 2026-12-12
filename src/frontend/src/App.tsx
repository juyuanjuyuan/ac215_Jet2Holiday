import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ClaimPage } from "./pages/ClaimPage";
import { HomePage } from "./pages/HomePage";
import { HomeRedirect, LedgerPage } from "./pages/LedgerPage";
import { CalibrationPage } from "./pages/CalibrationPage";
import { LadderPage } from "./pages/LadderPage";
import { LivePage } from "./pages/LivePage";
import { NotFound } from "./pages/NotFound";

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="companies" element={<HomeRedirect />} />
        <Route path="companies/:cik" element={<LedgerPage />} />
        <Route path="claims/:id" element={<ClaimPage />} />
        <Route path="live" element={<LivePage />} />
        <Route path="calibration" element={<CalibrationPage />} />
        <Route path="ladder" element={<LadderPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
