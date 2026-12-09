import assert from "node:assert/strict";
import test from "node:test";

import {
  chooseSelectedCaseId,
  getNotificationTarget,
  isUnavailableCaseNotification,
} from "./caseNavigation.js";

test("staff notification targets contain only the referenced case ID", () => {
  const notification = { caseId: 28, type: "case_submitted" };

  assert.equal(
    getNotificationTarget(notification, "admin"),
    "/dashboard/admin?case_id=28",
  );
  assert.equal(
    getNotificationTarget(notification, "coordinator"),
    "/dashboard/coordinator?case_id=28",
  );
  assert.equal(
    getNotificationTarget(notification, "department_staff"),
    "/dashboard/department?case_id=28",
  );
  assert.equal(
    getNotificationTarget(notification, "student"),
    "/cases/28",
  );
  assert.doesNotMatch(
    getNotificationTarget(
      { ...notification, caseTitle: "Private case title" },
      "admin",
    ),
    /Private|title|description/,
  );
});

test("deleted case notifications retain a safe workspace destination", () => {
  const notification = { caseId: null, type: "case_submitted" };

  assert.equal(isUnavailableCaseNotification(notification), true);
  assert.equal(getNotificationTarget(notification, "admin"), "/dashboard/admin");
  assert.equal(
    isUnavailableCaseNotification({ caseId: null, type: "new_message" }),
    false,
  );
});

test("dashboard selects the requested case and never substitutes another", () => {
  const cases = [{ id: 7 }, { id: 28 }];

  assert.equal(chooseSelectedCaseId(cases, "28", 7), 28);
  assert.equal(chooseSelectedCaseId(cases, "99", 7), null);
  assert.equal(chooseSelectedCaseId([], "28", 7), null);
  assert.equal(chooseSelectedCaseId(cases, "", 7), 7);
});
