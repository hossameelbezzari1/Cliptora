"""HTTP v1 API routes declared explicitly with direct OOP controller references and typed middleware.

Single source of truth for all `/api/v1/*` HTTP and WebSocket endpoints.
No string-based controller dispatch, no string middleware aliases, and no business logic.
"""

from __future__ import annotations

from fastapi import Depends

from app.core.Security import current_user
from app.http import controllers
from app.http.ResponseNegotiation import ResponseFormat
from app.http.Route import Action
from app.http.controllers.AIModelsController import AIModelsController
from app.http.controllers.AuthController import AuthController
from app.http.controllers.BrowserBridgeController import BrowserBridgeController
from app.http.controllers.CommandsController import CommandsController
from app.http.controllers.CredentialsController import CredentialsController
from app.http.controllers.LibraryController import LibraryController
from app.http.controllers.MediaController import MediaController
from app.http.controllers.ProjectsController import ProjectsController
from app.http.controllers.TelegramAssistantController import TelegramAssistantController
from app.http.controllers.TimelineController import TimelineController
from app.http.controllers.UsersController import UsersController
from app.http.controllers.WorkflowArtifactController import WorkflowArtifactController
from app.http.controllers.WorkflowController import WorkflowController
from app.http.middleware import ApiMiddlewareGroup
from app.http.resources.MediaResource import MediaOut
from app.http.resources.ProjectResource import ProjectOut
from app.http.resources.TimelineResource import TimelineOut
from app.http.resources.UserResource import UserOut
from app.http.routing.RouteRegistry import RouteRegistrar


def register(route: RouteRegistrar) -> None:
    """Register all `/api/v1` endpoints onto the central Route registry."""
    with (
        route
        .namespace(controllers)
        .prefix("/api/v1")
        .name_prefix("api.")
        .middleware(ApiMiddlewareGroup)
        .response_format(ResponseFormat.JSON)
        .group()
    ) as api:
        # ------------------------------------------------------------------
        # Authentication
        # ------------------------------------------------------------------
        with api.prefix("/auth").name_prefix("auth.").controller(AuthController).tags("Auth").group() as auth:
            auth.get("/csrf", AuthController.csrf).name("csrf")
            auth.post("/register", AuthController.register).response_model(UserOut).status_code(201).name("register")
            auth.post("/login", AuthController.login).response_model(UserOut).name("login")
            auth.get("/me", AuthController.me).response_model(UserOut).name("me")
            auth.post("/logout", AuthController.logout).status_code(204).name("logout")
            auth.post("/forgot-password", AuthController.forgot).name("forgot")
            auth.post("/reset-password", AuthController.reset).name("reset")

        # ------------------------------------------------------------------
        # User Profile
        # ------------------------------------------------------------------
        with api.name_prefix("users.").controller(UsersController).tags("Profile").group() as users:
            users.patch("/profile", UsersController.update_profile).response_model(UserOut).name("update_profile")

        # ------------------------------------------------------------------
        # Projects
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/projects")
            .name_prefix("projects.")
            .controller(ProjectsController)
            .tags("Projects")
            .group()
        ) as projects:
            projects.get("", ProjectsController.listing).response_model(list[ProjectOut]).name("listing")
            projects.post("", ProjectsController.create).response_model(ProjectOut).status_code(201).name("create")
            projects.get("/{project_id}", ProjectsController.get).response_model(ProjectOut).name("get")
            projects.patch("/{project_id}", ProjectsController.update).response_model(ProjectOut).name("update")
            projects.delete("/{project_id}", ProjectsController.remove).status_code(204).name("remove")
            projects.post("/{project_id}/duplicate", ProjectsController.duplicate).response_model(
                ProjectOut
            ).status_code(201).name("duplicate")

        # ------------------------------------------------------------------
        # Timeline
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/projects")
            .name_prefix("timeline.")
            .controller(TimelineController)
            .tags("Timeline")
            .group()
        ) as timeline:
            timeline.get("/{project_id}/timeline", TimelineController.get).response_model(TimelineOut).name("get")
            timeline.put("/{project_id}/timeline", TimelineController.put).response_model(TimelineOut).name("put")

        # ------------------------------------------------------------------
        # Media
        # ------------------------------------------------------------------
        with api.name_prefix("media.").controller(MediaController).tags("Media").group() as media:
            media.get("/projects/{project_id}/media", MediaController.listing).response_model(list[MediaOut]).name(
                "listing"
            )
            media.post("/projects/{project_id}/media", MediaController.upload).response_model(MediaOut).status_code(
                201
            ).name("upload")
            media.post("/projects/{project_id}/form-files", MediaController.upload_form_file).response_model(
                MediaOut
            ).status_code(201).name("upload_form_file")
            media.get("/media/{media_id}/file", MediaController.download).name("download")
            media.delete("/media/{media_id}", MediaController.delete_media).status_code(204).name("delete_media")

        # ------------------------------------------------------------------
        # Personal Library
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/library")
            .name_prefix("library.")
            .controller(LibraryController)
            .tags("Personal library")
            .group()
        ) as library:
            library.get("", LibraryController.listing).name("listing")
            library.post("", LibraryController.create).status_code(201).name("create")
            library.patch("/{item_id}", LibraryController.update).name("update")
            library.delete("/{item_id}", LibraryController.delete).status_code(204).name("delete")

        # ------------------------------------------------------------------
        # Clip Automation Commands
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/commands")
            .name_prefix("commands.")
            .controller(CommandsController)
            .tags("Clip Commands")
            .group()
        ) as commands:
            commands.get("/library", CommandsController.list_commands).name("list_commands")
            commands.post("/library", CommandsController.create_command).status_code(201).name("create_command")
            commands.delete("/library/{command_id}", CommandsController.delete_command).status_code(204).name(
                "delete_command"
            )
            commands.get("/bindings", CommandsController.list_bindings).name("list_bindings")
            commands.post("/bindings", CommandsController.bind_command).status_code(201).name("bind_command")
            commands.patch("/bindings/{binding_id}", CommandsController.change_binding).name("change_binding")
            commands.delete("/bindings/{binding_id}", CommandsController.unbind_command).status_code(204).name(
                "unbind_command"
            )
            commands.post("/bindings/{binding_id}/run", CommandsController.run_binding).status_code(202).name(
                "run_binding"
            )
            commands.post("/events", CommandsController.dispatch_event).status_code(202).name("dispatch_event")
            commands.get("/runs", CommandsController.list_runs).name("list_runs")
            commands.get("/runs/{run_id}", CommandsController.get_run).name("get_run")

        # ------------------------------------------------------------------
        # Workflow Artifacts
        # ------------------------------------------------------------------
        with (
            api
            .name_prefix("workflow_artifacts.")
            .controller(WorkflowArtifactController)
            .tags("Workflow Artifacts")
            .group()
        ) as artifacts:
            artifacts.get(
                "/workflows/{project_id}/runs/{run_id}/artifacts/{node_id}",
                WorkflowArtifactController.read_node_artifact,
            ).name("read_node_artifact")
            artifacts.get(
                "/workflows/{project_id}/runs/{run_id}/node-artifacts",
                WorkflowArtifactController.list_node_artifacts,
            ).name("list_node_artifacts")

        # ------------------------------------------------------------------
        # Dynamic Workflows
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/workflows")
            .name_prefix("workflows.")
            .controller(WorkflowController)
            .tags("Dynamic Workflows")
            .group()
        ) as workflows:
            workflows.get("/form-options/catalog", WorkflowController.form_option_catalog).name("form_option_catalog")
            workflows.post("/form-options/database", WorkflowController.database_form_options).name(
                "database_form_options"
            )
            workflows.get("/catalog", WorkflowController.catalog).name("catalog")
            workflows.get("/form-options/youtube-pickle-accounts", WorkflowController.youtube_pickle_accounts).name(
                "youtube_pickle_accounts"
            )
            workflows.get("/openai/status", WorkflowController.openai_status).name("openai_status")
            workflows.get("/gemini/status", WorkflowController.gemini_status).name("gemini_status")
            workflows.get("/ollama/status", WorkflowController.ollama_status).name("ollama_status")
            workflows.get("/templates", WorkflowController.templates).name("templates")

            workflows.get("/definitions", WorkflowController.global_definitions).name("global_definitions")
            workflows.get("/definitions/{definition_id}", WorkflowController.global_definition).name(
                "global_definition"
            )
            workflows.get("/{project_id}/definitions", WorkflowController.definitions).name("definitions")
            workflows.post("/{project_id}/definitions", WorkflowController.create_definition).status_code(201).name(
                "create_definition"
            )
            workflows.put("/{project_id}/definitions/{definition_id}", WorkflowController.update_definition).name(
                "update_definition"
            )
            workflows.get(
                "/{project_id}/definitions/{definition_id}/form-drafts/{node_id}",
                WorkflowController.form_draft,
            ).name("form_draft")
            workflows.put(
                "/{project_id}/definitions/{definition_id}/form-drafts/{node_id}",
                WorkflowController.save_form_draft,
            ).status_code(204).name("save_form_draft")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/telegram-test",
                WorkflowController.test_telegram,
            ).name("test_telegram")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/duplicate",
                WorkflowController.duplicate_definition,
            ).status_code(201).name("duplicate_definition")
            workflows.get(
                "/{project_id}/definitions/{definition_id}/versions",
                WorkflowController.definition_versions,
            ).name("definition_versions")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/versions/{version}/restore",
                WorkflowController.restore_version,
            ).name("restore_version")
            workflows.get(
                "/{project_id}/definitions/{definition_id}/edits",
                WorkflowController.definition_edit_history,
            ).name("definition_edit_history")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/edits",
                WorkflowController.record_definition_edit,
            ).name("record_definition_edit")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/edits/undo",
                WorkflowController.undo_definition_edit,
            ).name("undo_definition_edit")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/edits/redo",
                WorkflowController.redo_definition_edit,
            ).name("redo_definition_edit")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/edits/{version}",
                WorkflowController.set_definition_edit_cursor,
            ).name("set_definition_edit_cursor")
            workflows.delete("/{project_id}/definitions/{definition_id}", WorkflowController.delete_definition).status_code(
                204
            ).name("delete_definition")

            workflows.post(
                "/{project_id}/definitions/{definition_id}/browser-dev/start",
                WorkflowController.start_browser_dev,
            ).name("start_browser_dev")
            workflows.get(
                "/{project_id}/definitions/{definition_id}/browser-dev",
                WorkflowController.browser_dev_status,
            ).name("browser_dev_status")
            workflows.post(
                "/{project_id}/definitions/{definition_id}/browser-dev/command",
                WorkflowController.execute_browser_dev_command,
            ).name("execute_browser_dev_command")
            workflows.delete(
                "/{project_id}/definitions/{definition_id}/browser-dev",
                WorkflowController.close_browser_dev,
            ).name("close_browser_dev")

            workflows.get("/{project_id}/sources", WorkflowController.sources).name("sources")
            workflows.post("/{project_id}/sources", WorkflowController.upload_source).status_code(201).name(
                "upload_source"
            )
            workflows.post(
                "/{project_id}/sources/from-media/{media_id}",
                WorkflowController.source_from_media,
            ).status_code(201).name("source_from_media")
            workflows.get("/{project_id}/sources/{source_id}/stream", WorkflowController.source_video).name(
                "source_video"
            )

            workflows.post("/{project_id}/runs", WorkflowController.start_run).status_code(202).name("start_run")
            workflows.get("/{project_id}/runs", WorkflowController.runs).name("runs")
            workflows.websocket("/{project_id}/ws", WorkflowController.websocket_runs).name("websocket_runs")
            workflows.get("/{project_id}/runs/{run_id}", WorkflowController.run_detail).name("run_detail")
            workflows.post("/{project_id}/runs/{run_id}/cancel", WorkflowController.cancel_run).name("cancel_run")
            workflows.post("/{project_id}/runs/{run_id}/retry", WorkflowController.retry_run).status_code(202).name(
                "retry_run"
            )
            workflows.post("/{project_id}/runs/{run_id}/skip-input", WorkflowController.skip_waiting_input).status_code(
                202
            ).name("skip_waiting_input")
            workflows.get("/{project_id}/runs/{run_id}/audio/{node_id}/{track}", WorkflowController.audio_file).name(
                "audio_file"
            )
            workflows.get("/{project_id}/runs/{run_id}/audios", WorkflowController.run_audio_previews).name(
                "run_audio_previews"
            )
            workflows.get("/{project_id}/runs/{run_id}/audios/{file_id}", WorkflowController.stream_run_audio).name(
                "stream_run_audio"
            )
            workflows.get("/{project_id}/runs/{run_id}/browser-preview", WorkflowController.run_browser_preview).name(
                "run_browser_preview"
            )
            workflows.get(
                "/{project_id}/runs/{run_id}/browser-preview/{frame_id}",
                WorkflowController.stream_browser_frame,
            ).name("stream_browser_frame")
            workflows.get("/{project_id}/runs/{run_id}/video", WorkflowController.rendered_video).name(
                "rendered_video"
            )

        # ------------------------------------------------------------------
        # Credentials
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/credentials")
            .name_prefix("credentials.")
            .controller(CredentialsController)
            .tags("Credentials")
            .group()
        ) as creds:
            creds.get("", CredentialsController.listing).name("listing")
            creds.post("", CredentialsController.create).status_code(201).name("create")
            creds.patch("/{credential_id}", CredentialsController.update).name("update")
            creds.delete("/{credential_id}", CredentialsController.delete).status_code(204).name("delete")
            creds.get("/{credential_id}/models", CredentialsController.models).name("models")
            creds.post("/{credential_id}/test", CredentialsController.test_connection).name("test_connection")
            creds.post("/browser/start", CredentialsController.start_browser_capture).name("start_browser_capture")
            creds.post("/{credential_id}/browser/open", CredentialsController.reopen_browser_capture).name(
                "reopen_browser_capture"
            )
            creds.post("/browser/{capture_id}/save", CredentialsController.save_browser_capture).name(
                "save_browser_capture"
            )
            creds.delete("/browser/{capture_id}", CredentialsController.close_browser_capture).status_code(204).name(
                "close_browser_capture"
            )

        # ------------------------------------------------------------------
        # Browser Bridge (HTTP + WebSocket)
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/browser-bridge")
            .name_prefix("browser_bridge.")
            .controller(BrowserBridgeController)
            .tags("Browser Bridge")
            .group()
        ) as bridge:
            bridge.post("/pairing", BrowserBridgeController.start_pairing).status_code(201).name("start_pairing")
            bridge.post("/pair", BrowserBridgeController.complete_pairing).status_code(201).name("complete_pairing")
            bridge.post("/authorize", BrowserBridgeController.authorize_extension).status_code(201).name(
                "authorize_extension"
            )
            bridge.post("/auto-pair", BrowserBridgeController.complete_auto_pairing).status_code(201).name(
                "complete_auto_pairing"
            )
            bridge.get("/connections", BrowserBridgeController.connections).name("connections")
            bridge.delete("/connections/{connection_id}", BrowserBridgeController.disconnect).status_code(204).name(
                "disconnect"
            )
            bridge.get("/accounts", BrowserBridgeController.accounts).name("accounts")
            bridge.post("/accounts/discover", BrowserBridgeController.discover_accounts).status_code(202).name(
                "discover_accounts"
            )
            bridge.post("/accounts/{account_id}/action", BrowserBridgeController.account_action).status_code(202).name(
                "account_action"
            )
            bridge.delete("/accounts/{account_id}", BrowserBridgeController.remove_account).status_code(204).name(
                "remove_account"
            )
            bridge.get("/jobs", BrowserBridgeController.jobs).name("jobs")
            bridge.get("/jobs/{job_id}", BrowserBridgeController.job).name("job")
            bridge.post("/jobs/{job_id}/cancel", BrowserBridgeController.cancel_job).status_code(202).name(
                "cancel_job"
            )
            bridge.get("/media/{job_id}", BrowserBridgeController.job_media).name("job_media")
            bridge.get("/command-media/{media_id}", BrowserBridgeController.command_media).name("command_media")
            bridge.websocket("/ws", BrowserBridgeController.websocket_bridge).name("websocket_bridge")
            bridge.get("/connections/{connection_id}/live", BrowserBridgeController.live_agent).name("live_agent")
            bridge.post(
                "/connections/{connection_id}/sessions/{session_id}/{action}",
                BrowserBridgeController.control_live_session,
            ).status_code(202).name("control_live_session")
            bridge.post(
                "/connections/{connection_id}/commands",
                BrowserBridgeController.submit_command,
            ).status_code(202).name("submit_command")

        # ------------------------------------------------------------------
        # Telegram Assistant
        # ------------------------------------------------------------------
        with (
            api
            .prefix("/telegram-assistant")
            .name_prefix("telegram_assistant.")
            .controller(TelegramAssistantController)
            .tags("Telegram Assistant")
            .group()
        ) as tg:
            tg.get("/capabilities", TelegramAssistantController.capabilities).name("capabilities")
            tg.get("/bots", TelegramAssistantController.bots).name("bots")
            tg.post("/bots", TelegramAssistantController.create_bot).status_code(201).name("create_bot")
            tg.patch("/bots/{bot_id}", TelegramAssistantController.update_bot).name("update_bot")
            tg.post("/bots/{bot_id}/test", TelegramAssistantController.test_bot).name("test_bot")
            tg.patch("/bots/{bot_id}/identity", TelegramAssistantController.update_identity).name("update_identity")
            tg.get("/bots/{bot_id}/commands", TelegramAssistantController.commands).name("commands")
            tg.post("/bots/{bot_id}/commands/defaults", TelegramAssistantController.import_defaults).status_code(
                201
            ).name("import_defaults")
            tg.post("/bots/{bot_id}/commands/sync", TelegramAssistantController.sync_commands).name("sync_commands")
            tg.post("/bots/{bot_id}/commands", TelegramAssistantController.create_command).status_code(201).name(
                "create_command"
            )
            tg.put("/bots/{bot_id}/commands/{command_id}", TelegramAssistantController.update_command).name(
                "update_command"
            )
            tg.post("/bots/{bot_id}/commands/{command_id}/preview", TelegramAssistantController.preview_command).name(
                "preview_command"
            )
            tg.delete("/bots/{bot_id}/commands/{command_id}", TelegramAssistantController.delete_command).status_code(
                204
            ).name("delete_command")

            tg.get("/templates", TelegramAssistantController.templates).name("templates")
            tg.post("/templates", TelegramAssistantController.create_template).status_code(201).name("create_template")
            tg.put("/templates/{template_id}", TelegramAssistantController.update_template).name("update_template")
            tg.post("/templates/{template_id}/duplicate", TelegramAssistantController.duplicate_template).status_code(
                201
            ).name("duplicate_template")
            tg.post("/templates/{template_id}/preview", TelegramAssistantController.preview_template).name(
                "preview_template"
            )
            tg.delete("/templates/{template_id}", TelegramAssistantController.delete_template).status_code(204).name(
                "delete_template"
            )

            tg.get("/menus", TelegramAssistantController.menus).name("menus")
            tg.post("/menus", TelegramAssistantController.create_menu).status_code(201).name("create_menu")
            tg.put("/menus/{menu_id}", TelegramAssistantController.update_menu).name("update_menu")
            tg.post("/menus/{menu_id}/duplicate", TelegramAssistantController.duplicate_menu).status_code(201).name(
                "duplicate_menu"
            )
            tg.post("/menus/{menu_id}/preview", TelegramAssistantController.preview_menu).name("preview_menu")
            tg.delete("/menus/{menu_id}", TelegramAssistantController.delete_menu).status_code(204).name("delete_menu")

            tg.get("/activity", TelegramAssistantController.activity).name("activity")
            tg.get("/bots/{bot_id}/permissions", TelegramAssistantController.permissions).name("permissions")
            tg.put("/bots/{bot_id}/permissions", TelegramAssistantController.save_permission).name("save_permission")
            tg.delete(
                "/bots/{bot_id}/permissions/{permission_id}",
                TelegramAssistantController.delete_permission,
            ).status_code(204).name("delete_permission")

        # ------------------------------------------------------------------
        # Workflow Catalog, Type System & AI Models
        # ------------------------------------------------------------------
        api.get("/workflow-node-list", Action(WorkflowController, WorkflowController.node_list)).tags(
            "Workflows"
        ).name("workflows.node-list")
        api.get("/workflow-node-families", Action(WorkflowController, WorkflowController.node_families)).tags(
            "Workflows"
        ).name("workflows.node-families")
        api.get("/workflow-type-catalog", Action(WorkflowController, WorkflowController.type_catalog)).tags(
            "Workflows"
        ).name("workflows.type-catalog")
        api.post("/workflow-type-compatibility", Action(WorkflowController, WorkflowController.type_compatibility)).tags(
            "Workflows"
        ).name("workflows.type-compatibility")
        api.get(
            "/ai-models",
            Action(AIModelsController, AIModelsController.index),
            dependencies=[Depends(current_user)],
        ).tags("AI Models").name("ai-models.index")
