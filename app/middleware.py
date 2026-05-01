"""
Multi-Tenant Middleware
=======================
Supports TWO routing modes — both work simultaneously:

  Path-prefix (local dev, always works)
  ────────────────────────────────────────────────────────────
  http://127.0.0.1:5000/abc/        → ABC tenant portal
  http://127.0.0.1:5000/            → Master admin

  Subdomain (production / custom domain)
  ────────────────────────────────────────────────────────────
  http://abc.shiphawkr.com:5000/    → ABC tenant portal
  http://shiphawkr.com:5000/        → Master admin

For subdomain mode the SubdomainRewriteMiddleware (applied in create_app)
transparently rewrites the incoming path BEFORE Flask route matching:
  abc.shiphawkr.com/wallet/  →  internal path /abc/wallet/
This means all existing /<slug>/ routes and templates keep working unchanged.
"""

from flask import g, request


# ── WSGI-level subdomain rewrite middleware ───────────────────────────────────

class SubdomainRewriteMiddleware:
    """
    WSGI wrapper — rewrites subdomain-based requests to path-prefix format
    so Flask's existing /<slug>/ routes match without any route changes.

    Flow:
        abc.shiphawkr.com/wallet/    →  PATH_INFO = /abc/wallet/
        abc.shiphawkr.com/abc/wallet →  PATH_INFO unchanged (already prefixed)
        shiphawkr.com/login/         →  PATH_INFO unchanged (master domain)
        127.0.0.1:5000/abc/wallet/   →  PATH_INFO unchanged (path-prefix mode)
    """

    def __init__(self, wsgi_app, base_domain: str):
        self.wsgi_app = wsgi_app
        self.base_domain = base_domain.lower()

    def __call__(self, environ, start_response):
        host = environ.get("HTTP_HOST", "").lower()
        # Strip port number if present
        hostname = host.split(":")[0]

        suffix = "." + self.base_domain
        if hostname.endswith(suffix):
            subdomain = hostname[: -len(suffix)]
            # Only act on a single-level subdomain (e.g. "abc", not "deep.abc")
            if subdomain and "." not in subdomain:
                path = environ.get("PATH_INFO", "/") or "/"
                # Rewrite only if the slug is not already in the path
                if not path.startswith(f"/{subdomain}/") and path != f"/{subdomain}":
                    environ["PATH_INFO"] = f"/{subdomain}{path}"

        return self.wsgi_app(environ, start_response)


# ── Flask before_request: set g.tenant from path prefix ──────────────────────

def detect_tenant():
    """
    before_request hook — sets g.tenant, g.tenant_prefix, g.tenant_subdomain.

    After the WSGI rewrite above, the path prefix always carries the slug,
    so this function only needs to inspect the first path segment.
    Works for both path-prefix mode and subdomain mode.
    """
    from app.models import Tenant
    from app import db

    # Strip leading slash and get first path segment
    path = request.path.lstrip("/")
    first_segment = path.split("/")[0] if path else ""

    # Only look up non-empty, plausible-slug-length segments
    if first_segment and len(first_segment) <= 50:
        tenant = (
            db.session.query(Tenant)
            .filter_by(subdomain=first_segment, is_active=True)
            .first()
        )
        if tenant:
            g.tenant = tenant
            g.tenant_prefix = f"/{first_segment}"
            g.tenant_subdomain = first_segment
            return

    # Master account or any non-tenant route
    g.tenant = None
    g.tenant_prefix = ""
    g.tenant_subdomain = None
