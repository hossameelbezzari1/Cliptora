from __future__ import annotations

import asyncio

from getpass import getpass

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.core.Encryption import encrypt, _cipher

from app.models import Credential, User

from app.services.CredentialService import (
    CredentialService,
)

from app.services.telegram.TelethonCredential import (
    sanitize_telethon,
)


async def authorize(
    api_id,
    api_hash,
    phone,
):

    from telethon import TelegramClient

    from telethon.sessions import StringSession

    from telethon.errors import (
        SessionPasswordNeededError,
    )

    client = TelegramClient(

        StringSession(),

        api_id,

        api_hash,

        request_retries=0,

        flood_sleep_threshold=0,

    )

    try:

        await client.connect()

        sent = await client.send_code_request(
            phone
        )

        code = getpass(
            "Telegram verification code: "
        ).strip()

        try:

            await client.sign_in(

                phone=phone,

                code=code,

                phone_code_hash=sent.phone_code_hash,

            )

        except SessionPasswordNeededError:

            password = getpass(
                "Telegram two-step verification password: "
            )

            await client.sign_in(
                password=password
            )

        me = await client.get_me()

        if me is None or getattr(me, "bot", False):

            raise RuntimeError(
                "Personal account authorization failed"
            )

        return {

            "api_id": api_id,

            "api_hash": api_hash,

            "session": StringSession.save(
                client.session
            ),

        }, {

            "telegram_user_id": me.id,

            "username": me.username,

            "first_name": me.first_name,

        }

    finally:

        await client.disconnect()


def main():

    # Fail before requesting a login code if
    # credential encryption is not configured.

    _cipher()

    print()
    print("CLIPTORA - Connect Personal Telegram Account")
    print("=" * 55)

    user_id = int(
        input(
            "CLIPTORA User ID: "
        ).strip()
    )

    with SessionLocal() as db:

        if db.get(User, user_id) is None:

            raise RuntimeError(
                "CLIPTORA user not found"
            )

    name = input(
        "Credential name: "
    ).strip()

    if not 2 <= len(name) <= 160:

        raise ValueError(
            "Credential name must contain 2 to 160 characters"
        )

    api_id = int(
        input(
            "Telegram API ID: "
        ).strip()
    )

    api_hash = getpass(
        "Telegram API Hash: "
    ).strip()

    phone = getpass(
        "Phone number with country code: "
    ).strip()

    data, account = asyncio.run(

        authorize(

            api_id,

            api_hash,

            phone,

        )

    )

    safe = sanitize_telethon(data)

    with SessionLocal() as db:

        existing = db.scalar(

            select(Credential).where(

                Credential.user_id == user_id,

                Credential.provider == "telethon",

                Credential.name == name,

            )

        )

        if existing:

            answer = input(

                "Replace existing credential? [y/N]: "

            ).strip().lower()

            if answer != "y":

                print("Credential unchanged.")

                return

            existing.encrypted_data = encrypt(
                safe
            )

            existing.auth_type = "telegram_session"

            row = existing

        else:

            row = Credential(

                user_id=user_id,

                provider="telethon",

                auth_type="telegram_session",

                name=name,

                encrypted_data=encrypt(safe),

            )

            db.add(row)

        db.commit()
        db.refresh(row)

        print()
        print("Account connected successfully.")
        print("Credential ID:", row.id)
        print("Telegram User ID:", account["telegram_user_id"])
        print("Username:", account["username"] or "-")
        print("Session stored encrypted in database.")


if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        print("\nConnection cancelled.")

        raise SystemExit(1)

    except Exception as exc:

        # Do not print authentication secrets
        # or raw RPC request contents.

        print(
            "Connection failed:",
            type(exc).__name__,
        )

        raise SystemExit(1)