import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "./features/auth/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { PublicLayout } from "./layouts/PublicLayout";
import { LandingPage } from "./pages/LandingPage";
import { HelpdeskDirectoryPage } from "./pages/HelpdeskDirectoryPage";
import { StaffLoginPage } from "./pages/StaffLoginPage";
import { FamilyPortalPage } from "./pages/FamilyPortalPage";
import { StaffDashboardShell } from "./pages/StaffDashboardShell";
import { ScanPage } from "./pages/ScanPage";
import { TagLandingPage } from "./pages/TagLandingPage";
import { QrInventoryPage } from "./pages/QrInventoryPage";
import { FoundSomeonePage } from "./pages/FoundSomeonePage";
import { StaffReportsPage } from "./pages/StaffReportsPage";
import { StaffMatchesPage } from "./pages/StaffMatchesPage";
import { StaffCasesPage } from "./pages/StaffCasesPage";
import { AuditViewerPage } from "./pages/AuditViewerPage";
import { StaffSyncPage } from "./pages/StaffSyncPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { AnalyticsDashboardPage } from "./pages/AnalyticsDashboardPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
      refetchOnReconnect: false,
    },
  },
});

export function AppRoutes() {
  return (
    <PublicLayout>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/scan" element={<ScanPage />} />
        <Route path="/tag/:token" element={<TagLandingPage />} />
        <Route path="/found-someone" element={<FoundSomeonePage />} />
        <Route path="/helpdesks" element={<HelpdeskDirectoryPage />} />
        <Route path="/family" element={<FamilyPortalPage />} />
        <Route path="/staff/login" element={<StaffLoginPage />} />
        <Route
          path="/staff"
          element={
            <ProtectedRoute
              allowedRoles={[
                "REG_OPERATOR",
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
              ]}
            >
              <StaffDashboardShell />
            </ProtectedRoute>
          }
        />
        <Route
          path="/staff/reports"
          element={
            <ProtectedRoute
              allowedRoles={[
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
              ]}
            >
              <StaffReportsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/staff/cases"
          element={
            <ProtectedRoute
              allowedRoles={[
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
              ]}
            >
              <StaffCasesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/staff/audit"
          element={
            <ProtectedRoute allowedRoles={["OFFICER", "SUPER_ADMIN"]}>
              <AuditViewerPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/staff/matches"
          element={
            <ProtectedRoute
              allowedRoles={[
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
              ]}
            >
              <StaffMatchesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/notifications"
          element={
            <ProtectedRoute
              allowedRoles={[
                "GUARDIAN",
                "REG_OPERATOR",
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
              ]}
            >
              <NotificationsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/staff/analytics"
          element={
            <ProtectedRoute
              allowedRoles={["HELPDESK_MANAGER", "OFFICER", "SUPER_ADMIN"]}
            >
              <AnalyticsDashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/staff/sync"
          element={
            <ProtectedRoute
              allowedRoles={[
                "REG_OPERATOR",
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
              ]}
            >
              <StaffSyncPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/staff/qr-inventory"
          element={
            <ProtectedRoute
              allowedRoles={[
                "REG_OPERATOR",
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
              ]}
            >
              <QrInventoryPage />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </PublicLayout>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
