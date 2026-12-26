import { describe, expect, it, vi } from "vitest";
import { authErrorCode, friendlyAuthError } from "./auth";

describe("friendlyAuthError", () => {
  it("shows a helpful message for invalid credentials", () => {
    expect(friendlyAuthError({ code: "auth/invalid-credential" })).toBe(
      "Wrong email or password.",
    );
  });

  it("explains when an email is already registered", () => {
    expect(friendlyAuthError({ code: "auth/email-already-in-use" })).toBe(
      "This email is already registered — try signing in.",
    );
  });

  it("explains weak passwords", () => {
    expect(friendlyAuthError({ code: "auth/weak-password" })).toBe(
      "Password must be at least 6 characters.",
    );
  });

  it("explains invalid email addresses", () => {
    expect(friendlyAuthError({ code: "auth/invalid-email" })).toBe(
      "That email address doesn't look right.",
    );
  });

  it("shows a helpful message when the sign-in popup is closed", () => {
    expect(friendlyAuthError({ code: "auth/popup-closed-by-user" })).toBe(
      "Sign-in popup was closed before finishing.",
    );
  });

  it("explains when the sign-in popup is blocked", () => {
    expect(friendlyAuthError({ code: "auth/popup-blocked" })).toBe(
      "Popup blocked — allow popups for this site and retry.",
    );
  });

  it("explains when a sign-in method is not enabled in Firebase", () => {
    expect(friendlyAuthError({ code: "auth/operation-not-allowed" })).toBe(
      "This sign-in method isn't enabled yet in the Firebase project.",
    );
  });

  it("gives a helpful message for network failures", () => {
    expect(friendlyAuthError({ code: "auth/network-request-failed" })).toBe(
      "Network error — check your connection and retry.",
    );
  });

  it("does not mention preview mode when Firebase is not configured", () => {
    expect(friendlyAuthError({ code: "firebase-not-configured" })).toBe(
      "Firebase isn't configured yet — sign-in is unavailable.",
    );
  });

  it("explains when too many reset or sign-in attempts are made", () => {
    expect(friendlyAuthError({ code: "auth/too-many-requests" })).toBe(
      "Too many attempts — wait a minute and try again.",
    );
  });

  it("asks for an email when it is missing", () => {
    expect(friendlyAuthError({ code: "auth/missing-email" })).toBe(
      "Enter an email address.",
    );
  });

  it("does not expose unexpected technical error details", () => {
    expect(
      friendlyAuthError(new Error("Internal server error: sensitive diagnostic details")),
    ).toBe("Sign-in failed — please try again.");
  });

  it("handles unknown errors safely", () => {
    expect(friendlyAuthError(null)).toBe("Sign-in failed — please try again.");
  });
});

describe("authErrorCode", () => {
  it("extracts Firebase error codes", () => {
    expect(authErrorCode({ code: "auth/user-not-found" })).toBe(
      "auth/user-not-found",
    );
  });

  it("returns an empty string for errors without a code", () => {
    expect(authErrorCode(new Error("boom"))).toBe("");
    expect(authErrorCode(null)).toBe("");
  });
});

describe("resetPassword", () => {
  it("sends a password reset email through the Firebase API", async () => {
    const sendPasswordResetEmail = vi.fn().mockResolvedValue(undefined);
    vi.resetModules();
    vi.doMock("@/lib/firebase", () => ({
      firebaseEnabled: true,
      getFirebaseApi: () => Promise.resolve({ auth: {}, sendPasswordResetEmail }),
    }));

    const { resetPassword: reset } = await import("./auth");
    await reset("user@example.com");

    expect(sendPasswordResetEmail).toHaveBeenCalledWith({}, "user@example.com");
    vi.doUnmock("@/lib/firebase");
  });

  it("fails when Firebase is not configured", async () => {
    vi.resetModules();
    vi.doMock("@/lib/firebase", () => ({
      firebaseEnabled: false,
      getFirebaseApi: () => null,
    }));

    const { resetPassword: reset } = await import("./auth");
    await expect(reset("user@example.com")).rejects.toThrow(
      "firebase-not-configured",
    );
    vi.doUnmock("@/lib/firebase");
  });
});
