// Sign-in, using the standard OpenID Connect flow. The provider is whatever
// VITE_OIDC_AUTHORITY points at (the local Keycloak by default), so switching provider is a
// settings change, not a code change.

import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { AuthProvider, useAuth } from "react-oidc-context";

import { HttpError, type Me, endSession, fetchMe, startSession } from "./api";

const oidcConfig = {
  authority: import.meta.env.VITE_OIDC_AUTHORITY ?? "https://localhost/auth/realms/healthgps",
  client_id: import.meta.env.VITE_OIDC_CLIENT_ID ?? "healthgps-ui",
  // Where the provider sends the browser back to after sign-in and sign-out.
  redirect_uri: `${window.location.origin}/account`,
  post_logout_redirect_uri: `${window.location.origin}/account`,
  scope: "openid profile email",
  // After sign-in the provider adds ?code=...&state=... to the address; tidy it away.
  // (With popup sign-in this runs inside the popup, just before it closes.)
  onSigninCallback: () => window.history.replaceState({}, document.title, "/account"),
};

export function SignInProvider({ children }: { children: ReactNode }) {
  return (
    <AuthProvider {...oidcConfig}>
      <SessionCookie />
      {children}
    </AuthProvider>
  );
}

/** Where to go once the session cookie is set: a path on this site, from `?next=`. The
 * proxy sends a browser that is not signed in from an admin console to /account?next=... */
function nextPath(): string | null {
  const next = new URLSearchParams(window.location.search).get("next");
  // Only a path here ("/..."), never another site ("//other.example" or "https://...").
  return next?.startsWith("/") && !next.startsWith("//") ? next : null;
}

/**
 * Keeps the API's session cookie in step with the sign-in token, so the proxy can let an
 * admin through to GeoServer's and Keycloak's consoles, which the browser opens itself.
 * Runs once for the whole app, on sign-in and on each token renewal.
 */
function SessionCookie() {
  const auth = useAuth();
  const token = auth.user && !auth.user.expired ? auth.user.access_token : null;

  useEffect(() => {
    if (!token) return;
    startSession(token)
      .then(() => {
        // Sent here from a console: go back to it, now that the cookie is set.
        const next = nextPath();
        if (next) window.location.assign(next);
      })
      // Without the cookie only the consoles are locked; the app itself still works.
      .catch((cause: Error) => console.error("Could not start the session cookie:", cause));
  }, [token]);

  return null;
}

/**
 * The signed-in user as the API sees them (username and role).
 * `me` is null when nobody is signed in. `token` goes on API calls that need sign-in.
 */
export function useCurrentUser() {
  const auth = useAuth();
  // A token past its expiry counts as signed out.
  const token = auth.user && !auth.user.expired ? auth.user.access_token : null;
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    if (!token) {
      setMe(null);
      // Forget a stored sign-in that has expired, so the page offers to sign in again.
      if (auth.user) void auth.removeUser();
      return;
    }
    const controller = new AbortController();
    fetchMe(token, controller.signal)
      .then(setMe)
      .catch((cause: Error) => {
        if (cause.name === "AbortError") return;
        setMe(null);
        // The API no longer accepts this token: forget it rather than keep sending it.
        if (cause instanceof HttpError && cause.status === 401) void auth.removeUser();
      });
    return () => controller.abort();
  }, [token]);

  return {
    me,
    token,
    loading: auth.isLoading,
    // True while the sign-in popup is open.
    signingIn: auth.activeNavigator === "signinPopup",
    // Sign-in opens the provider's page in a small popup, so the current page stays put.
    // If the browser blocks the popup, fall back to leaving the page and coming back.
    signIn: () =>
      auth
        .signinPopup({
          popupWindowFeatures: { width: 480, height: 680 },
          // Stop waiting if the user closes the popup without signing in.
          popupAbortOnClose: true,
        })
        .catch((cause: Error) => {
          // The user closing the popup themselves is not a failure.
          if (/closed/i.test(cause.message)) return;
          if (/popup/i.test(cause.message)) return auth.signinRedirect();
          // Anything else: say why, rather than leave a popup that just vanished.
          console.error("Log in failed:", cause);
          window.alert(`Could not log in: ${cause.message}`);
        }),
    // Remove the console cookie first; the provider's sign-out then leaves the page.
    signOut: () => endSession().finally(() => auth.signoutRedirect()),
  };
}
