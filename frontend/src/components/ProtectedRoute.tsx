import { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { UserRole } from "../api/client";
import { useAuth } from "../features/auth/AuthContext";

interface ProtectedRouteProps {
  allowedRoles: UserRole[];
  redirectTo?: string;
  children: ReactNode;
}

export function ProtectedRoute({
  allowedRoles,
  redirectTo = "/staff/login",
  children,
}: ProtectedRouteProps) {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 text-slate-600 text-sm">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return <Navigate to={redirectTo} replace />;
  }

  if (!allowedRoles.includes(user.role)) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-red-900 space-y-2">
        <h1 className="text-lg font-bold">Access Restricted</h1>
        <p className="text-sm">
          Your role ({user.role}) does not have permission to open this workspace.
        </p>
      </div>
    );
  }

  return <>{children}</>;
}
