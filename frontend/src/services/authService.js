
import {
  apiRequest,
  setCsrfToken,
  clearCsrfToken,
} from "./api";

// Login and store the CSRF token in memory.
export async function refreshCsrfToken() {
  const response = await apiRequest("/api/v1/auth/csrf", {
    method: "POST",
  });

  setCsrfToken(response.csrf_token);
  return response.csrf_token;
}
export async function login(email, password) {
  const response = await apiRequest("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });

  setCsrfToken(response.csrf_token);

  return response.user;
}

export function requestPasswordReset(email) {
  return apiRequest("/api/v1/auth/password-reset/request", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function validatePasswordResetToken(token) {
  return apiRequest("/api/v1/auth/password-reset/validate", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export function confirmPasswordReset(token, password, confirmPassword) {
  return apiRequest("/api/v1/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify({
      token,
      password,
      confirm_password: confirmPassword,
    }),
  });
}

export function registerStudent({
  name,
  email,
  phone,
  departmentCourse,
  currentSemester,
  password,
  confirmPassword,
}) {
  return apiRequest("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify({
      name,
      email,
      phone,
      department_course: departmentCourse,
      current_semester: currentSemester,
      password,
      confirm_password: confirmPassword,
    }),
  });
}

export function verifyStudentEmail(email, otp) {
  return apiRequest("/api/v1/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ email, otp }),
  });
}

export function resendStudentVerification(email) {
  return apiRequest("/api/v1/auth/resend-verification", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

// Get the currently authenticated user.
export function getCurrentUser() {
  return apiRequest("/api/v1/auth/me");
}

export function updateMyProfile(profile) {
  return apiRequest("/api/v1/auth/me", {
    method: "PATCH",
    body: JSON.stringify(profile),
  });
}

export function getMyNotifications() {
  return apiRequest("/api/v1/notifications");
}

// Logout and clear the local CSRF token.
export async function logout() {
  try {
    await apiRequest("/api/v1/auth/logout", {
      method: "POST",
    });
  } finally {
    clearCsrfToken();
  }
}