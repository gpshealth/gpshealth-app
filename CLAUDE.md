# HealthGPS: instructions for Claude

This file says how to work in this repository. The project's own documentation is the
source of truth; it is not repeated here.

- @CONTRIBUTING.md has the commands, the rules and how to check a change. Its rules are
  binding.
- [ARCHITECTURE.md](ARCHITECTURE.md) explains how the parts fit together and why. Read it
  before any change that crosses services, touches the `managed_layers` table or data
  tables, or touches sign-in and access.
- [README.md](README.md) covers running and using the app.

## What Claude is used for here

Work in this repository is limited to these six things:

- **Seed coding:** a first, plain working version of a new part, when the developer asks for
  one, for people to take over and develop. Keep it small and stop there; do not go on to
  extend it unasked.
- **Refactoring:** reorganising, renaming and simplifying existing code without changing
  what it does.
- **Documentation:** README.md, ARCHITECTURE.md, CONTRIBUTING.md, docstrings and comments.
- **Design and architecture ideation:** discussing options and trade-offs, and proposing
  designs. This is conversation; it does not include building the design.
- **Code publication and management:** commits, branches, pull requests, version bumps,
  dependency and lockfile upkeep, lint and formatting.
- **Local server management:** starting, stopping, rebuilding and inspecting the local
  stack through the Makefile, and checking that it works.

Anything else is out of scope unless the user asks for it directly in the conversation.
In particular, do not add features or change behaviour on your own initiative, and do not
widen a refactoring or a seed into one. If a task would need that, stop and say so.

## How to work here

- **Keep it plain.** This is boilerplate. Do not add abstractions, schemas, services or
  files for needs that do not exist yet; propose them in conversation first.
- **Run everything through Docker and the Makefile.** There is no host Python
  environment; never `pip install` on the host. Use `make up`, not a bare
  `docker compose up --build`.
- **Check a change before reporting it done,** using "Checking a change" in
  CONTRIBUTING.md. Say what was checked and what was not. A passing typecheck does not
  show that a page works.
- **Clean up test data.** Temporary layers, tables, GeoServer layers and files made while
  checking are removed before finishing.
- **Keep the documentation in step.** A change in behaviour updates README.md,
  ARCHITECTURE.md or CONTRIBUTING.md in the same change. New rules go in CONTRIBUTING.md,
  not here.
- **Ask before** adding a service, adding an outside account or dependency on one,
  editing an applied migration, or deleting data the user did not name.
