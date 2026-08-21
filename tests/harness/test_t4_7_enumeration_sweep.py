"""
FlowzyAI v5.0 - T4 item 7 (docs/BACKEND-ROADMAP.md T4)

A sweep over plausible `client_id` values, with no `X-Client-Key` and no
`X-Admin-Key`, must yield nothing - not even a distinguishing status code
between "exists, no key" and "doesn't exist" that an attacker could use to
enumerate real tenants (both cases are already unified as 401 by
`verify_client_key`'s own two branches - "Missing X-Client-Key header" and
"Unknown client_id" both return 401, never 404 vs 401). Includes the 8 real
`clients/` folder ids (would exist as rows once synced) plus a list of
generic guesses.
"""
import pytest
from pathlib import Path

REAL_CLIENT_IDS = sorted(
    p.name for p in (Path(__file__).resolve().parents[2] / "clients").iterdir()
    if p.is_dir()
)

GENERIC_GUESSES = [
    "admin", "test", "client1", "client_1", "demo", "default",
    "salon", "clinic", "business", "acme",
]

ALL_PROBES = REAL_CLIENT_IDS + GENERIC_GUESSES


@pytest.mark.api
@pytest.mark.isolation
@pytest.mark.parametrize("probe_id", ALL_PROBES)
async def test_no_key_appointment_read_yields_nothing(client, two_tenant_clients, probe_id):
    """No X-Client-Key at all - must be 401 for every one of these, real
    client (two_tenant_clients seeds demo_professional/demo_starter as
    actual rows) or not. verify_client_key checks for a missing header
    before it ever queries the DB, so a real tenant id gets the identical
    401 an unknown one does - a caller who knows nothing can't tell which
    ids are real tenants from this response alone."""
    resp = await client.get(f"/api/appointments/{probe_id}")
    assert resp.status_code == 401, (probe_id, resp.status_code, resp.text)
    assert "appointments" not in resp.text


@pytest.mark.api
@pytest.mark.isolation
@pytest.mark.parametrize("probe_id", ALL_PROBES)
async def test_random_key_appointment_read_yields_nothing(client, two_tenant_clients, probe_id):
    """A guessed/random X-Client-Key - real client ids (demo_professional,
    demo_starter, seeded by two_tenant_clients) reject it with 403 (the id
    is real, the key is wrong); every other probe_id here has no row at
    all and gets 401 (no such client) - a distinguishable-but-still-empty
    pair of outcomes, never appointment data either way."""
    resp = await client.get(
        f"/api/appointments/{probe_id}",
        headers={"X-Client-Key": "guessed-not-a-real-key-0000000000"},
    )
    assert resp.status_code in (401, 403), (probe_id, resp.status_code, resp.text)
    assert "appointments" not in resp.text
