from __future__ import annotations

from app.workflows.engine.Node import Node
from app.workflows.nodes.browser.BrowserBridgeNodeBase import ACCOUNT_FIELD, CONNECTION_METHOD, CREDENTIAL_FIELD, TIMEOUT_FIELD, clean_parameters, dispatch_bridge_operation


def _def(label, operation, defaults):
    return {"label": label, "icon": "brand:facebook", "credentials": ["facebook"],
            "settings": {"connection_method": "browser_bridge", "credential_id": None, "account_id": "", "page_id": "", "timeout_seconds": 900, **defaults},
            "input_types": ["json", "media"], "output_types": ["json"],
            "description": f"Authorized Facebook {operation.replace('_', ' ')} through Browser Bridge."}


FACEBOOK_OPERATIONS = {
        "publish.facebook_get_pages": _def("Facebook · Get My Pages", "get_pages", {}),
        "publish.facebook_create_post": _def("Facebook · Create Post", "create_post", {"message": "", "publication_mode": "draft"}),
        "publish.facebook_upload_video": _def("Facebook · Upload Video", "upload_video", {"media_source": "", "message": "", "publication_mode": "draft"}),
        "publish.facebook_upload_reel": _def("Facebook · Upload Reel", "upload_reel", {"media_source": "", "message": "", "publication_mode": "draft"}),
        "publish.facebook_upload_photo": _def("Facebook · Upload Photo", "upload_photo", {"media_source": "", "message": "", "publication_mode": "draft"}),
        "publish.facebook_get_posts": _def("Facebook · Get Posts", "get_posts", {"limit": 20}),
        "publish.facebook_get_comments": _def("Facebook · Get Comments", "get_comments", {"post_id": "", "limit": 20}),
        "publish.facebook_reply_comment": _def("Facebook · Reply to Comment", "reply_comment", {"comment_id": "", "text": ""}),
        "publish.facebook_delete_comment": _def("Facebook · Delete Comment", "delete_comment", {"comment_id": ""}),
        "publish.facebook_get_post": _def("Facebook · Get Post Details", "get_post", {"post_id": ""}),
        "publish.facebook_update_post": _def("Facebook · Update Post", "update_post", {"post_id": "", "message": ""}),
        "publish.facebook_delete_post": _def("Facebook · Delete Post", "delete_post", {"post_id": ""}),
}

FACEBOOK_FIELDS = {
        "connection_method": CONNECTION_METHOD, "credential_id": CREDENTIAL_FIELD, "account_id": ACCOUNT_FIELD,
        "page_id": {"type": "string", "title": "Facebook Page", "widget": "browser_channel", "optional": True},
        "media_source": {"type": "string", "title": "Media source", "widget": "upstream", "accepts": ["media"]},
        "message": {"type": "string", "title": "Message", "widget": "textarea", "optional": True},
        "publication_mode": {"type": "string", "title": "Publication mode", "enum": ["draft", "publish", "schedule"]},
        "limit": {"type": "integer", "minimum": 1, "maximum": 100}, "post_id": {"type": "string"},
        "comment_id": {"type": "string"}, "text": {"type": "string", "widget": "textarea"},
        "timeout_seconds": TIMEOUT_FIELD,
}


class FacebookNode(Node):
    family = "facebook"; group = "Facebook"; icon = "brand:facebook"
    operations = FACEBOOK_OPERATIONS
    parameter_fields = {
        op: {key: FACEBOOK_FIELDS[key] for key in meta["settings"] if key in FACEBOOK_FIELDS}
        for op, meta in FACEBOOK_OPERATIONS.items()
    }
    def execute_operation(self, operation, node, outputs, source, workdir):
        settings = node.get("settings") or {}
        if settings.get("connection_method", "browser_bridge") != "browser_bridge":
            raise ValueError("Facebook currently requires CLIPTORA Browser Bridge")
        allowed = set(settings) & set(FACEBOOK_FIELDS) - {"connection_method", "credential_id", "account_id", "timeout_seconds", "media_source"}
        params = clean_parameters(settings, outputs, allowed)
        media = str(settings.get("media_source") or "") if "upload_" in operation else None
        return dispatch_bridge_operation(provider="facebook", operation=operation.removeprefix("publish.facebook_"), node=node, outputs=outputs, workdir=workdir, parameters=params, media_input=media)
