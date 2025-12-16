"""
Conversation Management Utilities (Sprint 3)
This module provides conversation persistence for multi-turn interactions.
Sprint 1: Stub implementation - Sprint 3 will add full multi-turn support.
"""

import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)


def get_conversation_history(
    conversation_id: int,
    max_tokens: int = 4000,
    max_messages: int = 20
) -> List[Dict]:
    """
    Retrieve conversation history from database (Sprint 3 implementation).

    Sprint 1: Returns empty list (no-op stub).

    Args:
        conversation_id: ID of conversation
        max_tokens: Maximum tokens to load
        max_messages: Maximum messages to load

    Returns:
        List of messages in conversation
    """
    # Sprint 1: Return empty history
    # Sprint 3 will implement full retrieval with token limits
    return []


def format_history_for_context(messages: List[Dict]) -> str:
    """
    Format conversation history for LLM context (Sprint 3 implementation).

    Sprint 1: Returns empty string (no-op stub).

    Args:
        messages: List of message dictionaries

    Returns:
        Formatted history string for LLM context
    """
    # Sprint 1: Return empty context
    # Sprint 3 will implement full formatting
    return ""


def store_message(
    conversation_id: int,
    sender: str,
    content_type: str,
    content_json: Dict
) -> None:
    """
    Store message to database (Sprint 3 implementation).

    Sprint 1: No-op stub.

    Args:
        conversation_id: ID of conversation
        sender: "user" or "ai"
        content_type: Type of content (e.g., "text", "multi_response")
        content_json: JSON content dictionary

    Returns:
        None
    """
    # Sprint 1: No-op
    # Sprint 3 will implement full storage
    pass
