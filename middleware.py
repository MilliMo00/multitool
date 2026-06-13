from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Update

from database import register_or_update_user


class UserTrackingMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Update, dict[str, Any]], Awaitable[Any]],
        event: Update,
        data: dict[str, Any],
    ) -> Any:
        user = None
        for attr in ("message", "callback_query", "inline_query",
                     "chosen_inline_result", "my_chat_member", "chat_member"):
            obj = getattr(event, attr, None)
            if obj and getattr(obj, "from_user", None):
                user = obj.from_user
                break

        if user and not user.is_bot:
            await register_or_update_user(
                user_id=user.id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
            )

        return await handler(event, data)
