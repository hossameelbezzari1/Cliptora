"""Default application resource policies registered on the centralized Gate."""

from __future__ import annotations

from app.models import (
    AutomationCommand,
    BrowserConnection,
    Credential,
    MediaAsset,
    Project,
    TelegramBotProfile,
    UserLibraryItem,
    WorkflowDefinition,
    WorkflowRun,
)
from app.policies.Gate import Gate, OwnedResourcePolicy


class ProjectPolicy(OwnedResourcePolicy):
    owner_fields = ("owner_id",)


class MediaPolicy(OwnedResourcePolicy):
    owner_fields = ("owner_id", "user_id")


class CredentialPolicy(OwnedResourcePolicy):
    owner_fields = ("user_id",)


class WorkflowDefinitionPolicy(OwnedResourcePolicy):
    owner_fields = ("user_id", "owner_id")


class WorkflowRunPolicy(OwnedResourcePolicy):
    owner_fields = ("user_id", "owner_id")


class LibraryItemPolicy(OwnedResourcePolicy):
    owner_fields = ("user_id",)


class CommandPolicy(OwnedResourcePolicy):
    owner_fields = ("user_id",)


class BrowserConnectionPolicy(OwnedResourcePolicy):
    owner_fields = ("user_id",)


class TelegramBotPolicy(OwnedResourcePolicy):
    owner_fields = ("user_id",)


def register_default_policies() -> None:
    """Register canonical model policies on the shared Gate."""
    Gate.policy(Project, ProjectPolicy)
    Gate.policy(MediaAsset, MediaPolicy)
    Gate.policy(Credential, CredentialPolicy)
    Gate.policy(WorkflowDefinition, WorkflowDefinitionPolicy)
    Gate.policy(WorkflowRun, WorkflowRunPolicy)
    Gate.policy(UserLibraryItem, LibraryItemPolicy)
    Gate.policy(AutomationCommand, CommandPolicy)
    Gate.policy(BrowserConnection, BrowserConnectionPolicy)
    Gate.policy(TelegramBotProfile, TelegramBotPolicy)


__all__ = [
    "BrowserConnectionPolicy",
    "CommandPolicy",
    "CredentialPolicy",
    "LibraryItemPolicy",
    "MediaPolicy",
    "ProjectPolicy",
    "TelegramBotPolicy",
    "WorkflowDefinitionPolicy",
    "WorkflowRunPolicy",
    "register_default_policies",
]
