from openai import OpenAI as OpenAIClient
from MongoDB import MemoryManager
from WeatherTime import WeatherTimeService
import os
import random
import re
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

ai_name = os.getenv('NAME')

class OpenAI:
    def __init__(self):
        api_key = os.getenv('OPENAI_API_KEY')
        mongo_uri = os.getenv('MONGODB_URI')

        if not api_key:
            raise ValueError("OPENAI_API_KEY not found in environment variables")
        if not mongo_uri:
            raise ValueError("MONGODB_URI not found in environment variables")

        self.client = OpenAIClient(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key=api_key
        )
        self.memory = MemoryManager(mongo_uri)
        self.weather_time_service = WeatherTimeService()

    def get_current_info(self):
        """Get current time, weather, and calendar info"""
        info = self.weather_time_service.get_comprehensive_info()

        return info

    # ... (rest of your existing methods remain the same)

    def parse_reminder_request(self, prompt):
        """
        Parse reminder requests like 'remind me to [task] in [amount] [unit]'
        Returns a dict with type, task, time, amount, and unit if found, else None.
        """
        # Example: "remind me to study in 2 hours"
        match = re.search(r"remind me to (.+?) in (\d+)\s*(minutes?|hours?|days?)", prompt, re.IGNORECASE)
        if match:
            task = match.group(1).strip()
            amount = int(match.group(2))
            unit = match.group(3).lower()
            now = datetime.now()
            if "minute" in unit:
                delta = timedelta(minutes=amount)
            elif "hour" in unit:
                delta = timedelta(hours=amount)
            elif "day" in unit:
                delta = timedelta(days=amount)
            else:
                delta = timedelta()
            reminder_time = now + delta
            return {
                "type": "reminder",
                "task": task,
                "time": reminder_time,
                "amount": amount,
                "unit": unit
            }
        # Example: "message me now about [topic]"
        match = re.search(r"message me now about (.+)", prompt, re.IGNORECASE)
        if match:
            topic = match.group(1).strip()
            return {
                "type": "immediate",
                "topic": topic
            }
        return None

    async def generate_response(self, prompt, user_id, message_context=None):
        ai_prompt = os.getenv('PROMPT')

        # Check for reminder/message commands first
        command = self.parse_reminder_request(prompt)

        if command:
            if command['type'] == 'reminder':
                # Store reminder in memory
                reminder_data = {
                    'type': 'reminder',
                    'task': command['task'],
                    'time': command['time'].isoformat(),
                    'user_id': user_id,
                    'created_at': datetime.now().isoformat()
                }
                self.memory.store_reminder(reminder_data)

                # Generate AI's response about setting the reminder
                return f"...fine, I'll remind you about {command['task']} in {command['amount']} {command['unit']}. Don't blame me if I'm sleeping when it's time..."

            elif command['type'] == 'immediate':
                # Generate immediate message about the topic
                topic_response = await self.generate_topic_message(command['topic'], user_id)
                return f"[SWITCH_TO_DM] {topic_response}"

        # Store the user's message
        self.memory.store_memory(prompt, user_id, "user")

        # Get relevant memories and recent context
        relevant_memories = self.memory.search_relevant_memories(prompt, user_id, limit=100)
        recent_context = self.memory.get_recent_context(user_id, limit=100)

        # Get current time and weather info
        current_info = self.get_current_info()

        # Build context from relevant memories
        context_parts = []
        if relevant_memories:
            context_parts.append("Relevant past conversations:")
            for content, role, similarity in relevant_memories:
                if similarity > 0.3:
                    context_parts.append(f"{role}: {content}")

        # Build messaging context
        messaging_info = ""
        if message_context:
            current_channel = message_context.get('current_channel_type', 'Unknown')

            messaging_info = f"""
MESSAGING CONTEXT:
- Current conversation is in: {current_channel}
- You can switch to DM by starting response with [SWITCH_TO_DM]
- You can switch to Guild by starting response with [SWITCH_TO_GUILD]
- Use DMs for: personal/immediate/private matters, serious conversations, complaints, reminders
- Use Guild for: casual chat, sharing thoughts, general banter, being social
- Choose based on the topic and your mood as {ai_name}

REMINDER COMMANDS:
- Users can ask you to remind them about things (e.g., "remind me to study in 2 hours")
- Users can ask for immediate messages (e.g., "message me now about homework")"""
        messages = [
            {
                "role": "system",
                "content": f"""{ai_prompt}
{messaging_info}

Current Information (use when contextually relevant):
{current_info}

Past Conversation Context:
{chr(10).join(context_parts) if context_parts else 'No relevant past context found.'}

Reference past conversations when relevant and use current time/weather information naturally. Choose the appropriate channel based on the conversation topic."""
            }
        ]

        # Add recent context
        for content, role in recent_context[-3:]:
            messages.append({
                "role": role,
                "content": content
            })

        # Add current prompt if not already in recent context
        if not recent_context or recent_context[-1][0] != prompt:
            messages.append({
                "role": "user",
                "content": prompt
            })

        completion = self.client.chat.completions.create(
            model="deepseek-ai/deepseek-v3.1",
            messages=messages,
            temperature=1.0,
            top_p=0.7,
            max_tokens=1000,
            extra_body={"chat_template_kwargs": {"thinking": True}},
            stream=True
        )

        response_content = ""
        for chunk in completion:
            reasoning = getattr(chunk.choices[0].delta, "reasoning_content", None)
            if reasoning:
                pass
            if chunk.choices[0].delta.content is not None:
                response_content += chunk.choices[0].delta.content

        # Store the AI's response
        self.memory.store_memory(response_content, user_id, "assistant")

        return response_content

    async def generate_topic_message(self, topic, user_id):
        """Generate a message about a specific topic"""
        current_info = self.get_current_info()

        messages = [
            {
                "role": "system",
                "content": f"""You are {ai_name}. Arnav asked you to message him about: {topic}

Current situation: {current_info}

Generate a natural message {ai_name} would send about this topic."""
            }
        ]

        completion = self.client.chat.completions.create(
            model="deepseek-ai/deepseek-v3.1",
            messages=messages,
            temperature=1.0,
            top_p=0.8,
            max_tokens=300,
            extra_body={"chat_template_kwargs": {"thinking": True}},
            stream=True
        )

        response_content = ""
        for chunk in completion:
            reasoning = getattr(chunk.choices[0].delta, "reasoning_content", None)
            if reasoning:
                pass
            if chunk.choices[0].delta.content is not None:
                response_content += chunk.choices[0].delta.content

        return response_content

    async def generate_reminder_message(self, reminder_data):
        """Generate reminder message when it's time"""
        current_info = self.get_current_info()
        task = reminder_data['task']

        messages = [
            {
                "role": "system",
                "content": f"""You are {ai_name}. You need to remind Arnav about: {task}

Current situation: {current_info}"""
            }
        ]

        completion = self.client.chat.completions.create(
            model="deepseek-ai/deepseek-v3.1",
            messages=messages,
            temperature=1.0,
            top_p=0.8,
            max_tokens=300,
            extra_body={"chat_template_kwargs": {"thinking": True}},
            stream=True
        )

        response_content = ""
        for chunk in completion:
            reasoning = getattr(chunk.choices[0].delta, "reasoning_content", None)
            if reasoning:
                pass
            if chunk.choices[0].delta.content is not None:
                response_content += chunk.choices[0].delta.content

        return response_content

    async def generate_autonomous_message(self, user_id):
        """Generate autonomous messages when AI wants to reach out"""
        recent_context = self.memory.get_recent_context(user_id, limit=20)
        current_info = self.get_current_info()

        # Check for due reminders first
        due_reminders = self.memory.get_due_reminders(user_id)
        if due_reminders:
            reminder = due_reminders[0]
            reminder_message = await self.generate_reminder_message(reminder)
            self.memory.mark_reminder_sent(reminder['_id'])
            return f"[AUTONOMOUS_DM] {reminder_message}"

        # Regular autonomous messaging logic
        #Empty for GitHub
        autonomous_triggers = [
        ]

        trigger = random.choice(autonomous_triggers)

        messages = [
            {
                "role": "system",
                "content": f"""You are {ai_name}. You have the urge to message Arnav right now because: {trigger}

Choose whether to send a DM or Guild message based on what you want to say:
- Start with [AUTONOMOUS_DM] for personal/immediate things
- Start with [AUTONOMOUS_GUILD] for casual thoughts/general chat
- If you don't want to message right now, respond with just "NO_MESSAGE"

Current situation: {current_info}

Recent conversation context:
{chr(10).join([f"{role}: {content}" for content, role in recent_context[-5:]]) if recent_context else 'No recent conversations'}"""
            }
        ]

        completion = self.client.chat.completions.create(
            model="deepseek-ai/deepseek-v3.1",
            messages=messages,
            temperature=1.2,
            top_p=0.8,
            max_tokens=300,
            extra_body={"chat_template_kwargs": {"thinking": True}},
            stream=True
        )

        response_content = ""
        for chunk in completion:
            reasoning = getattr(chunk.choices[0].delta, "reasoning_content", None)
            if reasoning:
                pass
            if chunk.choices[0].delta.content is not None:
                response_content += chunk.choices[0].delta.content

        if response_content.strip() == "NO_MESSAGE":
            return None

        # Store autonomous message
        self.memory.store_memory(response_content, user_id, "assistant")

        return response_content

    def get_memory_stats(self, user_id):
        return self.memory.get_memory_stats(user_id)

    def close(self):
        self.memory.close_connection()
