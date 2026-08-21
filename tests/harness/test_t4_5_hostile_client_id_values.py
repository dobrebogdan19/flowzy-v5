"""
FlowzyAI v5.0 - T4 item 5 (docs/BACKEND-ROADMAP.md T4)

`client_id` lookups (`ClientService.get_client`/`get_active_client`,
`app/auth.py::verify_client_key`) are all plain SQLAlchemy equality
(`Client.client_id == client_id`) against a `String(100)` column - no
normalization, no case-folding, no trimming, no LIKE. That means a
similar-but-different id is a different row or no row at all, never a
fuzzy match onto the real tenant - proven here directly over HTTP rather
than inferred from reading the query. None of these may ever resolve to
`two_tenant_clients`'s real professional tenant, and none may 500.
"""
import pytest

SIMILAR_VALUES = [
    "demo_professional2",
    "demo_professional-2",
    "demo_profession",       # prefix, not exact
    "demo_professionalx",
    "DEMO_PROFESSIONAL",     # casing
    "Demo_Professional",
    "demo_professional ",    # trailing whitespace
    " demo_professional",    # leading whitespace
    "demo_professional%09",  # trailing tab (percent-encoded - httpx rejects a raw tab byte in a URL)
    "demo%5Fprofessional",   # percent-encoded underscore (decodes to real id)
    "..%2Fdemo_professional",           # encoded path traversal
    "demo_professional%2F..%2Fadmin",   # encoded traversal, trailing
    "demo_professional%27%20OR%20%271%27%3D%271",  # SQLi-shaped, pre-encoded
    "a" * 500,                          # very long value
    # NUL byte ("demo_professional%00") - originally excluded from this
    # list (see git history / D43) because it 500'd on Postgres before
    # ever reaching a uniform "never 500" outcome. T4.5 (D44) added
    # validate_client_id_shape(), which now rejects it with 404 before any
    # DB query runs, on both backends - safe to fold back in as an
    # ordinary member of this sweep. The exhaustive per-route/per-backend
    # proof of that fix lives in test_t45_2_client_id_shape_validation.py;
    # this entry just keeps this file's own sweep complete.
    "demo_professional%00",
]


@pytest.mark.api
@pytest.mark.isolation
@pytest.mark.parametrize("bad_id", SIMILAR_VALUES)
async def test_widget_config_never_resolves_to_real_tenant(client, two_tenant_clients, bad_id):
    professional, _starter = two_tenant_clients
    resp = await client.get(f"/api/widget-config/{bad_id}")
    assert resp.status_code != 500, (bad_id, resp.text)
    if resp.status_code == 200:
        # The only legitimate 200 is "demo%5Fprofessional" percent-decoding
        # to the real "demo_professional" - anything else returning 200
        # would mean a hostile value matched a row it shouldn't have.
        assert bad_id == "demo%5Fprofessional", (bad_id, resp.json())
        assert resp.json()["client_id"] == professional.client_id
    else:
        assert resp.status_code == 404, (bad_id, resp.text)


@pytest.mark.api
@pytest.mark.isolation
@pytest.mark.parametrize("bad_id", SIMILAR_VALUES)
async def test_appointment_read_never_resolves_to_real_tenant(client, two_tenant_clients, bad_id):
    professional, _starter = two_tenant_clients
    resp = await client.get(
        f"/api/appointments/{bad_id}",
        headers={"X-Client-Key": professional.api_key},
    )
    assert resp.status_code != 500, (bad_id, resp.text)
    if bad_id == "demo%5Fprofessional":
        # Percent-decodes to the real id, and the caller supplied that
        # real tenant's own key - a legitimate 200 for its own data.
        assert resp.status_code == 200, (bad_id, resp.text)
        assert resp.json()["client_id"] == professional.client_id
    else:
        # Unknown client_id with a key that doesn't belong to it -> 401
        # ("Unknown client_id", app/auth.py/verify_client_key). The two
        # encoded-traversal values never reach that dependency at all -
        # Starlette's own router treats the decoded "/" as a path
        # separator, so nothing matches the single-segment {client_id}
        # route and it 404s before any app code runs. Either way: never
        # 200, never data.
        assert resp.status_code in (401, 404), (bad_id, resp.text)


@pytest.mark.api
@pytest.mark.isolation
@pytest.mark.parametrize("bad_id", SIMILAR_VALUES)
async def test_chat_endpoint_never_resolves_to_real_tenant(client, two_tenant_clients, bad_id):
    professional, _starter = two_tenant_clients
    resp = await client.post(f"/api/chat/{bad_id}", json={"message": "hello"})
    assert resp.status_code != 500, (bad_id, resp.text)
    if bad_id == "demo%5Fprofessional":
        assert resp.status_code == 200, (bad_id, resp.text)
    else:
        assert resp.status_code == 404, (bad_id, resp.text)
