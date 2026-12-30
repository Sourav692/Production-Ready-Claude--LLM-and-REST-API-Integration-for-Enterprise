"""Why did the cache miss? Compares fingerprints of two requests. They hold no text, so you may log them."""


# TODO challenge: one (name, hash) for each part of the request, in the order of the cache.
def fingerprint(body: dict) -> list[tuple[str, str]]:
    """Names: model, tools.0, tools.1, ..., system, settings, messages.0, messages.1, ..."""
    return []


def first_change(before: list[tuple[str, str]], after: list[tuple[str, str]]) -> str | None:
    """The name of the first part that is different, or None. New messages at the end are not a change."""
    return None
