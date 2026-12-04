"""Quran Companion Telegram bot."""
from __future__ import annotations

import asyncio
import logging
import os
import random
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote_plus

from aiohttp import ClientSession, web

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("quran-bot")
TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"
QURAN_API = os.getenv("QURAN_API_BASE", "https://api.alquran.cloud/v1")
PORT = int(os.getenv("PORT", "8080"))


@dataclass(frozen=True)
class Surah:
    number: int
    name: str
    english_name: str
    ayahs: int


class QuranBot:
    def __init__(self, token: str, session: ClientSession):
        self.token = token
        self.session = session
        self.offset = 0
        self.surahs: list[Surah] = []

    async def telegram(self, method: str, **payload: Any) -> Any:
        url = TELEGRAM_API.format(token=self.token, method=method)
        async with self.session.post(url, json=payload, timeout=45) as response:
            data = await response.json()
            if not data.get("ok"):
                raise RuntimeError(f"Telegram {method} failed")
            return data["result"]

    async def quran(self, path: str) -> Any:
        async with self.session.get(f"{QURAN_API}/{path}", timeout=45) as response:
            response.raise_for_status()
            data = await response.json()
            if data.get("code") != 200:
                raise RuntimeError("Quran API request failed")
            return data["data"]

    async def load_surahs(self) -> None:
        data = await self.quran("surah")
        self.surahs = [Surah(x["number"], x["name"], x["englishName"], x["numberOfAyahs"]) for x in data]

    @staticmethod
    def main_keyboard() -> dict[str, Any]:
        return {"inline_keyboard": [
            [{"text": "📖 السور", "callback_data": "surahs:0"}, {"text": "🎲 آية عشوائية", "callback_data": "random"}],
            [{"text": "🔎 طريقة البحث", "callback_data": "help_search"}],
        ]}

    async def send(self, chat_id: int, text: str, **kwargs: Any) -> None:
        await self.telegram("sendMessage", chat_id=chat_id, text=text, **kwargs)

    async def start(self, chat_id: int, first_name: str = "") -> None:
        name = f" {first_name}" if first_name else ""
        text = (f"السلام عليكم{name}!\n\n"
                "أهلًا بك في رفيق القرآن. يمكنك تصفح السور، قراءة الآيات، سماع التلاوة، والبحث في نص القرآن.\n\n"
                "اختر من القائمة أو استخدم /surah أو /search.")
        await self.send(chat_id, text, reply_markup=self.main_keyboard())

    def surah_keyboard(self, page: int = 0) -> dict[str, Any]:
        page_size = 10
        start = page * page_size
        rows = [[{"text": f"{s.number}. {s.name} — {s.english_name}", "callback_data": f"surah:{s.number}:1"}]
                for s in self.surahs[start:start + page_size]]
        nav = []
        if page > 0:
            nav.append({"text": "‹ السابق", "callback_data": f"surahs:{page - 1}"})
        if start + page_size < len(self.surahs):
            nav.append({"text": "التالي ›", "callback_data": f"surahs:{page + 1}"})
        if nav:
            rows.append(nav)
        rows.append([{"text": "🏠 الرئيسية", "callback_data": "home"}])
        return {"inline_keyboard": rows}

    async def show_surahs(self, chat_id: int, message_id: int | None = None, page: int = 0) -> None:
        text = f"اختر السورة:\n\nالصفحة {page + 1} من 12"
        if message_id:
            await self.telegram("editMessageText", chat_id=chat_id, message_id=message_id,
                                text=text, reply_markup=self.surah_keyboard(page))
        else:
            await self.send(chat_id, text, reply_markup=self.surah_keyboard(page))

    async def show_ayah(self, chat_id: int, surah_no: int, ayah_no: int,
                        message_id: int | None = None) -> None:
        data = await self.quran(f"ayah/{surah_no}:{ayah_no}/editions/quran-uthmani,en.sahih")
        arabic, english = data[0], data[1]
        surah = next(s for s in self.surahs if s.number == surah_no)
        text = (f"📖 {surah.name} — الآية {ayah_no}/{surah.ayahs}\n\n"
                f"{arabic['text']}\n\nEnglish: {english['text']}")
        nav = []
        if ayah_no > 1:
            nav.append({"text": "‹ السابقة", "callback_data": f"surah:{surah_no}:{ayah_no - 1}"})
        if ayah_no < surah.ayahs:
            nav.append({"text": "التالية ›", "callback_data": f"surah:{surah_no}:{ayah_no + 1}"})
        keyboard = {"inline_keyboard": [nav,
            [{"text": "🔊 استماع", "callback_data": f"audio:{surah_no}:{ayah_no}"}],
            [{"text": "📚 السور", "callback_data": "surahs:0"}]]}
        if message_id:
            await self.telegram("editMessageText", chat_id=chat_id, message_id=message_id,
                                text=text, reply_markup=keyboard)
        else:
            await self.send(chat_id, text, reply_markup=keyboard)

    async def send_audio(self, chat_id: int, surah_no: int, ayah_no: int) -> None:
        audio = await self.quran(f"ayah/{surah_no}:{ayah_no}/ar.alafasy")
        await self.telegram("sendAudio", chat_id=chat_id, audio=audio["audio"],
                            caption=f"تلاوة الآية {surah_no}:{ayah_no} — مشاري العفاسي")

    async def random_ayah(self, chat_id: int) -> None:
        surah = random.choice(self.surahs)
        await self.show_ayah(chat_id, surah.number, random.randint(1, surah.ayahs))

    async def handle_message(self, message: dict[str, Any]) -> None:
        chat_id = message["chat"]["id"]
        text = (message.get("text") or "").strip()
        if text.startswith("/start"):
            await self.start(chat_id, message.get("from", {}).get("first_name", ""))
        elif text in ("/surah", "السور"):
            await self.show_surahs(chat_id)
        elif text in ("/search", "بحث"):
            await self.send(chat_id, "اكتب كلمة أو عبارة للبحث، مثل:\n/search الحمد لله")
        elif text.startswith("/search "):
            query = text[8:].strip()
            if not query:
                await self.send(chat_id, "اكتب عبارة البحث بعد الأمر.")
                return
            results = await self.quran(f"search/{quote_plus(query)}/all/ar.sahih")
            matches = results.get("matches", [])[:8]
            if not matches:
                await self.send(chat_id, "لم أجد نتائج لهذه العبارة.")
                return
            lines = [f"🔎 نتائج البحث عن: {query}\n"]
            for match in matches:
                lines.append(f"{match['surah']['name']} {match['numberInSurah']}\n{match['text']}\n")
            await self.send(chat_id, "\n".join(lines))
        elif text in ("/random", "آية"):
            await self.random_ayah(chat_id)
        elif text == "/help":
            await self.send(chat_id, "الأوامر المتاحة:\n/start — القائمة الرئيسية\n/surah — تصفح السور\n/search كلمة — البحث\n/random — آية عشوائية")
        else:
            await self.send(chat_id, "استخدم /start لفتح القائمة الرئيسية، أو /help لعرض الأوامر.")

    async def handle_callback(self, callback: dict[str, Any]) -> None:
        await self.telegram("answerCallbackQuery", callback_query_id=callback["id"])
        message = callback.get("message") or {}
        chat_id, message_id = message["chat"]["id"], message["message_id"]
        data = callback.get("data", "")
        if data == "home":
            await self.start(chat_id)
        elif data == "random":
            await self.random_ayah(chat_id)
        elif data == "help_search":
            await self.send(chat_id, "للبحث اكتب مثلًا:\n/search إن الله غفور رحيم")
        elif data.startswith("surahs:"):
            await self.show_surahs(chat_id, message_id, int(data.split(":")[1]))
        elif data.startswith("surah:"):
            _, surah, ayah = data.split(":")
            await self.show_ayah(chat_id, int(surah), int(ayah), message_id)
        elif data.startswith("audio:"):
            _, surah, ayah = data.split(":")
            await self.send_audio(chat_id, int(surah), int(ayah))

    async def polling(self) -> None:
        await self.load_surahs()
        log.info("Loaded %s surahs", len(self.surahs))
        while True:
            try:
                updates = await self.telegram("getUpdates", offset=self.offset, timeout=25,
                                              allowed_updates=["message", "callback_query"])
                for update in updates:
                    self.offset = update["update_id"] + 1
                    if "message" in update:
                        await self.handle_message(update["message"])
                    elif "callback_query" in update:
                        await self.handle_callback(update["callback_query"])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Update loop failed; retrying")
                await asyncio.sleep(3)


async def health(_: web.Request) -> web.Response:
    return web.json_response({"ok": True, "service": "quran-telegram-bot", "version": "1.0.0"})


async def run() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN is required")
    async with ClientSession() as session:
        bot = QuranBot(token, session)
        app = web.Application()
        app.router.add_get("/health", health)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", PORT).start()
        log.info("Health server listening on %s", PORT)
        try:
            await bot.polling()
        finally:
            await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run())
