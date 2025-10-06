import discord
import os
import asyncio
import random
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Discord:
    def __init__(self, ai_service):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True

        self.client = discord.Client(intents=intents)
        self.ai_service = ai_service
        self.target_user_id = "263066454004465665"
        self.target_guild_id = os.getenv('DISCORD_GUILD_ID')  # Add this to your .env
        self.target_channel_id = os.getenv('DISCORD_CHANNEL_ID')  # Add this to your .env

        # For autonomous messaging
        self.last_autonomous_message = datetime.now()
        self.autonomous_task = None

        self.setup_event_handlers()

    async def start(self):
        token = os.getenv('DISCORD_TOKEN')
        if not token:
            raise ValueError("DISCORD_TOKEN not found in environment variables")
        await self.client.start(token)

    def setup_event_handlers(self):
        @self.client.event
        async def on_ready():
            print(f'Logged in as {self.client.user}!')
            # Start autonomous messaging task
            self.autonomous_task = asyncio.create_task(self.autonomous_message_loop())

        @self.client.event
        async def on_message(message):
            await self.handle_message(message)

    async def handle_message(self, message):
        # Ignore own messages
        if message.author == self.client.user:
            return

        # Only respond to the specific user
        if str(message.author.id) != self.target_user_id:
            return

        # Handle both DMs and guild messages
        is_dm = message.guild is None
        is_target_guild = message.guild and str(message.guild.id) == self.target_guild_id

        if not (is_dm or is_target_guild):
            return

        try:
            prompt = message.content.strip()

            # Add context about where the message came from
            context_prompt = f"[{'DM' if is_dm else 'Guild'}] {prompt}"

            async with message.channel.typing():
                response = await self.ai_service.generate_response(
                    context_prompt,
                    str(message.author.id),
                    message_context={
                        'is_dm': is_dm,
                        'is_guild': is_target_guild,
                        'can_send_dm': True,
                        'can_send_guild': is_target_guild,
                        'current_channel_type': 'DM' if is_dm else 'Guild'
                    }
                )

            # Check if AI wants to respond in a different channel
            if response.startswith("[SWITCH_TO_DM]"):
                response = response.replace("[SWITCH_TO_DM]", "").strip()
                await self.send_private_message(self.target_user_id, response)
            elif response.startswith("[SWITCH_TO_GUILD]") and self.target_channel_id:
                response = response.replace("[SWITCH_TO_GUILD]", "").strip()
                await self.send_guild_message(response)
            else:
                # Respond in the same channel
                if len(response) > 2000:
                    chunks = [response[i:i+2000] for i in range(0, len(response), 2000)]
                    for chunk in chunks:
                        await message.reply(chunk)
                else:
                    await message.reply(response)

        except Exception as error:
            print(f'Error: {error}')
            await message.reply('Sorry, I encountered an error while processing your request.')

    async def send_private_message(self, user_id, message):
        try:
            user = await self.client.fetch_user(int(user_id))
            if len(message) > 2000:
                chunks = [message[i:i+2000] for i in range(0, len(message), 2000)]
                for chunk in chunks:
                    await user.send(chunk)
            else:
                await user.send(message)
        except Exception as e:
            print(f"Failed to send DM: {e}")

    async def send_guild_message(self, message):
        try:
            if self.target_channel_id:
                channel = self.client.get_channel(int(self.target_channel_id))
                if channel:
                    if len(message) > 2000:
                        chunks = [message[i:i+2000] for i in range(0, len(message), 2000)]
                        for chunk in chunks:
                            await channel.send(chunk)
                    else:
                        await channel.send(message)
        except Exception as e:
            print(f"Failed to send guild message: {e}")

    async def autonomous_message_loop(self):
        """AI's autonomous messaging system"""
        while True:
            try:
                # Check for reminders every 30 seconds
                autonomous_response = await self.ai_service.generate_autonomous_message(
                    self.target_user_id
                )

                if autonomous_response:
                    # Check where AI wants to send the message
                    if autonomous_response.startswith("[AUTONOMOUS_DM]"):
                        message = autonomous_response.replace("[AUTONOMOUS_DM]", "").strip()
                        await self.send_private_message(self.target_user_id, message)
                    elif autonomous_response.startswith("[AUTONOMOUS_GUILD]"):
                        message = autonomous_response.replace("[AUTONOMOUS_GUILD]", "").strip()
                        await self.send_guild_message(message)

                    self.last_autonomous_message = datetime.now()
                    # Wait longer after sending a message (1-6 hours)
                    wait_time = random.randint(3600, 21600)
                else:
                    # Wait 30 seconds before checking again if no message was sent
                    wait_time = 30

                await asyncio.sleep(wait_time)

            except Exception as e:
                print(f"Error in autonomous messaging: {e}")
                await asyncio.sleep(60)  # Wait 1 minute on error


    def stop_autonomous_messaging(self):
        if self.autonomous_task:
            self.autonomous_task.cancel()
