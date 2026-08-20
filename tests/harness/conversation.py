"""
FlowzyAI v5.0 - T1 test harness Conversation/Turn (BACKEND-ROADMAP.md T1, D29)

Convention (see tests/harness/README.md): `.run([...])` for turns you don't
need to inspect individually; `.send(...)` the moment you need to assert
something about one specific reply or the booking state mid-conversation.
Both accumulate onto the same `Conversation.turns` list, so either style can
be mixed freely within one test.
"""
from sqlalchemy import select

from app.models.session import ChatSession
from app.services.session_service import get_booking_state


class Turn:
    """One request/response pair. `index` is 1-based (turn 1 is the first
    message of the conversation) so it matches how a human reading a
    transcript would count turns."""

    def __init__(self, index: int, user_message: str, data: dict, session_id: str):
        self.index = index
        self.user_message = user_message
        self.data = data
        self.session_id = session_id

    @property
    def message(self) -> str:
        """The bot's reply text."""
        return self.data.get("message", "")

    def __repr__(self):
        return f"Turn(#{self.index} user={self.user_message!r} bot={self.message!r})"


class Conversation:
    """Drives POST /api/chat/{client_id} over HTTP, threading session_id
    automatically between turns.

    Every turn is recorded in `.turns`, in order - when an assertion fails
    at turn 6, read `.turns[:5]` (or just `print(convo)` / include `convo`
    in an assertion message) to see every prior reply without re-running the
    test. `str(convo)` / `repr(convo)` render the whole exchange so far as
    alternating user/bot lines.
    """

    def __init__(self, http_client, client_id: str):
        self._client = http_client
        self.client_id = client_id
        self.session_id: str | None = None
        self.turns: list[Turn] = []

    async def send(self, message: str) -> Turn:
        payload = {"message": message}
        if self.session_id:
            payload["session_id"] = self.session_id
        resp = await self._client.post(
            f"/api/chat/{self.client_id}", json=payload
        )
        assert resp.status_code == 200, (
            f"turn {len(self.turns) + 1} ({message!r}) failed with "
            f"{resp.status_code}: {resp.text}\n{self}"
        )
        data = resp.json()
        self.session_id = data["session_id"]
        turn = Turn(len(self.turns) + 1, message, data, self.session_id)
        self.turns.append(turn)
        return turn

    async def run(self, messages: list[str]) -> list[Turn]:
        """Sugar for sending several turns you don't need to inspect
        individually. Returns the list of Turns (also available afterward
        via `.turns`) so a happy-path test can still grab the last one."""
        return [await self.send(m) for m in messages]

    async def booking_state(self, db_session) -> dict:
        result = await db_session.execute(
            select(ChatSession).where(ChatSession.session_id == self.session_id)
        )
        return get_booking_state(result.scalar_one().messages)

    def transcript(self) -> str:
        lines = []
        for turn in self.turns:
            lines.append(f"  [{turn.index}] user: {turn.user_message}")
            lines.append(f"  [{turn.index}] bot:  {turn.message}")
        return "\n".join(lines) if lines else "  (no turns sent)"

    def __repr__(self):
        header = (
            f"<Conversation client={self.client_id!r} "
            f"session={self.session_id!r} turns={len(self.turns)}>"
        )
        return f"{header}\n{self.transcript()}"

    __str__ = __repr__
