import type { AuthError } from "@supabase/supabase-js";

import { clearSyncedInterviews } from "./interview";
import { clearSyncedOpt } from "./optStorage";
import { clearResumeText } from "./storage";
import { supabase } from "./supabase";

export const MIN_PASSWORD = 8;

/** Supabase's error in plain words. */
export function authMessage(error: AuthError): string {
  switch (error.code) {
    case "invalid_credentials":
      return "Wrong email or password. Never set a password? Use “Forgot or never set a password?” below.";
    case "weak_password":
      return `Please choose a stronger password. ${error.message}`;
    case "same_password":
      return "That's already your password. Choose a different one, or skip this step.";
    case "user_already_exists":
    case "email_exists":
      return "You already have an account. Log in instead.";
    case "otp_disabled":
    case "signup_disabled":
    case "user_not_found":
      return "We couldn't find an account with this email. Create one first.";
    case "over_email_send_rate_limit":
      return "Please wait a minute before asking for another code.";
    default:
      return error.message;
  }
}

export async function logout() {
  await supabase?.auth.signOut();
  clearResumeText();
  clearSyncedOpt();
  clearSyncedInterviews();
  // Full page load, not router.push: it also drops match results that Next.js keeps in memory,
  // so the next person on this browser never sees them.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/login");
}
