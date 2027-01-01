"""Storage is selected once by the dedicated launcher, never by a browser request."""
local = None


def provider():
    if local is not None:
        return local
    import frappe
    return frappe
