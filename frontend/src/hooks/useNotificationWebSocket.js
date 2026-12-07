import { useEffect, useRef } from "react";

function getWebSocketUrl() {
  const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
  const path = "/api/v1/notifications/ws";

  if (apiBaseUrl) {
    const url = new URL(apiBaseUrl);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.pathname = path;
    url.search = "";
    url.hash = "";
    return url.toString();
  }

  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}${path}`;
}

export default function useNotificationWebSocket({
  enabled,
  onNotification,
  onReconnect,
}) {
  const socketRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const reconnectAttemptRef = useRef(0);
  const callbacksRef = useRef({ onNotification, onReconnect });

  useEffect(() => {
    callbacksRef.current = { onNotification, onReconnect };
  }, [onNotification, onReconnect]);

  useEffect(() => {
    if (!enabled) {
      socketRef.current?.close();
      socketRef.current = null;
      if (reconnectTimerRef.current) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      return undefined;
    }

    let disposed = false;

    function connect() {
      if (disposed || socketRef.current?.readyState === WebSocket.OPEN) return;

      const socket = new WebSocket(getWebSocketUrl());
      socketRef.current = socket;

      socket.onopen = () => {
        reconnectAttemptRef.current = 0;
        callbacksRef.current.onReconnect?.();
      };

      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === "notification" && payload.notification) {
            callbacksRef.current.onNotification?.(payload.notification);
          }
        } catch {
          // Ignore malformed real-time events; REST history remains authoritative.
        }
      };

      socket.onclose = () => {
        if (disposed) return;
        socketRef.current = null;
        const delay = Math.min(
          30000,
          1000 * (2 ** reconnectAttemptRef.current),
        );
        reconnectAttemptRef.current += 1;
        reconnectTimerRef.current = window.setTimeout(connect, delay);
      };

      socket.onerror = () => {
        socket.close();
      };
    }

    connect();

    return () => {
      disposed = true;
      if (reconnectTimerRef.current) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [enabled]);
}
