"""Who our customers are, and what they have agreed to. It is code that people review, and never part of a request.

app.py finds the shop by the key or the signature of a request, worker.py by the queue that a job is in. Only programs that
a colleague starts by hand use the setting TENANT."""
import os
from dataclasses import dataclass
from pathlib import Path

# [tenant]
FIRST = "demo_shop"  # was here before all others, so its settings and files have no name in front

# For these models, Anthropic keeps prompts and answers for 30 days. Checked on 29 December 2026
KEPT_30_DAYS = {"claude-opus-5-6", "claude-fable-5-2", "claude-fable-5-1", "claude-fable-5",
                "claude-mythos-5-2", "claude-mythos-5-1", "claude-mythos-5"}


@dataclass(frozen=True)
class Tenant:
    name: str
    approved: frozenset[str]  # the companies and machines that may see this tenant's data. It is in the contract
    dollars_a_day: float
    geo: str = "global"  # where Claude may work on the data: "global" or "us". There is no other choice today
    zero_retention: bool = False  # the contract says that the provider keeps nothing
    own_systems: bool = False  # our logins for Salesforce, Jira, SAP, the warehouse and the bank belong to this shop

    def refuses(self, model: str) -> str | None:
        """Why this shop does not allow the model, or None."""
        if ("ollama" if model.startswith("ollama/") else "claude") not in self.approved:
            return "not approved"
        # TODO step 5: a shop with zero_retention does not allow a model in KEPT_30_DAYS. Reason: "keeps data for 30 days"
        return None



TENANTS = {tenant.name: tenant for tenant in (
    Tenant(FIRST, frozenset({"claude"}), 5.00, own_systems=True),
    Tenant("second_shop", frozenset({"claude", "ollama"}), 5.00, geo="us", zero_retention=True),
)}
# [/tenant]


def current() -> Tenant:
    """For a program that a colleague starts. An unknown name stops it. Never use this to serve a request."""
    return TENANTS[os.getenv("TENANT", FIRST)]


# [setting]
def setting(tenant: str, name: str, default: str | None = None) -> str:
    """second_shop reads SECOND_SHOP_ORDERS_CLIENT_ID. If it is missing, we stop. We never take the one of another shop."""
    full = name if tenant == FIRST else f"{tenant.upper()}_{name}"
    value = os.getenv(full, default)
    if value is None:
        raise KeyError(full)
    return value


def served(name: str) -> dict[str, str]:
    """All shops with this setting, and its value. A shop without it is not served. The first shop needs it."""
    found = {tenant: value for tenant in TENANTS if (value := setting(tenant, name, None if tenant == FIRST else ""))}
    parts = [part for value in found.values() for part in value.split(",") if part]
    if len(set(parts)) < len(parts):
        raise ValueError(f"The same {name} is there twice, so it does not say which shop it is")
    return found


def file_of(base: str, tenant: str) -> str:
    """jobs.db for the first shop, jobs.second_shop.db for the second. The name comes from TENANTS, never from outside."""
    return base  # TODO step 3: a file for each shop. Take the name from TENANTS, so that an unknown shop is a KeyError
# [/setting]
