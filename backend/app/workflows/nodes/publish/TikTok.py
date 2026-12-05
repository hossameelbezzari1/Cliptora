from __future__ import annotations

from app.workflows.engine.Node import Node
from app.workflows.nodes.browser.BrowserBridgeNodeBase import (
    ACCOUNT_FIELD, CONNECTION_METHOD, CREDENTIAL_FIELD, TIMEOUT_FIELD,
    clean_parameters, dispatch_bridge_operation,
)


def _operation(label, operation, defaults, fields):
    return {
        "label": label, "icon": "brand:tiktok", "credentials": ["tiktok"],
        "settings": {"connection_method": "browser_bridge", "credential_id": None,
                     "account_id": "", "timeout_seconds": 900, **defaults},
        "input_types": ["json", "media"], "output_types": ["json"],
        "description": f"Authorized TikTok {operation.replace('_', ' ')} through CLIPTORA Browser Bridge.",
    }, {
        "connection_method": CONNECTION_METHOD, "credential_id": CREDENTIAL_FIELD,
        "account_id": ACCOUNT_FIELD, **fields, "timeout_seconds": TIMEOUT_FIELD,
    }


TIKTOK_DEFINITIONS = {
        "publish.tiktok_upload": _operation("TikTok · Upload Video", "upload_video",
            {"video_source": "", "caption": "", "hashtags": "", "cover": "",
             "privacy": "private", "allow_comments": True, "allow_duet": False,
             "allow_stitch": False, "ai_generated": False, "upload_mode": "draft",
             "publication_date": "", "publication_time": ""},
            {"video_source": {"type": "string", "title": "Video source", "widget": "upstream", "accepts": ["media"]},
             "caption": {"type": "string", "title": "Caption", "widget": "textarea", "optional": True},
             "hashtags": {"type": "string", "title": "Hashtags", "optional": True},
             "cover": {"type": "string", "title": "Cover", "widget": "upstream", "optional": True},
             "privacy": {"type": "string", "title": "Privacy", "enum": ["private", "friends", "public"]},
             "allow_comments": {"type": "boolean", "title": "Allow comments"},
             "allow_duet": {"type": "boolean", "title": "Allow Duet"},
             "allow_stitch": {"type": "boolean", "title": "Allow Stitch"},
             "ai_generated": {"type": "boolean", "title": "AI-generated disclosure"},
             "upload_mode": {"type": "string", "title": "Upload mode", "enum": ["draft", "publish", "schedule"]},
             "publication_date": {"type": "string", "title": "Publication date", "optional": True},
             "publication_time": {"type": "string", "title": "Publication time", "optional": True}}),
        "publish.tiktok_get_videos": _operation("TikTok · Get My Videos", "get_my_videos", {"limit": 20}, {"limit": {"type": "integer", "minimum": 1, "maximum": 100}}),
        "publish.tiktok_get_video": _operation("TikTok · Get Video Details", "get_video", {"video_id": ""}, {"video_id": {"type": "string", "title": "Video ID"}}),
        "publish.tiktok_search": _operation("TikTok · Search Videos", "search_videos", {"query": "", "limit": 20}, {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 100}}),
        "publish.tiktok_get_comments": _operation("TikTok · Get Comments", "get_comments", {"video_id": "", "limit": 20}, {"video_id": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 100}}),
        "publish.tiktok_reply_comment": _operation("TikTok · Reply to Comment", "reply_comment", {"comment_id": "", "text": ""}, {"comment_id": {"type": "string"}, "text": {"type": "string", "widget": "textarea"}}),
        "publish.tiktok_delete_comment": _operation("TikTok · Delete Comment", "delete_comment", {"comment_id": ""}, {"comment_id": {"type": "string"}}),
}


class TikTokNode(Node):
    family = "tiktok"
    group = "TikTok"
    icon = "brand:tiktok"
    operations = {key: value[0] for key, value in TIKTOK_DEFINITIONS.items()}
    parameter_fields = {key: value[1] for key, value in TIKTOK_DEFINITIONS.items()}
    _allowed = {
        "publish.tiktok_upload": {"caption", "hashtags", "privacy", "allow_comments", "allow_duet", "allow_stitch", "ai_generated", "upload_mode", "publication_date", "publication_time"},
        "publish.tiktok_get_videos": {"limit"}, "publish.tiktok_get_video": {"video_id"},
        "publish.tiktok_search": {"query", "limit"}, "publish.tiktok_get_comments": {"video_id", "limit"},
        "publish.tiktok_reply_comment": {"comment_id", "text"}, "publish.tiktok_delete_comment": {"comment_id"},
    }
    def execute_operation(self, operation, node, outputs, source, workdir):
        settings = node.get("settings") or {}
        if settings.get("connection_method", "browser_bridge") != "browser_bridge":
            raise ValueError("TikTok currently requires CLIPTORA Browser Bridge")
        params = clean_parameters(settings, outputs, self._allowed[operation])
        media = str(settings.get("video_source") or "") if operation == "publish.tiktok_upload" else None
        return dispatch_bridge_operation(provider="tiktok", operation=operation.removeprefix("publish.tiktok_"),
            node=node, outputs=outputs, workdir=workdir, parameters=params, media_input=media)

