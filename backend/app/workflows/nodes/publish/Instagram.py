from __future__ import annotations

from app.workflows.engine.Node import Node
from app.workflows.nodes.browser.BrowserBridgeNodeBase import ACCOUNT_FIELD, CONNECTION_METHOD, CREDENTIAL_FIELD, TIMEOUT_FIELD, clean_parameters, dispatch_bridge_operation


def _def(label, operation, defaults, extra):
    return ({"label": label, "icon": "brand:instagram", "credentials": ["instagram"],
             "settings": {"connection_method": "browser_bridge", "credential_id": None, "account_id": "", "timeout_seconds": 900, **defaults},
             "input_types": ["json", "media"], "output_types": ["json"],
             "description": f"Authorized Instagram {operation.replace('_', ' ')} through Browser Bridge."},
            {"connection_method": CONNECTION_METHOD, "credential_id": CREDENTIAL_FIELD, "account_id": ACCOUNT_FIELD, **extra, "timeout_seconds": TIMEOUT_FIELD})


INSTAGRAM_DEFINITIONS = {
        "publish.instagram_upload_reel": _def("Instagram · Upload Reel", "upload_reel", {"media_source": "", "caption": "", "hashtags": "", "cover_image": "", "location": "", "share_to_feed": True, "publication_mode": "draft", "scheduled_date": "", "scheduled_time": ""}, {}),
        "publish.instagram_upload_photo": _def("Instagram · Upload Photo", "upload_photo", {"media_source": "", "caption": "", "hashtags": "", "location": "", "publication_mode": "draft"}, {}),
        "publish.instagram_upload_carousel": _def("Instagram · Upload Carousel", "upload_carousel", {"media_source": "", "caption": "", "hashtags": "", "publication_mode": "draft"}, {}),
        "publish.instagram_upload_story": _def("Instagram · Upload Story", "upload_story", {"media_source": "", "publication_mode": "draft"}, {}),
        "publish.instagram_get_media": _def("Instagram · Get My Media", "get_my_media", {"limit": 20}, {}),
        "publish.instagram_get_media_details": _def("Instagram · Get Media Details", "get_media", {"media_id": ""}, {}),
        "publish.instagram_get_comments": _def("Instagram · Get Comments", "get_comments", {"media_id": "", "limit": 20}, {}),
        "publish.instagram_reply_comment": _def("Instagram · Reply to Comment", "reply_comment", {"comment_id": "", "text": ""}, {}),
        "publish.instagram_delete_comment": _def("Instagram · Delete Comment", "delete_comment", {"comment_id": ""}, {}),
        "publish.instagram_get_account": _def("Instagram · Get Account Information", "get_account", {}, {}),
        "publish.instagram_get_insights": _def("Instagram · Get Insights", "get_insights", {"period": "day"}, {}),
}

INSTAGRAM_FIELDS = {
        "media_source": {"type": "string", "title": "Media source", "widget": "upstream", "accepts": ["media"]},
        "caption": {"type": "string", "title": "Caption", "widget": "textarea", "optional": True},
        "hashtags": {"type": "string", "title": "Hashtags", "optional": True},
        "cover_image": {"type": "string", "title": "Cover image", "widget": "upstream", "optional": True},
        "location": {"type": "string", "title": "Location", "optional": True},
        "share_to_feed": {"type": "boolean", "title": "Share to Feed"},
        "publication_mode": {"type": "string", "title": "Publication mode", "enum": ["draft", "publish", "schedule"]},
        "scheduled_date": {"type": "string", "title": "Scheduled date", "optional": True},
        "scheduled_time": {"type": "string", "title": "Scheduled time", "optional": True},
        "media_id": {"type": "string", "title": "Media ID"}, "comment_id": {"type": "string", "title": "Comment ID"},
        "text": {"type": "string", "title": "Text", "widget": "textarea"}, "limit": {"type": "integer", "minimum": 1, "maximum": 100},
        "period": {"type": "string", "enum": ["day", "week", "month"]},
}


class InstagramNode(Node):
    family = "instagram"; group = "Instagram"; icon = "brand:instagram"
    operations = {k: v[0] for k, v in INSTAGRAM_DEFINITIONS.items()}
    parameter_fields = {
        k: {**v[1], **{name: INSTAGRAM_FIELDS[name] for name in v[0]["settings"] if name in INSTAGRAM_FIELDS}}
        for k, v in INSTAGRAM_DEFINITIONS.items()
    }
    def execute_operation(self, operation, node, outputs, source, workdir):
        settings = node.get("settings") or {}
        if settings.get("connection_method", "browser_bridge") != "browser_bridge":
            raise ValueError("Instagram currently requires CLIPTORA Browser Bridge")
        allowed = set(settings) & set(INSTAGRAM_FIELDS)
        params = clean_parameters(settings, outputs, allowed - {"media_source", "cover_image"})
        media = str(settings.get("media_source") or "") if operation.startswith("publish.instagram_upload_") else None
        bridge_operation = {
            "publish.instagram_get_media_details": "get_media",
        }.get(operation, operation.removeprefix("publish.instagram_"))
        return dispatch_bridge_operation(provider="instagram", operation=bridge_operation, node=node, outputs=outputs, workdir=workdir, parameters=params, media_input=media)

