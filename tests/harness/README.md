# tests/harness

End-to-end test harness for `POST /api/chat/{client_id}` (BACKEND-ROADMAP.md
T1; shape and design decisions recorded as D29 in `docs/BACKEND-DECISIONS.md`).
This directory has its own `conftest.py` — it does not modify
`tests/conftest.py`, and nothing here affects any test outside this
directory (see that file's own docstring for why).

## The one convention: `.run()` vs `.send()`

`Conversation` (in `conversation.py`) gives you two ways to send turns. Pick
based on whether you need to look at that specific turn:

- **`.run([...])`** — a list of messages, no per-turn inspection needed.
  Use this for the parts of a conversation that are just getting you to the
  interesting turn (or that *are* the happy path and every turn looks the
  same). Reads as a single declarative block.

  ```python
  convo = Conversation(client, sample_client.client_id)
  *_, final = await convo.run([
      "vreau o programare", "Tuns bărbați", "Ion Popescu",
      "ion@test.ro", "marți", "10:00", "da",
  ])
  assert final.data["appointment_created"] is True
  ```

- **`.send(message)`** — one turn, returns its `Turn` immediately. Use this
  the moment you need to assert something about *that* reply, or check
  `booking_state`/GPT call count right after it, before sending the next
  message.

  ```python
  await convo.send("vreau o programare")
  await convo.send("detartraj")
  await convo.send("Ion Popescu")
  turn = await convo.send("cât costă?")

  assert openai_fake.call_count == 1
  assert "150 RON" in turn.message
  state = await convo.booking_state(db_session)
  assert state["awaiting_field"] == "email"
  ```

Both accumulate onto the same `convo.turns` list, so mixing them in one test
is fine — start with `.run()` to get through the boring setup turns, switch
to `.send()` for the turn you actually care about.

**Why this matters:** two ways to do the same thing is the one real cost of
this shape. Sticking to "run for setup, send for the turn under test" keeps
T2/T3's ~20 scenario files reading the same way instead of drifting into
whatever style each session's author reached for first.

## Debugging a failing assertion

`Conversation.__repr__` (and `str()`) renders every turn sent so far as
alternating `user:`/`bot:` lines. Pass `convo` into an assertion message, or
just `print(convo)`, instead of re-running the test with instrumentation:

```python
assert final.data["appointment_created"] is True, convo
```

## Fixtures

- `client`, `db_session`, `db_engine` — override the root `tests/conftest.py`
  fixtures of the same name, parameterized on `FLOWZY_TEST_DB_BACKEND` (see
  below). Everything else (the SMTP fake, the session-teardown engine
  dispose) is inherited unchanged from the root `conftest.py`.
- `openai_fake` — an `OpenAIFake` (see `fakes.py`) installed as
  `AIService.client`. Script it with `.script([reply1, reply2, ...])`;
  asking for more completions than scripted raises
  `OpenAIScriptExhausted` loudly rather than returning a default. Read
  `.call_count` / `.calls` to assert on GPT usage.
- `calendar_fake` — a `CalendarFake` installed in place of
  `get_calendar_service()`'s return value. Switch its mode before sending
  any turn that should hit it: `.set_slots_available(days=[...])`,
  `.set_no_slots()`, `.set_timeout()`, `.set_auth_failure()`,
  `.set_server_error(500)`.
- `sent_emails` — reused as-is from `tests/conftest.py` (D28); not
  redefined here.
- `two_tenant_clients` — `(professional, starter)`, both `Client` rows
  loaded from real `clients/demo_professional` and `clients/demo_starter`
  folder config via `Client.from_config_dict`, not hand-written fixture
  data.

## Backend selection

```
pytest tests/harness -q                                          # SQLite (default)
FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q           # Postgres, port 5433
```

If `FLOWZY_TEST_DB_BACKEND=postgres` is set and the container isn't
reachable, the `db_engine` fixture raises `RuntimeError` at fixture setup —
every test in the run fails loudly with a message naming the connection URL
and the container. It never falls back to SQLite silently; a silent
fallback would make `postgres_only`-marked tests (the row-locking /
double-booking guard, D2) appear to have run when they didn't.

Tests that can only be proven on Postgres (SQLite ignores
`.with_for_update()`) should be marked `@pytest.mark.postgres_only` — they
are skipped, not failed, whenever the backend is SQLite.
