import asyncio
from OpenAI import OpenAI
from Discord import Discord
from datetime import datetime, timedelta

def main():
    ai_service = OpenAI()
    discord_bot = Discord(ai_service)
    async def runner():
        await asyncio.gather(
            discord_bot.start(),
        )
    try:
        asyncio.run(runner())
    except KeyboardInterrupt:
        print("Shutting down...")
        ai_service.close()

if __name__ == "__main__":
    main()