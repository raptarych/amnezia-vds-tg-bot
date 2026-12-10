"""Async authenticated transport for Telemost administration."""

from __future__ import annotations

import re

import httpx

from .api import ApiError
from .config import BotConfig


class TelemostClient:
    def __init__(self, config: BotConfig):
        self.url = config.api_url + "/telemost/accesses"
        self.secret = config.api_secret

    async def request(self, method: str, suffix: str = "", **kwargs):
        headers = {"X-API-Secret": self.secret, **kwargs.pop("headers", {})}
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.request(
                    method, self.url + suffix, headers=headers, **kwargs
                )
        except httpx.HTTPError:
            raise ApiError("API недоступен. Повторите позже.") from None
        if response.status_code not in {200, 202}:
            messages = {
                409: "Лимит: два Creator; либо операция уже выполняется. Обновите список.",
                404: "Доступ не найден.",
                400: "Некорректное название устройства.",
                503: "Управление Телемостом выключено на сервере.",
            }
            raise ApiError(messages.get(response.status_code, "Ошибка API Телемоста."))
        return response

    @staticmethod
    def suffix(access_id: str) -> str:
        if not re.fullmatch(r"[a-f0-9]{32}", access_id):
            raise ApiError("Некорректный ID доступа.")
        return "/" + access_id

    async def list(self) -> list[dict]:
        return (await self.request("GET")).json()

    async def get(self, access_id: str) -> dict:
        return (await self.request("GET", self.suffix(access_id))).json()

    async def create(self, label: str, key: str) -> dict:
        return (
            await self.request(
                "POST", json={"label": label}, headers={"Idempotency-Key": key}
            )
        ).json()

    async def action(self, access_id: str, action: str) -> dict:
        return (
            await self.request(
                "POST", self.suffix(access_id) + "/actions", json={"action": action}
            )
        ).json()

    async def qr(self, access_id: str) -> bytes:
        return (await self.request("GET", self.suffix(access_id) + "/qr")).content
