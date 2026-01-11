import json
import logging

logger = logging.getLogger("chat.websocket")


class ErrorHandler:
    """Handle and log WebSocket errors"""

    @staticmethod
    async def broadcast_error(consumer, error: Exception, broadcast_type: str, context: dict):
        """Log broadcast error with context and notify client

        Args:
            consumer: ChatConsumer instance
            error: Exception from group_send()
            broadcast_type: Type of broadcast (e.g., "chat_message")
            context: Dict with room_id, user_id, message_id, etc
        """
        logger.error(
            f"Failed to broadcast {broadcast_type} to group {consumer.room_group_name}",
            extra={
                "broadcast_type": broadcast_type,
                "error_type": type(error).__name__,
                **context,
            },
            exc_info=True,
        )

        try:
            await consumer.send_json(
                {
                    "type": "error",
                    "message": "Failed to deliver message",
                    "error_code": "DELIVERY_FAILED",
                }
            )
        except Exception as send_error:
            logger.warning(f"Failed to send error notification to client: {send_error}")

    @staticmethod
    async def send_to_client(consumer, error_message: str):
        """Send error message to client via WebSocket

        Args:
            consumer: ChatConsumer instance
            error_message: Error message text
        """
        await consumer.send(
            text_data=json.dumps({"type": "error", "data": {"message": error_message}})
        )
