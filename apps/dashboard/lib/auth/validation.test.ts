// Run with `pnpm test` (Node's built-in test runner, no extra dependency).
import assert from "node:assert/strict";
import { test } from "node:test";

import { collect, emailError, friendlyFieldError, newPasswordError, PASSWORD_MIN, requiredError } from "./validation.ts";

test("email: required, then well-formed", () => {
  assert.equal(emailError(""), "Enter your work email.");
  assert.equal(emailError("amina"), "Enter a valid email address, like name@organization.com.");
  assert.equal(emailError("amina@bank"), "Enter a valid email address, like name@organization.com.");
  assert.equal(emailError("amina @bank.com"), "Enter a valid email address, like name@organization.com.");
  assert.equal(emailError("amina@bank.com.ng"), undefined);
});

test("new password: required, then long enough", () => {
  assert.equal(newPasswordError(""), "Choose a password.");
  assert.equal(newPasswordError("x".repeat(PASSWORD_MIN - 1)), `Use at least ${PASSWORD_MIN} characters.`);
  assert.equal(newPasswordError("x".repeat(PASSWORD_MIN)), undefined);
});

test("required fields", () => {
  assert.equal(requiredError("", "Enter your name."), "Enter your name.");
  assert.equal(requiredError("Amina", "Enter your name."), undefined);
});

test("collect returns only the fields with an error, or nothing", () => {
  assert.equal(collect([["email", undefined]]), undefined);
  assert.deepEqual(collect([["email", "bad"], ["password", undefined], ["name", "missing"]]), {
    email: "bad",
    name: "missing",
  });
});

test("the API's technical wording becomes plain language", () => {
  assert.equal(
    friendlyFieldError("value is not a valid email address: An email address must have an @-sign."),
    "Enter a valid email address, like name@organization.com.",
  );
  assert.equal(friendlyFieldError("String should have at least 1 character"), "This field is required.");
  assert.equal(friendlyFieldError("String should have at least 10 characters"), "Use at least 10 characters.");
  assert.equal(friendlyFieldError("String should have at most 64 characters"), "Use at most 64 characters.");
  assert.equal(friendlyFieldError("Field required"), "This field is required.");
  // Anything else is kept, tidied into a sentence.
  assert.equal(friendlyFieldError("this password appeared in a data breach"), "This password appeared in a data breach.");
  assert.equal(friendlyFieldError("Already taken."), "Already taken.");
});
