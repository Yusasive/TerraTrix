"""Roles and what they may do (ARCHITECTURE §12.2). The one place the matrix lives.

Routes and services ask `has(role, Capability.X)` or use the scopes derived here, never
compare role names themselves. Row-Level Security isolates organizations from each other;
this module decides what a member may do inside their own.

Not yet enforced, because the features do not exist: batch upload, portfolio, policy
editing, webhooks, member management, audit export, compliance and organization
deletion. They are in the matrix now so each new route has a capability to require.

Open product question Q-T5: "own + team" for credit officers viewing reports. Until it
is answered a credit officer sees all of the organization's reports.
"""

from __future__ import annotations

from enum import StrEnum


class Capability(StrEnum):
    REPORTS_CREATE_LIVE = "reports.create_live"
    REPORTS_CREATE_TEST = "reports.create_test"
    REPORTS_VIEW = "reports.view"
    COORDINATES_VIEW = "coordinates.view"
    BATCH_UPLOAD = "batch.upload"
    PORTFOLIO_VIEW = "portfolio.view"
    POLICY_EDIT = "policy.edit"
    KEYS_MANAGE = "keys.manage"
    KEYS_MANAGE_TEST = "keys.manage_test"
    WEBHOOKS_MANAGE = "webhooks.manage"
    MEMBERS_MANAGE = "members.manage"
    USAGE_VIEW = "usage.view"
    AUDIT_EXPORT = "audit.export"
    COMPLIANCE_MANAGE = "compliance.manage"
    ORG_DELETE = "org.delete"


C = Capability
_EVERYTHING = frozenset(Capability)

ROLE_CAPABILITIES: dict[str, frozenset[Capability]] = {
    "owner": _EVERYTHING,
    "admin": _EVERYTHING - {C.ORG_DELETE},
    "risk_manager": frozenset(
        {
            C.REPORTS_CREATE_LIVE,
            C.REPORTS_CREATE_TEST,
            C.REPORTS_VIEW,
            C.COORDINATES_VIEW,
            C.BATCH_UPLOAD,
            C.PORTFOLIO_VIEW,
            C.POLICY_EDIT,
            C.USAGE_VIEW,
        }
    ),
    "credit_officer": frozenset(
        {C.REPORTS_CREATE_LIVE, C.REPORTS_CREATE_TEST, C.REPORTS_VIEW, C.BATCH_UPLOAD}
    ),
    # Test only by default: developers build against sandbox keys.
    "developer": frozenset(
        {
            C.REPORTS_CREATE_TEST,
            C.REPORTS_VIEW,
            C.BATCH_UPLOAD,
            C.KEYS_MANAGE_TEST,
            C.WEBHOOKS_MANAGE,
            C.USAGE_VIEW,
        }
    ),
    "viewer": frozenset({C.REPORTS_VIEW, C.PORTFOLIO_VIEW}),
}

ROLES = tuple(ROLE_CAPABILITIES)

# API key scopes <-> capabilities. A signed-in user always acts in live mode, so their
# `reports:write` scope needs the live capability; developers create test reports with
# the test keys they manage.
SCOPE_REQUIRES: dict[str, Capability] = {
    "reports:write": C.REPORTS_CREATE_LIVE,
    "reports:read": C.REPORTS_VIEW,
    "batch:write": C.BATCH_UPLOAD,
    "usage:read": C.USAGE_VIEW,
}


def has(role: str | None, capability: Capability) -> bool:
    return role is not None and capability in ROLE_CAPABILITIES.get(role, frozenset())


def scopes_for(role: str | None) -> frozenset[str]:
    """Scopes a signed-in user of this role has."""
    return frozenset(scope for scope, cap in SCOPE_REQUIRES.items() if has(role, cap))


def roles_with(capability: Capability) -> frozenset[str]:
    return frozenset(r for r, caps in ROLE_CAPABILITIES.items() if capability in caps)
