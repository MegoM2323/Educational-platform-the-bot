"""
WebSocket connection state management
"""


class ConnectionState:
    """Connection state constants for WebSocket lifecycle"""

    CONNECTING = "connecting"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
