"""Handlers that connect accounts on any network, and the last organisation routes.

X signs in, renews and disconnects through its own account service: its adapter's
generic sign-in is the simulator's. Every other network goes through
``AccountConnectService``, which checks the member's right on the workspace.
"""

from __future__ import annotations

from kazsocial.api import common
from kazsocial.api.handlers import _complete_sign_in, _need, dedicated_network_id, network_desk, route
from kazsocial.api.http import ApiError, reply


def _account(account) -> dict:
    """Never the references to what is kept in the vault."""
    return {
        "id": account.id, "workspace_id": account.workspace_id, "network": account.network,
        "external_id": account.external_id, "handle": account.handle,
        "display_name": account.display_name, "status": account.status,
        "connected_at": account.connected_at, "reply_window": account.reply_window,
    }


def _return_address(deps, r, *, required: bool = True) -> str:
    """Only an address of this site: the platform sends the sign-in code there."""
    value = r.text("redirect_uri", 500, required=required)
    if value and not value.startswith(deps.public_origin + "/"):
        raise ApiError(400, "field.redirect_uri")
    return value


def _connected(found):
    """The webhook address and word are shown this once."""
    return reply({"account": _account(found.account), "webhook_address": found.webhook_address,
                  "verify_word": found.verify_word}, 201, secret=True)


def _started(url: str, state: str | None, expires_at):
    found = {"url": url, "expires_at": expires_at}
    if state is not None:
        found["state"] = state
    return reply(found, secret=True)


@route("GET", "networks")
async def networks(deps, r):
    """Drawn by the screen as it stands: a network added later needs no change there."""
    found = await _need(deps, r, "account_connect").offered(r.ctx)
    return reply({"items": [
        {"id": n.id, "title": n.title, "sign_in": n.form.sign_in, "keys": n.form.keys}
        for n in found], "next_cursor": None})


@route("GET", "network-accounts")
async def network_accounts(deps, r):
    service = _need(deps, r, "account_connect")
    found = await service.list_accounts(r.ctx, common.given(r, "workspace_id", required=False))
    return common.paged(r, [_account(item) for item in found])


@route("POST", "networks/{network_id}/accounts/start")
async def start(deps, r):
    workspace = r.uuid_field("workspace_id")
    address = _return_address(deps, r)
    if r.params["network_id"] == dedicated_network_id():
        _network, services = network_desk(deps, r)
        found = await services["accounts"].start_connection(
            r.ctx, workspace, app_id=r.uuid_field("app_id"), redirect_uri=address)
        return _started(found.authorize_url, None, found.expires_at)
    service = _need(deps, r, "account_connect")
    found = await service.start(
        r.ctx, r.params["network_id"], workspace, address, session_id=r.session.id)
    return _started(found.authorization_url, found.state, found.expires_at)


@route("POST", "networks/{network_id}/accounts/finish", secret_body=True)
async def finish(deps, r):
    state, code = r.text("state", 1000), r.text("code", 2000)
    if r.params["network_id"] == dedicated_network_id():
        await _complete_sign_in(deps, r, {"state": state, "code": code})
        return reply({"status": "connected"})
    service = _need(deps, r, "account_connect")
    return _connected(await service.finish(
        r.ctx, r.params["network_id"], r.uuid_field("workspace_id"), state, code,
        session_id=r.session.id))


@route("POST", "networks/{network_id}/accounts/keys", secret_body=True)
async def with_keys(deps, r):
    """For a network with no sign-in page. The keys are taken once, for the vault."""
    if r.params["network_id"] == dedicated_network_id():
        raise ApiError(409, "use_sign_in")
    service = _need(deps, r, "account_connect")
    keys = r.json().get("keys")
    if not isinstance(keys, dict) or not 0 < len(keys) <= 10 or not all(
            isinstance(value, str) and len(value) <= 4096 for value in keys.values()):
        raise ApiError(400, "field.keys")
    return _connected(await service.connect_with_keys(
        r.ctx, r.params["network_id"], r.uuid_field("workspace_id"), keys))


async def _one(deps, r):
    """The account, when this member may see it."""
    service = _need(deps, r, "account_connect")
    wanted = r.id("account_id")
    return common.one(await service.list_accounts(r.ctx), wanted)


@route("POST", "network-accounts/{account_id}/renew", secret_body=True)
async def renew(deps, r):
    """A new token, or the platform's sign-in page again."""
    account = await _one(deps, r)
    if account.network == dedicated_network_id():
        raise ApiError(409, "use_x_accounts")
    token = r.text("token", 4096, required=False)
    address = _return_address(deps, r, required=not token)
    found = await deps.account_connect.renew(
        r.ctx, account.id, token=token, redirect_uri=address, session_id=r.session.id)
    if found is None:
        return reply()
    return _started(found.authorization_url, found.state, found.expires_at)


@route("POST", "network-accounts/{account_id}/disconnect")
async def disconnect(deps, r):
    account = await _one(deps, r)
    if account.network == dedicated_network_id():
        _network, services = network_desk(deps, r)
        return reply(await services["accounts"].disconnect(r.ctx, account.id))
    await deps.account_connect.disconnect(r.ctx, account.id)
    return reply()


@route("GET", "workspaces/{workspace_id}/contents")
async def workspace_contents(deps, r):
    """What goes with the workspace, and what stops its removal."""
    found = await _need(deps, r, "org").workspace_contents(r.ctx, r.id("workspace_id"))
    return reply({"items": found, "next_cursor": None})
