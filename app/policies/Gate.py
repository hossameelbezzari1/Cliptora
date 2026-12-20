"""Laravel-inspired Authorization Gate, Policies, Roles, and Permissions."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.exceptions.HttpExceptions import AuthorizationException


def user_roles(user: Any) -> set[str]:
    """Extract normalized role names from a user object (supports `role`, `roles`, `is_admin`)."""
    if user is None:
        return set()
    roles: set[str] = set()
    single = getattr(user, "role", None)
    if isinstance(single, str) and single.strip():
        roles.add(single.strip().lower())
    multi = getattr(user, "roles", None)
    if isinstance(multi, (list, tuple, set)):
        for r in multi:
            if isinstance(r, str) and r.strip():
                roles.add(r.strip().lower())
    if getattr(user, "is_admin", False):
        roles.add("admin")
    return roles


def user_permissions(user: Any) -> set[str]:
    """Extract normalized permission strings from a user object."""
    if user is None:
        return set()
    perms = getattr(user, "permissions", None)
    if isinstance(perms, (list, tuple, set)):
        return {str(p).strip().lower() for p in perms if str(p).strip()}
    return set()


def user_has_role(user: Any, *required_roles: str) -> bool:
    if user is None:
        return False
    roles = user_roles(user)
    if "admin" in roles or "superadmin" in roles:
        return True
    wanted = {r.strip().lower() for r in required_roles if r.strip()}
    return bool(roles & wanted)


def user_has_permission(user: Any, permission: str) -> bool:
    if user is None:
        return False
    roles = user_roles(user)
    if "admin" in roles or "superadmin" in roles:
        return True
    perms = user_permissions(user)
    target = permission.strip().lower()
    if "*" in perms or target in perms:
        return True
    # Wildcard namespace match e.g. "projects.*" matches "projects.edit"
    if "." in target:
        prefix = target.split(".", 1)[0] + ".*"
        if prefix in perms:
            return True
    return False


class Policy:
    """Base Laravel-inspired authorization policy."""

    def before(self, user: Any, ability: str) -> bool | None:
        if user_has_role(user, "admin"):
            return True
        return None


class OwnedResourcePolicy(Policy):
    """Default ownership policy for user-owned models (`owner_id` or `user_id`)."""

    owner_fields: tuple[str, ...] = ("owner_id", "user_id")

    def _owns(self, user: Any, resource: Any) -> bool:
        if user is None or resource is None:
            return False
        user_id = getattr(user, "id", None)
        if user_id is None:
            return False
        for field_name in self.owner_fields:
            if hasattr(resource, field_name):
                return getattr(resource, field_name) == user_id
        # Nested project relationship (e.g. MediaAsset -> project.owner_id)
        project = getattr(resource, "project", None)
        if project is not None and hasattr(project, "owner_id"):
            return getattr(project, "owner_id") == user_id
        return False

    def view_any(self, user: Any) -> bool:
        return user is not None

    def create(self, user: Any) -> bool:
        return user is not None

    def view(self, user: Any, resource: Any) -> bool:
        return self._owns(user, resource)

    def update(self, user: Any, resource: Any) -> bool:
        return self._owns(user, resource)

    def delete(self, user: Any, resource: Any) -> bool:
        return self._owns(user, resource)


class GateRegistry:
    """Centralized Laravel-style Gate for abilities and model policies."""

    def __init__(self) -> None:
        self._abilities: dict[str, Callable[..., bool]] = {}
        self._policies: dict[type, type[Policy] | Policy] = {}
        self._policy_names: dict[str, type[Policy] | Policy] = {}
        self._before_callbacks: list[Callable[..., bool | None]] = []
        self._after_callbacks: list[Callable[..., bool | None]] = []

    def define(self, ability: str, callback: Callable[..., bool]) -> None:
        self._abilities[ability] = callback

    def policy(self, model_cls: type, policy_cls: type[Policy] | Policy) -> None:
        self._policies[model_cls] = policy_cls
        self._policy_names[model_cls.__name__.lower()] = policy_cls

    def before(self, callback: Callable[..., bool | None]) -> None:
        self._before_callbacks.append(callback)

    def after(self, callback: Callable[..., bool | None]) -> None:
        self._after_callbacks.append(callback)

    def get_policy_for(self, target: Any) -> Policy | None:
        if target is None:
            return None
        if isinstance(target, str):
            raw = self._policy_names.get(target.strip().lower())
            return raw() if isinstance(raw, type) else raw
        cls = target if isinstance(target, type) else type(target)
        for base in cls.__mro__:
            if base in self._policies:
                raw = self._policies[base]
                return raw() if isinstance(raw, type) else raw
        return None

    def allows(self, user: Any, ability: str, *args: Any) -> bool:
        # 1. Global before hooks
        for hook in self._before_callbacks:
            decision = hook(user, ability, *args)
            if decision is not None:
                return bool(decision)

        # 2. Policy lookup when first argument is a model instance, model class, or model name
        result: bool | None = None
        if args:
            target = args[0]
            policy = self.get_policy_for(target)
            if policy is not None:
                before_res = policy.before(user, ability)
                if before_res is not None:
                    result = bool(before_res)
                else:
                    method_name = ability.replace("-", "_")
                    method = getattr(policy, method_name, None)
                    if callable(method):
                        if isinstance(target, (type, str)):
                            result = bool(method(user, *args[1:]))
                        else:
                            result = bool(method(user, *args))

        # 3. Direct Gate ability
        if result is None and ability in self._abilities:
            result = bool(self._abilities[ability](user, *args))

        # 4. Fallback to user permission check
        if result is None and not args:
            result = user_has_permission(user, ability)

        final = bool(result)

        # 5. Global after hooks
        for hook in self._after_callbacks:
            override = hook(user, ability, final, *args)
            if override is not None:
                return bool(override)

        return final

    def denies(self, user: Any, ability: str, *args: Any) -> bool:
        return not self.allows(user, ability, *args)

    def authorize(self, user: Any, ability: str, *args: Any, message: str | None = None) -> None:
        if self.denies(user, ability, *args):
            raise AuthorizationException(
                message or "This action is unauthorized.",
                ability=ability,
            )

    def for_user(self, user: Any) -> UserGate:
        return UserGate(self, user)

    def reset(self) -> None:
        self._abilities.clear()
        self._policies.clear()
        self._policy_names.clear()
        self._before_callbacks.clear()
        self._after_callbacks.clear()


class UserGate:
    """User-bound convenience wrapper returned by `Gate.for_user(user)`."""

    def __init__(self, gate: GateRegistry, user: Any) -> None:
        self._gate = gate
        self._user = user

    def allows(self, ability: str, *args: Any) -> bool:
        return self._gate.allows(self._user, ability, *args)

    def denies(self, ability: str, *args: Any) -> bool:
        return self._gate.denies(self._user, ability, *args)

    def authorize(self, ability: str, *args: Any, message: str | None = None) -> None:
        self._gate.authorize(self._user, ability, *args, message=message)


Gate = GateRegistry()

__all__ = [
    "Gate",
    "GateRegistry",
    "OwnedResourcePolicy",
    "Policy",
    "UserGate",
    "user_has_permission",
    "user_has_role",
    "user_permissions",
    "user_roles",
]
