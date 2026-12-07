from __future__ import annotations

from getpass import getpass

from app.core.Database import SessionLocal

from app.models import User

from app.services.telegram.TelegraphAccount import (
    TelegraphAccount,
)

from app.services.telegram.TelegraphClient import (
    TelegraphClient,
)


def main():

    print()

    print("CLIPTORA - Telegraph Connection")

    print("=" * 45)

    owner = int(

        input(
            "CLIPTORA User ID: "
        ).strip()

    )

    with SessionLocal() as db:

        if db.get(User, owner) is None:

            raise ValueError(
                "CLIPTORA user not found"
            )

    print()

    print("1. Create a Telegraph account")

    print("2. Connect an existing access token")

    mode = input(
        "Select action [1/2]: "
    ).strip()

    name = input(
        "Credential name: "
    ).strip()

    if mode == "1":

        short_name = input(

            "Account short name: "

        ).strip()

        author_name = input(

            "Author name: "

        ).strip()

        author_url = input(

            "Author URL (optional): "

        ).strip()

        confirmation = input(

            "Create account? [y/N]: "

        ).strip().lower()

        if confirmation != "y":

            print("Cancelled.")

            return

        result = TelegraphAccount.create(

            {

                "credential_name": name,

                "short_name": short_name,

                "author_name": author_name,

                "author_url": author_url,

                "confirm_action": True,

            },

            owner,

        )

        print()

        print(
            "Credential ID:",
            result["credential_id"],
        )

    elif mode == "2":

        token = getpass(

            "Telegraph access token: "

        ).strip()

        client = TelegraphClient(token)

        account = client.execute(

            "telegraph.get_account_info",

            {},

        )

        with SessionLocal() as db:

            ident = TelegraphAccount.save(

                db,

                owner,

                name,

                {"access_token": token},

            )

        print()

        print(
            "Account:",
            account.get("short_name"),
        )

        print(
            "Credential ID:",
            ident,
        )

    else:

        raise ValueError(
            "Invalid connection action"
        )

    print()

    print("Telegraph account connected.")

    print("Access token stored encrypted.")


if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        print("\nCancelled.")

        raise SystemExit(1)

    except Exception as exc:

        print(

            "Connection failed:",

            type(exc).__name__,

        )

        raise SystemExit(1)