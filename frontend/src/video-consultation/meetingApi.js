
import { apiRequest } from "../services/api";

const BASE = "/api/v1/video/meetings";

export function createMeeting({
  case_id,
  scheduled_at,
  duration_minutes = 30,
}) {
  return apiRequest(BASE, {
    method: "POST",
    body: JSON.stringify({
      case_id,
      scheduled_at,
      duration_minutes,
    }),
  });
}

export function getMeetings() {
  return apiRequest(BASE);
}

export function consentToMeeting(meetingId) {
  return apiRequest(`${BASE}/${meetingId}/consent`, {
    method: "POST",
  });
}

export function getMeetingJoinDetails(meetingId) {
  return apiRequest(`${BASE}/${meetingId}/join`);
}
