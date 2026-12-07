import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { useAuth } from "./authContext";
import { NotificationContext } from "./notificationContext";
import useNotificationWebSocket from "../hooks/useNotificationWebSocket";
import {
  getMyNotificationActivity,
  getUnreadNotificationCount,
  markAllNotificationsRead,
  markNotificationRead,
  normalizeNotification,
  deleteNotification,
} from "../services/notificationService";

export function NotificationProvider({ children }) {
  const { user } = useAuth();
  const userKey = user?.id ?? user?.email ?? "";
  const [activity, setActivity] = useState({
    ownerKey: "",
    cases: [],
    items: [],
  });
  const [loadState, setLoadState] = useState({
    ownerKey: "",
    loading: false,
  });
  const [error, setError] = useState("");
  const [readStateError, setReadStateError] = useState("");
  const [unreadCount, setUnreadCount] = useState(0);
  const requestSequence = useRef(0);

  const refresh = useCallback(async () => {
    if (!user) {
      setActivity({ ownerKey: "", cases: [], items: [] });
      setUnreadCount(0);
      return;
    }

    const requestId = ++requestSequence.current;
    setLoadState({ ownerKey: userKey, loading: true });
    setError("");
    try {
      const [result, count] = await Promise.all([
        getMyNotificationActivity(),
        getUnreadNotificationCount(),
      ]);
      if (requestId === requestSequence.current) {
        setActivity({
          ownerKey: userKey,
          cases: result.cases,
          items: result.notifications,
        });
        setUnreadCount(count);
      }
    } catch (loadError) {
      if (requestId === requestSequence.current) {
        setError(loadError.message || "Could not load your notifications.");
        setUnreadCount(0);
      }
    } finally {
      if (requestId === requestSequence.current) {
        setLoadState({ ownerKey: userKey, loading: false });
      }
    }
  }, [user, userKey]);

  useEffect(() => {
    if (user) {
      Promise.resolve().then(refresh);
    } else {
      requestSequence.current += 1;
      Promise.resolve().then(() => {
        setActivity({ ownerKey: "", cases: [], items: [] });
        setUnreadCount(0);
        setError("");
        setReadStateError("");
      });
    }
  }, [refresh, user]);

  const handleIncomingNotification = useCallback(
    (notification) => {
      const normalized = normalizeNotification(notification);
      setActivity((current) => {
        const items =
          current.ownerKey === userKey ? current.items : [];
        if (items.some((item) => item.id === normalized.id)) return current;
        return {
          ownerKey: userKey,
          cases: current.ownerKey === userKey ? current.cases : [],
          items: [normalized, ...items],
        };
      });
      if (!normalized.isRead) {
        setUnreadCount((count) => count + 1);
      }
    },
    [userKey],
  );

  useNotificationWebSocket({
    enabled: Boolean(user),
    onNotification: handleIncomingNotification,
    onReconnect: refresh,
  });

  const visibleActivity =
    activity.ownerKey === userKey
      ? activity
      : { ownerKey: userKey, cases: [], items: [] };
  const { items, cases } = visibleActivity;
  const loading =
    loadState.ownerKey === userKey ? loadState.loading : Boolean(user);

  const markAsRead = useCallback(
    async (id) => {
      setReadStateError("");
      try {
        await markNotificationRead(id);
        setActivity((current) => {
          const target = current.items.find((item) => item.id === id);
          if (target && !target.isRead) {
            setUnreadCount((count) => Math.max(0, count - 1));
          }
          return {
            ...current,
            items: current.items.map((item) =>
              item.id === id
                ? { ...item, isRead: true, readAt: new Date().toISOString() }
                : item,
            ),
          };
        });
      } catch (readError) {
        setReadStateError(
          readError.message || "Could not update the notification.",
        );
      }
    },
    [],
  );

  const markAllAsRead = useCallback(async () => {
    setReadStateError("");
    try {
      await markAllNotificationsRead();
      setActivity((current) => ({
        ...current,
        items: current.items.map((item) => ({ ...item, isRead: true })),
      }));
      setUnreadCount(0);
    } catch (readError) {
      setReadStateError(
        readError.message || "Could not mark notifications as read.",
      );
    }
  }, []);

  const removeNotification = useCallback(async (id) => {
    setReadStateError("");
    try {
      await deleteNotification(id);
      setActivity((current) => {
        const target = current.items.find((item) => item.id === id);
        if (target && !target.isRead) {
          setUnreadCount((count) => Math.max(0, count - 1));
        }
        return {
          ...current,
          items: current.items.filter((item) => item.id !== id),
        };
      });
    } catch (deleteError) {
      setReadStateError(
        deleteError.message || "Could not delete the notification.",
      );
    }
  }, []);

  const value = useMemo(
    () => ({
      items,
      cases,
      unreadCount,
      loading,
      error,
      readStateError,
      refresh,
      markAsRead,
      markAllAsRead,
      removeNotification,
      isRead: (id) =>
        Boolean(items.find((item) => item.id === id)?.isRead),
    }),
    [
      items,
      cases,
      unreadCount,
      loading,
      error,
      readStateError,
      refresh,
      markAsRead,
      markAllAsRead,
      removeNotification,
    ],
  );

  return (
    <NotificationContext.Provider value={value}>
      {children}
    </NotificationContext.Provider>
  );
}
