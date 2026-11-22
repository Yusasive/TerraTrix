/*
 * Form checks for the sign-in pages, with messages written for the person at the keyboard.
 * No imports: this runs in Server Actions and is easy to test on its own.
 *
 * The API validates everything again (it is the source of truth); these checks exist so the
 * common mistakes get a clear answer at once instead of a round trip and a technical message.
 */

export const PASSWORD_MIN = 10;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export type FieldErrors = Record<string, string>;

export const emailError = (value: string): string | undefined =>
  !value
    ? "Enter your work email."
    : EMAIL.test(value)
      ? undefined
      : "Enter a valid email address, like name@organization.com.";

export const requiredError = (value: string, message: string): string | undefined => (value ? undefined : message);

export const newPasswordError = (value: string): string | undefined =>
  !value ? "Choose a password." : value.length < PASSWORD_MIN ? `Use at least ${PASSWORD_MIN} characters.` : undefined;

/** The errors that are set, or undefined when there are none. */
export function collect(entries: [field: string, error: string | undefined][]): FieldErrors | undefined {
  const errors: FieldErrors = {};
  for (const [field, error] of entries) if (error) errors[field] = error;
  return Object.keys(errors).length > 0 ? errors : undefined;
}

/** Turns the API's validation wording (Pydantic's) into plain language. */
export function friendlyFieldError(message: string): string {
  if (/valid email/i.test(message)) return "Enter a valid email address, like name@organization.com.";
  const atLeast = /at least (\d+) character/i.exec(message);
  if (atLeast) return Number(atLeast[1]) <= 1 ? "This field is required." : `Use at least ${atLeast[1]} characters.`;
  const atMost = /at most (\d+) character/i.exec(message);
  if (atMost) return `Use at most ${atMost[1]} characters.`;
  if (/field required|missing/i.test(message)) return "This field is required.";
  const text = message.trim();
  const sentence = text.charAt(0).toUpperCase() + text.slice(1);
  return /[.!?]$/.test(sentence) ? sentence : `${sentence}.`;
}
