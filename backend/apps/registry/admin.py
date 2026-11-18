"""
Citizen data is intentionally NOT registered in the Django admin console.

The console bypasses the scope-based access policy and data-access logging,
so personal data is reachable only through the scoped, logged API.
"""
