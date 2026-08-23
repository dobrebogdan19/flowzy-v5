"""
FlowzyAI v5.0 - T1 test harness fakes (BACKEND-ROADMAP.md T1, D29)

OpenAIFake replaces `AIService.client` (the `AsyncOpenAI` instance) directly
- not `AIService.chat`. See D29: this is what makes "GPT was never called
during this booking" assertable at the actual network boundary instead of
one layer above it.

CalendarFake replaces the object `get_calendar_service()` returns, the same
seam T0.7/T0.10/T0.6f's own tests already patch
(`app.routers.chat.get_calendar_service`). Its failure modes deliberately
raise distinct exception types (CalendarTimeout / CalendarAuthError /
CalendarServerError) even though every call site in `app/` currently catches
them identically via bare `except Exception` (see D29 and the T1b report's
Finding) - future call sites may distinguish them, and a fake that already
raises realistic types costs nothing today.

T6 (D46): D29's "future call sites may distinguish them" arrived. CalendarAuthError
and CalendarServerError now raise the REAL google.auth.exceptions.RefreshError /
googleapiclient.errors.HttpError (not proxies) - app/services/calendar_service.py's
new retry predicate and categorize_calendar_failure() do isinstance checks against
the real types, so the fake has to raise the real types for those tests to prove
anything. CalendarTimeout is untouched - it already subclassed the real TimeoutError.
"""
from types import SimpleNamespace

from googleapiclient.errors import HttpError
from google.auth.exceptions import RefreshError


class OpenAIScriptExhausted(RuntimeError):
    """Raised when the code under test requests more completions than the
    test scripted. A default reply here would let a test pass while proving
    nothing about call count or content - the same false-positive class D2
    already rejected for SQLite's silent `.with_for_update()` no-op."""


class CalendarTimeout(TimeoutError):
    pass


class CalendarAuthError(RefreshError):
    """T6 (D46): a real RefreshError, retryable=False by default - matches
    what google.oauth2._client._handle_error_response raises for a revoked/
    invalid_grant refresh token (verified against the installed package,
    not assumed). Pass retryable=True to model a transient token-endpoint
    error instead."""
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message, retryable=retryable)


def _fake_http_error(status: int, message: str) -> HttpError:
    """T6 (D46): a real googleapiclient.errors.HttpError - verified this
    constructs and __repr__'s cleanly with a SimpleNamespace resp (HttpError
    only reads resp.status; see D46)."""
    return HttpError(SimpleNamespace(status=status, reason=message), message.encode("utf-8"))


class _FakeCompletions:
    def __init__(self, fake: "OpenAIFake"):
        self._fake = fake

    async def create(self, *, model=None, messages=None, max_tokens=None,
                      temperature=None, **kwargs):
        fake = self._fake
        if len(fake.calls) >= len(fake._script):
            raise OpenAIScriptExhausted(
                f"OpenAIFake script exhausted: {len(fake._script)} canned "
                f"completion(s) provided, request #{len(fake.calls) + 1} "
                f"received. Add another script entry, or fix the code path "
                f"calling GPT an extra time."
            )
        fake.calls.append(messages)
        reply = fake._script[len(fake.calls) - 1]
        return SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content=reply, role="assistant"),
                finish_reason="stop",
            )],
            model=model or "fake-model",
            usage=SimpleNamespace(
                prompt_tokens=10, completion_tokens=10, total_tokens=20,
            ),
        )


class OpenAIFake:
    """Drop-in replacement for `AIService.client` (an `AsyncOpenAI`
    instance). Install via the `openai_fake` fixture, which monkeypatches
    the already-constructed singleton's `.client` attribute - see
    tests/harness/conftest.py."""

    def __init__(self):
        self.calls: list[list[dict]] = []
        self._script: list[str] = []
        self.chat = SimpleNamespace(completions=_FakeCompletions(self))

    def script(self, replies: list[str]) -> "OpenAIFake":
        self._script = list(replies)
        return self

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def __repr__(self):
        return f"<OpenAIFake calls={self.call_count} script_len={len(self._script)}>"


# T2 (S1/S4): the documented default event title/description format, copied
# from app/services/calendar_service.py:444-447 (`title_tpl`/`desc_tpl`
# defaults inside the real `CalendarService.create_event()`). CalendarFake
# replaces CalendarService entirely, so that real method - and its template
# rendering - never runs in a harness test; without reproducing it here,
# "the calendar event title and description match the documented format"
# (T2's own acceptance line) would be unprovable through this fake. Neither
# `sample_client` (tests/conftest.py) nor `demo_professional_en`
# (clients/demo_professional_en/config.json) sets `calendar_config.event_title_template`/
# `event_description_template`, so only the default pair is reproduced -
# a client-configured override is out of scope for T2's four clean-path
# scenarios.
DEFAULT_EVENT_TITLE_TEMPLATE = "{service} - {name}"
DEFAULT_EVENT_DESCRIPTION_TEMPLATE = "Client: {name}\nEmail: {email}\nServiciu: {service}"


class CalendarFake:
    """Drop-in replacement for whatever `get_calendar_service(client)`
    returns. Install via the `calendar_fake` fixture, which monkeypatches
    `app.routers.chat.get_calendar_service` - the same seam the existing
    T0.7/T0.10/T0.6f tests' own `_StubCalendarService` uses."""

    def __init__(self):
        self._mode = "available"
        self._days: list[dict] = []
        self._server_status = 500
        self.events_created: list[dict] = []
        self.events_deleted: list[str] = []
        self._next_event_id = 1
        self.event_title_template = DEFAULT_EVENT_TITLE_TEMPLATE
        self.event_description_template = DEFAULT_EVENT_DESCRIPTION_TEMPLATE
        # T6 (D46): counts every create_event() attempt, including ones that
        # raise - a successful call and a retried-then-failed call both need
        # to be countable so a test can assert "3 attempts" or "1 attempt"
        # against the real @retry decorator, not assume it worked.
        self.create_event_call_count = 0
        # T6 (D46, addition 1 / Shape A): a token dead before any call is
        # even attempted raises nothing anywhere in the real
        # CalendarService - _authenticate() swallows the refresh failure,
        # self.service stays None, and create_event() returns None with no
        # exception (calendar_service.py: "if not self.service: return
        # None"). Deliberately separate from `_mode`/`_maybe_raise()`
        # (which model an exception raised AT a call site) - this models
        # the "nothing was ever raised" shape instead, and only affects
        # create_event(); get_next_available_days()/is_slot_available()
        # are untouched by it, matching production (the availability side
        # of Shape A is a separate, undischarged Finding - see D46 - not
        # something this fake reproduces).
        self._create_event_no_token = False
        # T6.5 (D49): the counterpart to _create_event_no_token, for the
        # AVAILABILITY side - a token dead/missing before any call is
        # attempted. Production: CalendarService.get_busy_slots() now
        # returns None (not []) when self.service is unset, and that None
        # propagates through get_available_slots()/get_next_available_days()/
        # is_slot_available() without raising. Deliberately independent of
        # _create_event_no_token (same reasoning as that flag's own docstring:
        # a test may want to exercise either surface alone, or - matching a
        # real dead token, which affects the one CalendarService instance for
        # its whole lifetime - both at once).
        self._availability_no_token = False

    # --- mode setters, chainable ---

    def set_slots_available(self, days: list[dict]) -> "CalendarFake":
        self._mode = "available"
        self._days = days
        return self

    def set_no_slots(self) -> "CalendarFake":
        self._mode = "available"
        self._days = []
        return self

    def set_timeout(self) -> "CalendarFake":
        self._mode = "timeout"
        return self

    def set_auth_failure(self) -> "CalendarFake":
        self._mode = "auth_failure"
        return self

    def set_server_error(self, status: int = 500) -> "CalendarFake":
        self._mode = "server_error"
        self._server_status = status
        return self

    def set_create_event_no_token(self) -> "CalendarFake":
        """T6 (D46, Shape A): create_event() returns None, no exception -
        availability checks are untouched (still whatever set_slots_available
        configured), matching the production code path where a dead token
        never raises anything, only ever returns falsy."""
        self._create_event_no_token = True
        return self

    def set_availability_no_token(self) -> "CalendarFake":
        """T6.5 (D49, Shape A on the availability side): get_next_available_days()
        and is_slot_available() return None, no exception - the counterpart
        to set_create_event_no_token() above, for the read side instead of
        the write side."""
        self._availability_no_token = True
        return self

    def _maybe_raise(self):
        if self._mode == "timeout":
            raise CalendarTimeout("CalendarFake: simulated Google Calendar timeout")
        if self._mode == "auth_failure":
            raise CalendarAuthError("CalendarFake: simulated Google Calendar auth failure (revoked token)")
        if self._mode == "server_error":
            raise _fake_http_error(
                self._server_status,
                f"CalendarFake: simulated Google Calendar {self._server_status}",
            )

    # --- CalendarService-shaped surface actually called by app/ code ---
    #
    # T6 (D46): NOT symmetric across these three methods, on purpose, and
    # verified against the real CalendarService rather than assumed. Every
    # real call site that reads from Google (get_busy_slots(), the one
    # method both get_next_available_days() and is_slot_available() are
    # built on) already catches HttpError/Exception INTERNALLY and returns
    # [] - a single read never raises for a calendar-originated failure, no
    # matter how the real Google API call fails. create_event() used to do
    # the same (swallow, return None) but T6 changed that specifically - it
    # now re-raises so retry/mark/notify can happen. A fake that raised
    # identically from all three, as an earlier draft of this fake did,
    # would abort the booking one step too early (at the availability
    # re-check, never reaching create_event) - a false positive of exactly
    # the kind this test suite's culture (D2, OpenAIScriptExhausted) exists
    # to prevent. Only "timeout" is realistic to also raise from
    # get_next_available_days(): chat.py wraps that call in its own
    # asyncio.wait_for(timeout=8.0) covering the whole 14-day loop, which
    # can still fire from cumulative slowness even though each individual
    # day's read swallows its own failure - a real, if narrow, surface
    # get_busy_slots() itself can't produce.

    async def get_next_available_days(self, num_days: int = 14,
                                        service_duration_minutes: int | None = None) -> list[dict] | None:
        if self._availability_no_token:
            return None
        if self._mode == "timeout":
            self._maybe_raise()
        return self._days

    async def is_slot_available(self, date_str: str, time_str: str,
                                 calendar_id: str = "primary",
                                 service_duration_minutes: int | None = None) -> bool | None:
        if self._availability_no_token:
            return None
        for day in self._days:
            if day.get("date") == date_str:
                return time_str in day.get("slots", [])
        return False

    async def create_event(self, appointment_data: dict, calendar_id: str = "primary") -> str:
        self.create_event_call_count += 1
        if self._create_event_no_token:
            return None
        self._maybe_raise()
        event_id = f"fake-event-{self._next_event_id}"
        self._next_event_id += 1
        _ph = {
            "name": appointment_data.get("customer_name", ""),
            "email": appointment_data.get("customer_email", "") or "",
            "service": appointment_data.get("service", ""),
        }

        def _fill(template: str) -> str:
            for key, val in _ph.items():
                template = template.replace("{" + key + "}", val)
            return template

        summary = _fill(self.event_title_template)
        description = _fill(self.event_description_template)
        self.events_created.append({
            "event_id": event_id, "summary": summary, "description": description,
            **appointment_data,
        })
        return event_id

    async def delete_event(self, event_id: str, calendar_id: str = "primary") -> bool:
        self._maybe_raise()
        self.events_deleted.append(event_id)
        return True

    @property
    def events_created_count(self) -> int:
        return len(self.events_created)

    def __repr__(self):
        return (
            f"<CalendarFake mode={self._mode!r} days={len(self._days)} "
            f"events_created={self.events_created_count}>"
        )
