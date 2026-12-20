from __future__ import annotations

import inspect

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.core.Encryption import encrypt
from app.models.Credential import Credential

from app.services.telegram.TelegraphClient import (
    TelegraphClient,
)

from app.services.telegram.TelegraphCredential import (
    sanitize_telegraph,
)


class TelegraphAccount:

    @staticmethod
    def save(
        db,
        owner,
        name,
        data,
    ):

        safe = sanitize_telegraph(data)

        name = str(
            name or ""
        ).strip()

        if not 2 <= len(name) <= 160:

            raise ValueError(
                "Credential name must contain "
                "2 to 160 characters"
            )

        existing = db.scalar(

            select(Credential).where(

                Credential.user_id == owner,

                Credential.provider == "telegraph",

                Credential.name == name,

            )

        )

        if existing is not None:

            raise ValueError(
                "A Telegraph credential with this "
                "name already exists"
            )

        encrypted = encrypt(safe)

        row = Credential(

            user_id=owner,

            provider="telegraph",

            auth_type="api_key",

            name=name,

            encrypted_data=encrypted,

        )

        db.add(row)

        db.commit()

        db.refresh(row)

        return row.id

    @classmethod
    def create(cls, config, owner):

        TelegraphClient.confirmation(config)

        if type(owner) is not int or owner <= 0:

            raise ValueError(
                "Authenticated workflow owner required"
            )

        name = str(

            config.get("credential_name")

            or config.get("short_name")

            or ""

        ).strip()

        if not 2 <= len(name) <= 160:

            raise ValueError(
                "Configure a valid credential name"
            )

        client = TelegraphClient(

            timeout=config.get(
                "timeout_seconds", 30
            ),

        )

        params = client.account_params(

            config,

            required=True,

        )

        with SessionLocal() as db:

            existing = db.scalar(

                select(Credential).where(

                    Credential.user_id == owner,

                    Credential.provider == "telegraph",

                    Credential.name == name,

                )

            )

            if existing is not None:

                raise ValueError(

                    "Credential already exists. "
                    "Use the existing Telegraph account."

                )

            # Check encryption before remote account creation.

            encrypt({
                "access_token": "validation_only",
            })

            account = client.call(

                "createAccount",

                params,

                private_result=True,

            )

            if not isinstance(account, dict):

                raise RuntimeError(
                    "Invalid Telegraph account response"
                )

            ident = cls.save(

                db,

                owner,

                name,

                {

                    "access_token": account.get(

                        "access_token"

                    ),

                },

            )

        return {

            "ok": True,

            "credential_id": ident,

            "credential_name": name,

            "account": client.public_result(
                account
            ),

        }