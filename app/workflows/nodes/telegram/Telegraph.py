from __future__ import annotations

from copy import deepcopy

from app.services.telegram.TelegraphClient import (
    TelegraphClient,
)

from app.services.telegram.TelegraphAccount import (
    TelegraphAccount,
)

from app.workflows.utils.Credentials import (
    _owner,
)

from .TelegramNodeBase import (

    TelegramNodeBase,

    string_field,

    integer_field,

    boolean_field,

    textarea_field,

    choice_field,

)


CONFIRM = boolean_field(

    "Confirm Action",

    False,

)


TIMEOUT = integer_field(

    "API Timeout (seconds)",

    30,

)


ACCOUNT_FIELDS = {

    "short_name": string_field(

        "Account Name",

    ),

    "author_name": string_field(

        "Author Name",

    ),

    "author_url": string_field(

        "Author Profile URL",

    ),

}


PAGE_FIELDS = {

    "title": string_field(

        "Page Title",

    ),

    "author_name": string_field(

        "Author Name",

    ),

    "author_url": string_field(

        "Author Profile URL",

    ),

    "content_format": choice_field(

        "Content Format",

        ["text", "html", "json"],

        "text",

    ),

    "content": textarea_field(

        "Page Content",

    ),

    "return_content": boolean_field(

        "Return Page Content",

        True,

    ),

    "confirm_action": CONFIRM,

}


PATH = string_field(

    "Page Path / Telegraph URL",

)


FIELDS = {

    "telegraph.create_account": {

        "credential_name": string_field(

            "Save Credential As",

            "CLIPTORA Telegraph",

        ),

        **ACCOUNT_FIELDS,

        "confirm_action": CONFIRM,

    },

    "telegraph.get_account_info": {},

    "telegraph.edit_account": {

        **ACCOUNT_FIELDS,

        "confirm_action": CONFIRM,

    },

    "telegraph.create_page": {

        **PAGE_FIELDS,

    },

    "telegraph.edit_page": {

        "path": PATH,

        **PAGE_FIELDS,

    },

    "telegraph.get_page": {

        "path": PATH,

        "return_content": boolean_field(

            "Return Content",

            True,

        ),

    },

    "telegraph.get_page_list": {

        "offset": integer_field(

            "Offset",

            0,

        ),

        "limit": {

            "type": "integer",

            "title": "Page Limit",

            "default": 50,

            "minimum": 1,

            "maximum": 200,

        },

    },

    "telegraph.get_views": {

        "path": PATH,

        "year": integer_field(

            "Year (0 = All)",

            0,

        ),

        "month": integer_field(

            "Month (0 = All)",

            0,

        ),

        "day": integer_field(

            "Day (0 = All)",

            0,

        ),

        "hour": integer_field(

            "Hour (-1 = All)",

            -1,

        ),

    },

}


SPECS = {

    "telegraph.create_account": (

        "Telegraph Create Account",

        "user-plus",

    ),

    "telegraph.get_account_info": (

        "Telegraph Get Account Info",

        "user-round",

    ),

    "telegraph.edit_account": (

        "Telegraph Edit Account",

        "user-round-pen",

    ),

    "telegraph.create_page": (

        "Telegraph Create Page",

        "file-plus",

    ),

    "telegraph.edit_page": (

        "Telegraph Edit Page",

        "file-pen",

    ),

    "telegraph.get_page": (

        "Telegraph Get Page",

        "file-text",

    ),

    "telegraph.get_page_list": (

        "Telegraph Get Page List",

        "files",

    ),

    "telegraph.get_views": (

        "Telegraph Get Views",

        "chart-no-axes-column",

    ),

}


PUBLIC_OPERATIONS = {

    "telegraph.create_account",

    "telegraph.get_page",

    "telegraph.get_views",

}


def metadata(operation):

    label, icon = SPECS[operation]

    fields = FIELDS[operation]

    settings = {

        key: deepcopy(
            value.get("default")
        )

        for key, value in fields.items()

    }

    settings["timeout_seconds"] = 30

    needs_credential = (

        operation not in PUBLIC_OPERATIONS

    )

    if needs_credential:

        settings["credential_id"] = None

    return {

        "label": label,

        "icon": f"lucide:{icon}",

        "credentials": (

            ["telegraph"]

            if needs_credential

            else []

        ),

        "settings": settings,

        "input_types": [

            "json",

            "text",

        ],

        "output_types": [

            "json",

        ],

    }


class TelegraphNode(TelegramNodeBase):

    family = "telegraph"

    group = "Telegram"

    icon = "lucide:file-text"

    operations = {

        operation: metadata(operation)

        for operation in SPECS

    }

    parameter_fields = {

        operation: {

            **fields,

            "timeout_seconds": TIMEOUT,

        }

        for operation, fields in FIELDS.items()

    }

    def execute_operation(

        self,

        operation,

        node,

        outputs,

        source,

        workdir,

    ):

        config = self.config(

            node,

            outputs,

        )

        if config.get(

            "execution_mode",

            "once",

        ) != "once":

            raise ValueError(

                "Telegraph nodes require once mode"

            )

        timeout = config.get(

            "timeout_seconds",

            30,

        )

        if operation == "telegraph.create_account":

            return TelegraphAccount.create(

                config,

                _owner.get(),

            )

        if operation in PUBLIC_OPERATIONS:

            client = TelegraphClient(

                timeout=timeout,

            )

        else:

            client = TelegraphClient.from_credentials(

                timeout=timeout,

            )

        result = client.execute(

            operation,

            config,

        )

        output = {

            "ok": True,

            "operation": operation,

            "result": result,

        }

        if isinstance(result, dict):

            for key in (

                "path",

                "url",

                "title",

                "description",

                "author_name",

                "author_url",

                "content",

                "views",

                "pages",

                "total_count",

                "page_count",

                "short_name",

                "can_edit",

            ):

                if key in result:

                    output[key] = result[key]

        if isinstance(

            output.get("pages"),

            list,

        ):

            output["count"] = len(

                output["pages"]

            )

        return output