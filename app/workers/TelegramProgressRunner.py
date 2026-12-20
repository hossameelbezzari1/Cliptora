from __future__ import annotations

import logging
import time

from app.services.telegram.ProgressManager import (
    ProgressManager,
)

logger = logging.getLogger(
    "cliptora.telegram.progress"
)


def main():

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s "
            "%(levelname)s "
            "%(message)s"
        ),
    )

    logger.info(
        "Telegram Progress Runner started"
    )

    while True:

        try:

            ProgressManager.update_pending()

        except KeyboardInterrupt:

            logger.info(
                "Telegram Progress Runner stopped"
            )

            return

        except Exception as exc:

            logger.warning(
                "Progress update failed: %s",
                type(exc).__name__,
            )

        try:

            time.sleep(2)

        except KeyboardInterrupt:

            return


if __name__ == "__main__":
    main()