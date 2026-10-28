"""Bot runner.

    python -m app.bots.run telegram                          # local dev: long polling
    python -m app.bots.run telegram-webhook https://domain   # production: register webhook
    python -m app.bots.run telegram-info                     # show webhook status
"""

import json
import logging
import sys

from app.bots.telegram import TelegramAdapter, TelegramError
from app.db import SessionLocal, init_db
from app.services.seed import seed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs full URLs, which contain the bot token
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    try:
        bot = TelegramAdapter()
        if args[0] == "telegram":
            init_db()
            with SessionLocal() as db:
                seed(db)
            try:
                bot.run_polling()
            except KeyboardInterrupt:
                print("Stopped.")
        elif args[0] == "telegram-webhook" and len(args) == 2:
            print(json.dumps(bot.set_webhook(args[1]), indent=2))
        elif args[0] == "telegram-info":
            print(json.dumps(bot.api("getWebhookInfo"), indent=2))
        else:
            sys.exit(__doc__)
    except TelegramError as exc:
        sys.exit(f"Telegram error: {exc}")


if __name__ == "__main__":
    main()
