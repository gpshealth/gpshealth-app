import type { Me } from "../api";
import { useCurrentUser } from "../auth";

// What each role may do, as listed on the page.
const CAN_DO: Record<Me["role"], string[]> = {
  admin: ["Can manage layers", "Can see and download private layers"],
  researcher: ["Can see and download private layers"],
};

/** Who is signed in, and their role. Signed out, it offers to log in. The sign-in
 * provider also sends the browser back here after logging in or out. */
export default function AccountPage() {
  const { me, token, loading, signingIn, signIn, signOut } = useCurrentUser();

  if (signingIn) {
    return (
      <div className="page page-narrow">
        <h1>Account</h1>
        <p className="lead">Finish logging in using the popup window.</p>
      </div>
    );
  }

  if (loading || (token && !me)) {
    return (
      <div className="page page-narrow">
        <h1>Account</h1>
        <p className="lead">Checking sign-in…</p>
      </div>
    );
  }

  if (me) {
    return (
      <div className="page page-narrow">
        <h1>Account</h1>
        <dl className="account-details">
          <dt>Username</dt>
          <dd>{me.username}</dd>
          {me.name && (
            <>
              <dt>Name</dt>
              <dd>{me.name}</dd>
            </>
          )}
          <dt>Role</dt>
          <dd>{me.role}</dd>
        </dl>
        <p className="account-permissions">Permissions:</p>
        <ul>
          {CAN_DO[me.role].map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <button type="button" className="button" onClick={signOut}>
          Log out
        </button>
      </div>
    );
  }

  return (
    <div className="page page-narrow">
      <h1>Account</h1>
      <p className="lead">You are not logged in. Researchers and administrators log in here.</p>
      <button type="button" className="button button-primary" onClick={signIn}>
        Log in
      </button>
      <p className="note">The map and its public layers are available without an account.</p>
    </div>
  );
}
