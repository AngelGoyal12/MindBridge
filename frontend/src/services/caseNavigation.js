const dashboardPaths = {
  admin: "/dashboard/admin",
  coordinator: "/dashboard/coordinator",
  department_staff: "/dashboard/department",
};

export function getNotificationTarget(notification, role) {
  if (role === "student") {
    return notification.caseId
      ? `/cases/${encodeURIComponent(notification.caseId)}`
      : "/dashboard/student";
  }

  const dashboardPath = dashboardPaths[role] || dashboardPaths.admin;
  return notification.caseId
    ? `${dashboardPath}?case_id=${encodeURIComponent(notification.caseId)}`
    : dashboardPath;
}

export function isUnavailableCaseNotification(notification) {
  return (
    !notification.caseId &&
    String(notification.type || "").toLowerCase().startsWith("case_")
  );
}

export function chooseSelectedCaseId(cases, requestedCaseId, currentCaseId) {
  if (!cases.length) return null;

  if (requestedCaseId) {
    const requestedId = Number(requestedCaseId);
    return (
      Number.isSafeInteger(requestedId) &&
      requestedId > 0 &&
      cases.some((item) => item.id === requestedId)
    )
      ? requestedId
      : null;
  }

  return cases.some((item) => item.id === currentCaseId)
    ? currentCaseId
    : cases[0].id;
}
