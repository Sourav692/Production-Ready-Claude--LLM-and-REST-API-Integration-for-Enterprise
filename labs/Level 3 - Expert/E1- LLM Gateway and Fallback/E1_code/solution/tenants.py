"""Who our customers are, and what they have agreed to. It is code that people review, and never part of a request.

Until module E3, one program works for one shop. The setting TENANT says for which one."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Tenant:
    name: str
    approved: frozenset[str]  # the companies and machines that may see this tenant's data. It is in the contract
    dollars_a_day: float


TENANTS = {tenant.name: tenant for tenant in (
    Tenant("demo_shop", frozenset({"claude"}), 5.00),
    Tenant("second_shop", frozenset({"claude", "ollama"}), 5.00),
)}


def current() -> Tenant:
    """An unknown name stops the program at the start. There is no default policy."""
    return TENANTS[os.getenv("TENANT", "demo_shop")]
