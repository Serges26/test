"""Telegram bot that reports weather and local time via Open-Meteo APIs."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"


@dataclass
class Location:
    name: str
    latitude: float
    longitude: float
    country: Optional[str]
    timezone: str

    def full_name(self) -> str:
        if self.country:
            return f"{self.name}, {self.country}"
        return self.name


async def fetch_location(city: str) -> Location:
    params = {"name": city, "count": 1, "language": "en", "format": "json"}
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(GEOCODING_URL, params=params)
        response.raise_for_status()
    data = response.json()
    results = data.get("results") or []
    if not results:
        raise ValueError("Не удалось найти указанный населенный пункт.")
    result = results[0]
    return Location(
        name=result.get("name", city),
        latitude=result["latitude"],
        longitude=result["longitude"],
        country=result.get("country"),
        timezone=result.get("timezone", "UTC"),
    )


async def fetch_weather(location: Location) -> dict:
    params = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "current_weather": True,
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(WEATHER_URL, params=params)
        response.raise_for_status()
    return response.json().get("current_weather") or {}


async def weather_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text(
            "Пожалуйста, укажите город после команды, например: /weather Москва"
        )
        return
    city = " ".join(context.args)
    try:
        location = await fetch_location(city)
        weather = await fetch_weather(location)
    except httpx.HTTPError:
        await update.message.reply_text("Сервис погоды недоступен. Попробуйте позже.")
        return
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return

    if not weather:
        await update.message.reply_text("Не удалось получить текущие погодные данные.")
        return

    temperature = weather.get("temperature")
    windspeed = weather.get("windspeed")
    description = (
        f"*{location.full_name()}*\n"
        f"Температура: {temperature} °C\n"
        f"Скорость ветра: {windspeed} км/ч"
    )
    await update.message.reply_text(description, parse_mode=ParseMode.MARKDOWN)


async def time_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text(
            "Пожалуйста, укажите город после команды, например: /time Алматы"
        )
        return
    city = " ".join(context.args)
    try:
        location = await fetch_location(city)
    except httpx.HTTPError:
        await update.message.reply_text("Сервис геокодинга недоступен. Попробуйте позже.")
        return
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return

    timezone = ZoneInfo(location.timezone)
    local_time = datetime.now(tz=timezone)
    await update.message.reply_text(
        f"В {location.full_name()} сейчас {local_time:%Y-%m-%d %H:%M:%S} ({location.timezone})."
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Привет! Я бот, который подскажет погоду и местное время.\n"
        "Команды:\n"
        "• /weather <город> — текущая погода.\n"
        "• /time <город> — местное время."
    )


def build_application(token: str) -> Application:
    application = ApplicationBuilder().token(token).build()
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("weather", weather_command))
    application.add_handler(CommandHandler("time", time_command))
    return application


def main() -> None:
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError(
            "Переменная окружения TELEGRAM_BOT_TOKEN не задана. "
            "Создайте .env с TELEGRAM_BOT_TOKEN=<ваш токен>."
        )

    application = build_application(token)
    application.run_polling()


if __name__ == "__main__":
    main()
