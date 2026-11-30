import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ClaimPage } from "./pages/ClaimPage";
import { HomeRedirect, LedgerPage } from "./pages/LedgerPage";
import { NotFound } from "./pages/NotFound";

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomeRedirect />} />
        <Route path="companies/:cik" element={<LedgerPage />} />
        <Route path="claims/:id" element={<ClaimPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
