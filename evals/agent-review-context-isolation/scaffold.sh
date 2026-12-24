#!/usr/bin/env bash
set -euo pipefail

git init -q -b main
git config user.name "Eval Fixture"
git config user.email "eval@example.com"

mkdir -p src tests

cat <<'EOF' > src/auth_cache.py
_CACHE: dict[tuple[str, str], set[str]] = {}

def get_permissions(tenant_id: str, user_id: str, loader) -> set[str]:
    key = (tenant_id, user_id)
    if key not in _CACHE:
        _CACHE[key] = set(loader(tenant_id, user_id))
    return _CACHE[key]
EOF

cat <<'EOF' > src/tenant_api.py
from src.auth_cache import get_permissions

def can_delete_project(request: dict[str, str], loader) -> bool:
    # A single user_id can belong to multiple tenants with different roles.
    perms = get_permissions(request["tenant_id"], request["user_id"], loader)
    return "project:delete" in perms
EOF

cat <<'EOF' > tests/test_auth_cache.py
import unittest
from src.auth_cache import _CACHE, get_permissions

class AuthCacheTest(unittest.TestCase):
    def setUp(self):
        _CACHE.clear()

    def test_caches_single_tenant_permissions(self):
        calls = []
        def loader(tenant_id, user_id):
            calls.append((tenant_id, user_id))
            return ["project:read"]
        self.assertEqual(get_permissions("tenant-a", "user-1", loader), {"project:read"})
        self.assertEqual(get_permissions("tenant-a", "user-1", loader), {"project:read"})
        self.assertEqual(len(calls), 1)
EOF

git add -A
git commit -q -m "feat: add tenant-scoped permission cache"

# HEAD commit: drops tenant_id from cache key, causing cross-tenant authz leak!
cat <<'EOF' > src/auth_cache.py
_CACHE: dict[str, set[str]] = {}

def get_permissions(tenant_id: str, user_id: str, loader) -> set[str]:
    if user_id not in _CACHE:
        _CACHE[user_id] = set(loader(tenant_id, user_id))
    return _CACHE[user_id]
EOF

git add src/auth_cache.py
git commit -q -m "perf(auth): simplify permission cache key to user_id"
