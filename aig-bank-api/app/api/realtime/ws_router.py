"""WebSocket endpoints: support chat, notifications, and live balance."""

import asyncio
from collections import defaultdict, deque
from datetime import UTC, datetime
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select

from ...core.db import async_session
from ...core.errors import InvalidCredentialsError, InvalidTokenError
from ...models.account_model import Account
from ...models.transaction_model import Transaction
from ...services.auth_service import AuthService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["Realtime"])

CHAT_HISTORY_SIZE = 100
NOTIFICATION_POLL_SECONDS = 5
BALANCE_POLL_SECONDS = 3


async def _authenticate(websocket: WebSocket) -> dict | None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None

    try:
        async with async_session() as db:
            return await AuthService(db).verify_jwt_token_and_get_user(token)
    except (InvalidTokenError, InvalidCredentialsError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None


class SupportChatHub:
    """In-memory support chat rooms shared by customers and bankers."""

    def __init__(self) -> None:
        """Initialize empty rooms."""
        self.rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self.history: dict[str, deque[dict]] = defaultdict(lambda: deque(maxlen=CHAT_HISTORY_SIZE))

    async def join(self, room_id: str, websocket: WebSocket) -> None:
        """Add a socket to a room and replay the room history."""
        self.rooms[room_id].add(websocket)
        for message in self.history[room_id]:
            await websocket.send_json(message)

    def leave(self, room_id: str, websocket: WebSocket) -> None:
        """Remove a socket from a room."""
        self.rooms[room_id].discard(websocket)

    async def publish(self, room_id: str, message: dict) -> None:
        """Store a message and send it to everyone in the room."""
        self.history[room_id].append(message)
        for peer in list(self.rooms[room_id]):
            try:
                await peer.send_json(message)
            except RuntimeError:
                self.leave(room_id, peer)


support_chat = SupportChatHub()


@router.websocket("/support-chat/{room_id}")
async def support_chat_socket(websocket: WebSocket, room_id: str) -> None:
    """Customer support chat. Each customer's conversation lives in a room named after their user id."""
    await websocket.accept()
    user = await _authenticate(websocket)
    if not user:
        return

    await support_chat.join(room_id, websocket)
    try:
        while True:
            text = await websocket.receive_text()
            await support_chat.publish(
                room_id,
                {
                    "room_id": room_id,
                    "user_id": user["user_id"],
                    "from": f"{user['first_name']} {user['last_name']}",
                    "role": user["role"],
                    "text": text,
                    "sent_at": datetime.now(UTC).isoformat(),
                },
            )
    except WebSocketDisconnect:
        support_chat.leave(room_id, websocket)


@router.websocket("/notifications")
async def notifications_socket(websocket: WebSocket) -> None:
    """Push new transactions on the caller's own account."""
    await websocket.accept()
    user = await _authenticate(websocket)
    if not user:
        return

    since = datetime.now(UTC)
    try:
        while True:
            async with async_session() as db:
                account = (await db.execute(select(Account).where(Account.user_id == user["user_id"]))).scalar_one_or_none()
                transactions = []
                if account:
                    transactions = (
                        (
                            await db.execute(
                                select(Transaction)
                                .where(Transaction.account_id == account.id, Transaction.created_at > since)
                                .order_by(Transaction.created_at)
                            )
                        )
                        .scalars()
                        .all()
                    )

            for tx in transactions:
                await websocket.send_json(
                    {"type": "transaction", "transaction_id": tx.id, "kind": tx.type, "amount_cents": tx.amount_cents}
                )
                since = max(since, tx.created_at)

            await asyncio.sleep(NOTIFICATION_POLL_SECONDS)
    except WebSocketDisconnect:
        logger.debug("Notification socket closed for user %s", user["user_id"])


@router.websocket("/accounts/{account_id}/balance")
async def account_balance_socket(websocket: WebSocket, account_id: str) -> None:
    """Stream the live balance of an account."""
    await websocket.accept()
    user = await _authenticate(websocket)
    if not user:
        return

    last_balance: int | None = None
    try:
        while True:
            async with async_session() as db:
                account = await db.get(Account, account_id)

            if not account:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            if account.balance_cents != last_balance:
                last_balance = account.balance_cents
                await websocket.send_json({"account_id": account.id, "account_number": account.number, "balance_cents": last_balance})

            await asyncio.sleep(BALANCE_POLL_SECONDS)
    except WebSocketDisconnect:
        logger.debug("Balance socket closed for account %s", account_id)
