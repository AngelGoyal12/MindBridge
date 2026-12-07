import { apiRequest } from "./api";
import { getMyCases } from "./caseService";

export function normalizeNotification(notification) {
  return {
    id: notification.id,
    caseId: notification.case_id ?? null,
    title: notification.title,
    message: notification.message,
    type: notification.notification_type,
    isRead: Boolean(notification.is_read),
    createdAt: notification.created_at,
    readAt: notification.read_at,
  };
}

export async function getNotifications({ skip = 0, limit = 50 } = {}) {
  const notifications = await apiRequest(
    `/api/v1/notifications?skip=${encodeURIComponent(skip)}&limit=${encodeURIComponent(limit)}`,
  );
  return notifications.map(normalizeNotification);
}

export async function getUnreadNotificationCount() {
  const result = await apiRequest("/api/v1/notifications/unread-count");
  return result.unread ?? 0;
}

export async function markNotificationRead(notificationId) {
  return apiRequest(
    `/api/v1/notifications/${encodeURIComponent(notificationId)}/read`,
    { method: "PATCH" },
  );
}

export async function markAllNotificationsRead() {
  return apiRequest("/api/v1/notifications/read-all", {
    method: "PATCH",
  });
}

export async function deleteNotification(notificationId) {
  return apiRequest(
    `/api/v1/notifications/${encodeURIComponent(notificationId)}`,
    { method: "DELETE" },
  );
}

export async function getMyNotificationActivity() {
  const cases = await getMyCases().catch(() => []);
  const notifications = await getNotifications();
  return { cases, notifications };
}
