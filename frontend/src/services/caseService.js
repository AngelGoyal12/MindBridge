
import { apiRequest } from "./api";

export function getMyCases() {
  return apiRequest("/api/v1/cases");
}

export function getCaseById(caseId) {
  return apiRequest(`/api/v1/cases/${encodeURIComponent(caseId)}`);
}

export function updateCaseIdentity(caseId, identityMode) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/identity`,
    {
      method: "PATCH",
      body: JSON.stringify({ identity_mode: identityMode }),
    },
  );
}

export function getCaseConsents(caseId) {
  return apiRequest(`/api/v1/cases/${encodeURIComponent(caseId)}/consent`);
}

export function grantCaseConsent(caseId, consent) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/consent`,
    {
      method: "POST",
      body: JSON.stringify(consent),
    },
  );
}

export function withdrawCaseConsent(caseId, consentId) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/consent/${encodeURIComponent(consentId)}/withdraw`,
    { method: "PATCH" },
  );
}

export function getCaseDisclosureAudit(caseId) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/disclosure-audit`,
  );
}

export function createCase(caseData) {
  return apiRequest("/api/v1/cases", {
    method: "POST",
    body: JSON.stringify(caseData),
  });
}

export function updateCase(caseId, updates) {
  return apiRequest(`/api/v1/cases/${encodeURIComponent(caseId)}`, {
    method: "PATCH",
    body: JSON.stringify(updates),
  });
}

export function getCoordinatorCases(priorityLevel = "all") {
  const query = priorityLevel === "all"
    ? ""
    : `?priority_level=${encodeURIComponent(priorityLevel)}`;
  return apiRequest(`/api/v1/coordinator/cases${query}`);
}

export function getCoordinatorCase(caseId) {
  return apiRequest(
    `/api/v1/coordinator/cases/${encodeURIComponent(caseId)}`,
  );
}

export function getCoordinatorPriorityStatistics() {
  return apiRequest("/api/v1/coordinator/cases/priority-statistics");
}

export function getSimilarCases(caseId) {
  return apiRequest(
    `/api/v1/coordinator/cases/${encodeURIComponent(caseId)}/similar`
  );
}

export function updateCoordinatorCaseStatus(caseId, status, closureOutcome) {
  return apiRequest(
    `/api/v1/coordinator/cases/${encodeURIComponent(caseId)}/status`,
    {
      method: "PATCH",
      body: JSON.stringify({
        status,
        ...(closureOutcome ? { closure_outcome: closureOutcome } : {}),
      }),
    },
  );
}

export function createCoordinatorProgressUpdate(caseId, update) {
  return apiRequest(
    `/api/v1/coordinator/cases/${encodeURIComponent(caseId)}/updates`,
    {
      method: "POST",
      body: JSON.stringify(update),
    },
  );
}

export function getCoordinatorActionRequests() {
  return apiRequest("/api/v1/coordinator/action-requests");
}

export function decideCoordinatorActionRequest(requestId, status) {
  return apiRequest(
    `/api/v1/coordinator/action-requests/${encodeURIComponent(requestId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ status }),
    },
  );
}

export function getAdminCases(spamFilter = "all", priorityLevel = "all") {
  const params = new URLSearchParams({ spam_filter: spamFilter });
  if (priorityLevel !== "all") {
    params.set("priority_level", priorityLevel);
  }
  return apiRequest(
    `/api/v1/admin/cases?${params.toString()}`
  );
}

export function getAdminCase(caseId) {
  return apiRequest(`/api/v1/admin/cases/${encodeURIComponent(caseId)}`);
}

export function getAdminPriorityStatistics() {
  return apiRequest("/api/v1/admin/cases/priority-statistics");
}

export function updateAdminCasePriority(caseId, priorityLevel, reason) {
  return apiRequest(
    `/api/v1/admin/cases/${encodeURIComponent(caseId)}/priority`,
    {
      method: "PATCH",
      body: JSON.stringify({ priority_level: priorityLevel, reason }),
    },
  );
}

export function removeAdminCasePriorityOverride(caseId, reason) {
  return apiRequest(
    `/api/v1/admin/cases/${encodeURIComponent(caseId)}/priority`,
    {
      method: "DELETE",
      body: JSON.stringify({ reason }),
    },
  );
}

export function updateCasePriorityInputs(caseId, inputs) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/priority-inputs`,
    {
      method: "PATCH",
      body: JSON.stringify(inputs),
    },
  );
}

export function triggerCaseSafetyEscalation(caseId, reason) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/urgent-escalation`,
    {
      method: "POST",
      body: JSON.stringify({ verified: true, reason }),
    },
  );
}

export function acknowledgeCaseSafetyEscalation(caseId, reason) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/urgent-escalation/acknowledge`,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    },
  );
}

export function markCaseAsGenuine(caseId) {
  return apiRequest(
    `/api/v1/admin/cases/${encodeURIComponent(caseId)}/spam-review`,
    {
      method: "PATCH",
    },
  );
}
export function getCoordinators() {
  return apiRequest("/api/v1/admin/coordinators");
}

export function assignCoordinator(caseId, coordinatorEmail) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/assign`,
    {
      method: "PATCH",
      body: JSON.stringify({ coordinator_email: coordinatorEmail }),
    },
  );
}

export function acceptCoordinatorInvitation(invitation) {
  return apiRequest("/api/v1/coordinator-invitations/accept", {
    method: "POST",
    body: JSON.stringify(invitation),
  });
}

export function assignDepartment(caseId, department) {
  return apiRequest(
    `/api/v1/cases/${encodeURIComponent(caseId)}/department`,
    {
      method: "PATCH",
      body: JSON.stringify({ department }),
    },
  );
}

export function getAuthorizedDepartments() {
  return apiRequest("/api/v1/departments");
}

export function getDepartmentCases(priorityLevel = "all") {
  const query = priorityLevel === "all"
    ? ""
    : `?priority_level=${encodeURIComponent(priorityLevel)}`;
  return apiRequest(`/api/v1/department/cases${query}`);
}

export function getDepartmentCase(caseId) {
  return apiRequest(
    `/api/v1/department/cases/${encodeURIComponent(caseId)}`,
  );
}

export function createDepartmentActionRequest(caseId, request) {
  return apiRequest(
    `/api/v1/department/cases/${encodeURIComponent(caseId)}/action-requests`,
    {
      method: "POST",
      body: JSON.stringify(request),
    },
  );
}

// ---------------- Department tasks ----------------

export function createDepartmentTask(caseId, task) {
  return apiRequest(
    `/api/v1/coordinator/cases/${encodeURIComponent(caseId)}/tasks`,
    {
      method: "POST",
      body: JSON.stringify(task),
    },
  );
}

export function getCoordinatorTasks() {
  return apiRequest("/api/v1/coordinator/tasks");
}

export function reviewDepartmentTask(taskId, action, note) {
  return apiRequest(
    `/api/v1/coordinator/tasks/${encodeURIComponent(taskId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ action, ...(note ? { note } : {}) }),
    },
  );
}

export function getDepartmentTasks() {
  return apiRequest("/api/v1/department/tasks");
}

export function getDepartmentTaskSummary() {
  return apiRequest("/api/v1/department/tasks/summary");
}

export function updateDepartmentTaskStatus(taskId, status, note) {
  return apiRequest(
    `/api/v1/department/tasks/${encodeURIComponent(taskId)}/status`,
    {
      method: "PATCH",
      body: JSON.stringify({ status, ...(note ? { note } : {}) }),
    },
  );
}

// ---------------- Staff assignment, claiming and Main Coordinator tasks ----------------

export function getDepartmentStaff(department) {
  return apiRequest(
    `/api/v1/department-staff?department=${encodeURIComponent(department)}`,
  );
}

export function assignTaskToStaff(taskId, staffId, { asAdmin = false } = {}) {
  const base = asAdmin ? "/api/v1/admin/tasks" : "/api/v1/coordinator/tasks";
  return apiRequest(`${base}/${encodeURIComponent(taskId)}/assignee`, {
    method: "PATCH",
    body: JSON.stringify({ staff_id: staffId }),
  });
}

export function claimDepartmentTask(taskId) {
  return apiRequest(
    `/api/v1/department/tasks/${encodeURIComponent(taskId)}/claim`,
    { method: "POST" },
  );
}

export function createAdminDepartmentTask(caseId, task) {
  return apiRequest(
    `/api/v1/admin/cases/${encodeURIComponent(caseId)}/tasks`,
    {
      method: "POST",
      body: JSON.stringify(task),
    },
  );
}

export function getAdminTasks() {
  return apiRequest("/api/v1/admin/tasks");
}

export function reviewAdminTask(taskId, action, note) {
  return apiRequest(
    `/api/v1/admin/tasks/${encodeURIComponent(taskId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ action, ...(note ? { note } : {}) }),
    },
  );
}

// ---------------- Internal messaging ----------------

export function getMessageRecipients() {
  return apiRequest("/api/v1/messages/recipients");
}

export function getMessageInbox() {
  return apiRequest("/api/v1/messages/inbox");
}

export function getSentMessages() {
  return apiRequest("/api/v1/messages/sent");
}

export function getUnreadMessageCount() {
  return apiRequest("/api/v1/messages/unread-count");
}

export function sendInternalMessage(message) {
  return apiRequest("/api/v1/messages", {
    method: "POST",
    body: JSON.stringify(message),
  });
}

export function markMessageRead(messageId) {
  return apiRequest(
    `/api/v1/messages/${encodeURIComponent(messageId)}/read`,
    { method: "PATCH" },
  );
}


// ---------------- AI Coordinator Insights ----------------

export function getCoordinatorAIInsights() {
  return apiRequest("/api/v1/coordinator/ai-insights");
}


// ---------------- AI Case Action Plan ----------------

export function generateCaseAIActionPlan(caseId) {
  return apiRequest(
    `/api/v1/coordinator/cases/${caseId}/ai-action-plan`,
    {
      method: "POST",
    }
  );
}
