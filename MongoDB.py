from pymongo import MongoClient
import numpy as np
from sentence_transformers import SentenceTransformer
from datetime import datetime
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class MemoryManager:
    def __init__(self, mongo_uri=None):
        if not mongo_uri:
            mongo_uri = os.getenv('MONGODB_URI')

        if not mongo_uri:
            raise ValueError("MONGODB_URI not found in environment variables")

        # MongoDB setup
        self.mongo_client = MongoClient(mongo_uri)
        db_name = "CompAI"
        self.db = self.mongo_client[db_name]
        self.memories = self.db.memories
        self.reminders = self.db.reminders  # New collection for reminders

        # Embedding model for semantic search
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

        # Create indexes for faster searches
        self.memories.create_index("user_id")
        self.memories.create_index("timestamp")
        self.reminders.create_index("user_id")
        self.reminders.create_index("time")

    def store_memory(self, content, user_id, role="user"):
        """Store conversation in MongoDB with embedding"""
        embedding = self.embedding_model.encode(content).tolist()

        memory_doc = {
            "content": content,
            "embedding": embedding,
            "role": role,
            "user_id": user_id,
            "timestamp": datetime.now().isoformat()
        }

        self.memories.insert_one(memory_doc)

    def store_reminder(self, reminder_data):
        """Store a reminder in MongoDB"""
        self.reminders.insert_one(reminder_data)

    def get_due_reminders(self, user_id):
        """Get reminders that are due for a user"""
        now = datetime.now()
        due_reminders = list(
            self.reminders.find({
                "user_id": user_id,
                "time": {"$lte": now.isoformat()},
                "sent": {"$ne": True}
            }).sort("time", 1)
        )
        return due_reminders

    def mark_reminder_sent(self, reminder_id):
        """Mark a reminder as sent"""
        self.reminders.update_one(
            {"_id": reminder_id},
            {"$set": {"sent": True, "sent_at": datetime.now().isoformat()}}
        )

    def get_pending_reminders(self, user_id):
        """Get all pending reminders for a user"""
        pending_reminders = list(
            self.reminders.find({
                "user_id": user_id,
                "sent": {"$ne": True}
            }).sort("time", 1)
        )
        return pending_reminders

    def search_relevant_memories(self, query, user_id, limit=15):
        """Find semantically similar past conversations"""
        query_embedding = self.embedding_model.encode(query)

        # Get all memories for this user
        user_memories = list(self.memories.find({"user_id": user_id}))

        if not user_memories:
            return []

        # Calculate similarities
        similarities = []
        for memory in user_memories:
            stored_embedding = np.array(memory["embedding"])
            similarity = np.dot(query_embedding, stored_embedding) / (
                    np.linalg.norm(query_embedding) * np.linalg.norm(stored_embedding)
            )
            similarities.append((memory["content"], memory["role"], similarity))

        # Sort by similarity and return top results
        similarities.sort(key=lambda x: x[2], reverse=True)
        return similarities[:limit]

    def get_recent_context(self, user_id, limit=20):
        """Get recent conversation history"""
        recent_memories = list(
            self.memories.find({"user_id": user_id})
            .sort("timestamp", -1)
            .limit(limit)
        )
        return [(mem["content"], mem["role"]) for mem in reversed(recent_memories)]

    def get_memory_stats(self, user_id):
        """Get statistics about stored memories"""
        total_memories = self.memories.count_documents({"user_id": user_id})
        total_reminders = self.reminders.count_documents({"user_id": user_id})
        pending_reminders = self.reminders.count_documents({
            "user_id": user_id,
            "sent": {"$ne": True}
        })

        return {
            "total_conversations": total_memories,
            "total_reminders": total_reminders,
            "pending_reminders": pending_reminders,
            "oldest_memory": self.memories.find_one(
                {"user_id": user_id},
                sort=[("timestamp", 1)]
            ),
            "newest_memory": self.memories.find_one(
                {"user_id": user_id},
                sort=[("timestamp", -1)]
            )
        }

    def close_connection(self):
        """Close MongoDB connection"""
        self.mongo_client.close()
