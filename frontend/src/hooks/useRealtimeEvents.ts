import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getAccessToken } from "../api/client";
import { useAuth } from "../features/auth/AuthContext";

export function useRealtimeEvents() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (!user) {
      setConnected(false);
      return;
    }

    const token = getAccessToken();
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const qs = token ? `?token=${encodeURIComponent(token)}` : "";
    const wsUrl = `${proto}//${window.location.host}/api/v1/ws/events${qs}`;

    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => setConnected(false);
      ws.onerror = () => setConnected(false);
      ws.onmessage = () => {
        queryClient.invalidateQueries({ queryKey: ["staff-cases"] });
        queryClient.invalidateQueries({ queryKey: ["staff-matches"] });
        queryClient.invalidateQueries({ queryKey: ["staff-found-reports"] });
        queryClient.invalidateQueries({ queryKey: ["staff-missing-reports"] });
        queryClient.invalidateQueries({ queryKey: ["family-cases"] });
        queryClient.invalidateQueries({ queryKey: ["notifications"] });
      };
    } catch {
      setConnected(false);
    }

    // Polling fallback when WS is disconnected
    const interval = window.setInterval(() => {
      if (!connected) {
        queryClient.invalidateQueries({ queryKey: ["notifications"] });
      }
    }, 20_000);

    return () => {
      window.clearInterval(interval);
      ws?.close();
    };
  }, [user, queryClient]);

  return { connected };
}
