# Security policy

## Reporting a vulnerability

Please open an issue at https://github.com/ShriyaP1966/Vayuwise/issues with the title prefix
`[security]`. Describe what you found and how to reproduce it, but leave out working exploit
details or anything sensitive; we will follow up in the issue. Please do not test against the
live site in ways that degrade it for others (load tests, scanning at volume).

## Supported versions

Only the latest commit on `main`, which is what https://vayuwise.onrender.com runs.

## What the app does to stay safe

- **No accounts, no personal data, no tracking.** Readings a visitor types are used for that one
  request and never stored. The app has no secrets: it calls only public, keyless APIs.
- **Strict headers on every response:** Content Security Policy with `'self'` only (no inline
  script or style), HSTS, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
  `Permissions-Policy` denying geolocation, camera, microphone and payment,
  `Cross-Origin-Opener-Policy`, and frame protection (`frame-ancestors 'none'`,
  `X-Frame-Options: DENY`).
- **Validated input:** every API field is typed and bounded with Pydantic (cities from a fixed
  list, AQI 1-500 as a number only, times as `HH:MM`, at most 6 activities, weather arrays of
  24-168 values within physical ranges). Invalid input gets a short 422 that never echoes the
  submitted value. Request bodies over 512 KB are refused (413).
- **Rate limiting** on every data endpoint (slowapi), and fixed upstream hosts only (Open-Meteo,
  CPCB), so the server cannot be used to fetch arbitrary URLs.
- **Errors never expose internals:** unexpected failures return a generic 500 message; details go
  only to the server log.
- **Cross-origin access is off by default:** no CORS headers unless an operator sets
  `VAYUWISE_CORS_ORIGINS`.
- **Supply chain:** dependencies are pinned in `requirements.txt` and checked with `pip-audit` in
  CI; the container runs as a non-root user.

These behaviours are tested in [tests/api/test_security.py](tests/api/test_security.py) and, for
the live site's headers, in [tests/e2e/test_site.py](tests/e2e/test_site.py).
