import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

import { useCurrentUser } from "../auth";
import { VERSION } from "../version";

const LINKS = [
  { to: "/about", label: "About" },
  { to: "/map", label: "Map" },
];

export default function NavBar() {
  // Which of the two dropdowns is open, if either.
  const [open, setOpen] = useState<"account" | "menu" | null>(null);
  const buttonsRef = useRef<HTMLDivElement>(null);
  const location = useLocation();
  const { me, signIn } = useCurrentUser();

  // The Layers link only appears for signed-in admins. This is for convenience only:
  // the API checks admin rights itself on every admin request.
  const links = me?.role === "admin" ? [...LINKS, { to: "/layers", label: "Layers" }] : LINKS;

  // Close after navigating.
  useEffect(() => setOpen(null), [location.pathname]);

  // Close on outside click or Escape.
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!buttonsRef.current?.contains(event.target as Node)) setOpen(null);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(null);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <header className="navbar">
      <Link to="/map" className="navbar-brand">
        HealthGPS <span className="navbar-version">({VERSION})</span>
      </Link>
      <div className="navbar-buttons" ref={buttonsRef}>
        {/* The account icon. Logged in, it goes to the account page. Logged out, it
            opens a dropdown that offers to log in. */}
        {me ? (
          <Link
            to="/account"
            className="navbar-toggle"
            aria-label={`Account (${me.username})`}
            title={`Account (${me.username})`}
          >
            <i className="bi bi-person-fill" aria-hidden="true" />
          </Link>
        ) : (
          <div className="navbar-menu">
            <button
              type="button"
              className="navbar-toggle"
              aria-label="Account"
              title="Account"
              aria-haspopup="true"
              aria-expanded={open === "account"}
              aria-controls="navbar-account"
              onClick={() => setOpen(open === "account" ? null : "account")}
            >
              <i className="bi bi-person" aria-hidden="true" />
            </button>
            {open === "account" && (
              <div id="navbar-account" className="navbar-dropdown">
                <button
                  type="button"
                  className="navbar-link"
                  onClick={() => {
                    setOpen(null);
                    void signIn();
                  }}
                >
                  Log in
                </button>
              </div>
            )}
          </div>
        )}

        <div className="navbar-menu">
          <button
            type="button"
            className="navbar-toggle"
            aria-label="Menu"
            aria-haspopup="true"
            aria-expanded={open === "menu"}
            aria-controls="navbar-dropdown"
            onClick={() => setOpen(open === "menu" ? null : "menu")}
          >
            {/* The hamburger menu icon */}
            <i className="bi bi-list" aria-hidden="true" />
          </button>
          {open === "menu" && (
            <nav id="navbar-dropdown" className="navbar-dropdown" aria-label="Main">
              {links.map((link) => (
                <NavLink key={link.to} to={link.to} className="navbar-link">
                  {link.label}
                </NavLink>
              ))}
            </nav>
          )}
        </div>
      </div>
    </header>
  );
}
