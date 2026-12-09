import { Link } from "react-router-dom";
import {
  Bell,
  CheckCheck,
  Clock3,
  MessageCircle,
  AlertTriangle,
  ClipboardCheck,
  Briefcase,
  ArrowUp,
  BellRing,
  CheckCircle2,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";

import { useNotifications } from "../context/notificationContext";
import { useAuth } from "../context/authContext";
import { statusTimestamp } from "../services/casePresentation";
import {
  getNotificationTarget,
  isUnavailableCaseNotification,
} from "../services/caseNavigation";

const priorityNotificationVisuals = {
  CASE_PRIORITY_CRITICAL: {
    label: "Critical priority",
    cardClass: "notification-priority-critical",
    Icon: ShieldAlert,
  },
  CASE_PRIORITY_UPGRADED: {
    label: "Priority upgraded",
    cardClass: "notification-priority-upgraded",
    Icon: ArrowUp,
  },
  CASE_URGENT_ESCALATION: {
    label: "Urgent safety escalation",
    cardClass: "notification-priority-urgent",
    Icon: ShieldAlert,
  },
  CASE_PRIORITY_REMINDER: {
    label: "Critical reminder",
    cardClass: "notification-priority-reminder",
    Icon: BellRing,
  },
  CASE_RESOLVED: {
    label: "Case resolved",
    cardClass: "notification-priority-resolved",
    Icon: CheckCircle2,
  },
};

function NotificationCard({
  notification,
  unread,
  onMarkRead,
  onDelete,
  role,
}) {
  const priorityVisual = priorityNotificationVisuals[notification.type];
  const target = getNotificationTarget(notification, role);
  const unavailableCase = isUnavailableCaseNotification(notification);

  return (
    <article
      className={`notification-card${unread ? " is-unread" : ""}${
        priorityVisual ? ` ${priorityVisual.cardClass}` : ""
      }`}
    >
      <div className={`notification-icon${priorityVisual ? " is-priority" : ""}`}>
        {priorityVisual ? (
          <priorityVisual.Icon size={20} aria-hidden="true" />
        ) : notification.type === "new_message" ? (
          <MessageCircle size={20} aria-hidden="true" />
        ) : notification.type?.startsWith("task") ? (
          <ClipboardCheck size={20} aria-hidden="true" />
        ) : notification.type === "deadline" ? (
          <AlertTriangle size={20} aria-hidden="true" />
        ) : notification.type?.includes("assigned") ? (
          <Briefcase size={20} aria-hidden="true" />
        ) : (
          <Clock3 size={20} aria-hidden="true" />
        )}
      </div>
      <div className="notification-content">
        <div className="notification-title-row">
          <h3>{notification.title}</h3>
          {unread && (
            <span className="notification-unread-dot" aria-label="Unread" />
          )}
        </div>
        {notification.caseId ? (
          <p className="notification-case-reference">
            Case {notification.caseId}
          </p>
        ) : unavailableCase ? (
          <p className="notification-case-reference" role="status">
            This case is no longer available.
          </p>
        ) : null}
        {notification.message && <p>{notification.message}</p>}
        <div className="notification-meta">
          <span>{statusTimestamp(notification.createdAt)}</span>
          {notification.type && (
            <>
              <span aria-hidden="true">·</span>
              <span>
                {priorityVisual?.label ||
                  notification.type.replaceAll("_", " ")}
              </span>
            </>
          )}
        </div>
        <div className="notification-actions">
          <Link
            to={target}
            onClick={() => {
              if (unread) onMarkRead(notification.id);
            }}
          >
            {notification.caseId ? "View case" : "Open workspace"}
          </Link>
          {unread && (
            <button
              type="button"
              className="notification-mark-read"
              onClick={() => onMarkRead(notification.id)}
            >
              Mark as read
            </button>
          )}
          <button
            type="button"
            className="notification-mark-read"
            onClick={() => onDelete(notification.id)}
          >
            Delete
          </button>
        </div>
      </div>
    </article>
  );
}

export default function Notifications() {
  const { user } = useAuth();
  const {
    items,
    unreadCount,
    loading,
    error,
    readStateError,
    refresh,
    markAsRead,
    markAllAsRead,
    removeNotification,
    isRead,
  } = useNotifications();

  return (
    <main className="page-container notifications-page">
      <Link to="/dashboard" className="back-link">
        ← Back to dashboard
      </Link>

      <section className="notifications-heading">
        <div>
          <span className="eyebrow">YOUR UPDATES</span>
          <h1>Notifications</h1>
          <p>Updates recorded in your cases and visible to you.</p>
        </div>
        <div className="notifications-heading-icon" aria-hidden="true">
          <Bell size={25} />
          {unreadCount > 0 && (
            <span className="notification-count">{unreadCount}</span>
          )}
        </div>
      </section>

      <section className="notifications-panel">
        <div className="notifications-toolbar">
          <div>
            <h2>Case activity</h2>
            <p>
              {loading
                ? "Loading notifications..."
                : error
                  ? "Notifications could not be loaded."
                  : unreadCount
                    ? `${unreadCount} unread`
                    : "No unread notifications."}
            </p>
          </div>
          <div className="notification-toolbar-actions">
            <button
              type="button"
              className="notification-mark-all"
              onClick={refresh}
              disabled={loading}
            >
              {loading ? "Refreshing..." : "Refresh updates"}
            </button>
            {!loading && unreadCount > 0 && (
              <button
                type="button"
                className="notification-mark-all"
                onClick={markAllAsRead}
              >
                <CheckCheck size={16} aria-hidden="true" />
                Mark all as read
              </button>
            )}
          </div>
        </div>

        <div className="notifications-list">
          {loading ? (
            <p role="status">Fetching your case activity...</p>
          ) : error ? (
            <div role="alert" className="notifications-empty">
              <MessageCircle size={25} aria-hidden="true" />
              <h3>Couldn't load updates</h3>
              <p>{error}</p>
              <button type="button" onClick={refresh}>
                Try again
              </button>
            </div>
          ) : items.length ? (
            items.map((notification) => (
              <NotificationCard
                key={notification.id}
                notification={notification}
                unread={!isRead(notification.id)}
                onMarkRead={markAsRead}
                onDelete={removeNotification}
                role={user?.role}
              />
            ))
          ) : (
            <div className="notifications-empty">
              <MessageCircle size={25} aria-hidden="true" />
              <h3>No case updates yet</h3>
              <p>Updates will appear here when they are recorded on a case.</p>
            </div>
          )}
        </div>

        <p className="notification-capability-note">
          <ShieldCheck size={15} aria-hidden="true" />
          Notifications are saved securely and delivered only to your account.
          Private message previews never include the complete message.
        </p>
        {readStateError && (
          <p role="alert" className="field-error">
            {readStateError}
          </p>
        )}
      </section>
    </main>
  );
}
