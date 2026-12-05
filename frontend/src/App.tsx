import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { canUseApp, initAuth, useAuth } from "./lib/auth";
import Shell from "./components/Shell";
import LoginPage, { SetPasswordPage } from "./pages/LoginPage";
import LandingPage from "./pages/LandingPage";

// App pages load on demand (audit Low: the whole app was one 1 MB chunk).
// The landing and login pages stay in the main bundle for the first paint.
const UploadPage = lazy(() => import("./pages/UploadPage"));
const DatasetsPage = lazy(() => import("./pages/DatasetsPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const AnalysisPickerPage = lazy(() => import("./pages/AnalysisPickerPage"));
const SelfAnalysisPage = lazy(() => import("./pages/SelfAnalysisPage"));
const MergerAnalysisPage = lazy(() => import("./pages/MergerAnalysisPage"));
const BenchmarkAnalysisPage = lazy(() => import("./pages/BenchmarkAnalysisPage"));
const AssistantPage = lazy(() => import("./pages/AssistantPage"));

function PageFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center text-sm text-ink-muted" role="status">
      Loading…
    </div>
  );
}

export default function App() {
  const location = useLocation();
  const auth = useAuth();

  useEffect(() => {
    void initAuth();
  }, []);

  // Public landing page — explains the product before sign-in.
  if (location.pathname === "/") {
    return <LandingPage />;
  }

  if (location.pathname === "/login") {
    return <LoginPage />;
  }

  if (auth.status === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-ink-muted" role="status">
        Checking your session…
      </div>
    );
  }

  if (auth.recovery && auth.status === "signedIn") {
    return <SetPasswordPage />;
  }

  if (!canUseApp(auth)) {
    // Signed out: show the landing page first. It remembers where you were
    // going, so signing in from there still takes you back to that page.
    return <Navigate to="/" replace state={{ from: location.pathname + location.search }} />;
  }

  return (
    <Shell>
      <Suspense fallback={<PageFallback />}>
      <Routes>
        <Route path="/upload" element={<UploadPage />} />
        <Route path="/datasets" element={<DatasetsPage />} />
        <Route path="/datasets/:datasetId" element={<DashboardPage />} />
        <Route
          path="/datasets/:datasetId/analysis"
          element={<AnalysisPickerPage />}
        />
        <Route
          path="/datasets/:datasetId/analysis/self"
          element={<SelfAnalysisPage />}
        />
        <Route
          path="/datasets/:datasetId/analysis/merger"
          element={<MergerAnalysisPage />}
        />
        <Route
          path="/datasets/:datasetId/analysis/benchmark"
          element={<BenchmarkAnalysisPage />}
        />
        <Route path="/assistant" element={<AssistantPage />} />
        <Route path="*" element={<Navigate to="/datasets" replace />} />
      </Routes>
      </Suspense>
    </Shell>
  );
}
