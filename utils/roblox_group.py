"""
utils/roblox_group.py — Roblox group management via .ROBLOSECURITY cookie
"""
import aiohttp
import os
from typing import Optional

FACTIONS_GROUP_ID = 127271910
MAIN_GROUP_ID = 1024076883


def _get_cookie() -> str:
    return (os.getenv("ROBLOX_SECURITY_COOKIE") or "").strip()


def _get_group_id() -> int:
    # Explicitly check ROBLOX_FACTIONS_GROUP_ID first, then ROBLOX_GROUP_ID, defaulting to 127271910
    raw = os.getenv("ROBLOX_FACTIONS_GROUP_ID") or os.getenv("ROBLOX_GROUP_ID") or str(FACTIONS_GROUP_ID)
    return int(raw.strip())


def _base_headers() -> dict:
    return {
        "Cookie": f".ROBLOSECURITY={_get_cookie()}",
        "Content-Type": "application/json",
    }


async def get_xcsrf_token(session: aiohttp.ClientSession) -> str:
    """Get a fresh XCSRF token required for POST/DELETE/PATCH requests."""
    async with session.post(
        "https://auth.roblox.com/v2/logout",
        headers=_base_headers(),
    ) as resp:
        return resp.headers.get("x-csrf-token", "")


async def get_roblox_user_id(username: str) -> int | None:
    """Look up a Roblox user ID by username."""
    async with aiohttp.ClientSession() as session:
        async with session.post(
            "https://users.roblox.com/v1/usernames/users",
            json={"usernames": [username], "excludeBannedUsers": False},
            headers={"Content-Type": "application/json"},
        ) as resp:
            if resp.status != 200:
                return None
            data = await resp.json()
            users = data.get("data", [])
            return users[0]["id"] if users else None


async def get_user_group_role(session: aiohttp.ClientSession, user_id: int, group_id: int) -> dict | None:
    """Return the user's role dict in the target group, or None if they aren't in the group."""
    async with session.get(
        f"https://groups.roblox.com/v2/users/{user_id}/groups/roles",
        headers=_base_headers(),
    ) as resp:
        if resp.status != 200:
            return None
        data = await resp.json()
        for entry in data.get("data", []):
            if entry.get("group", {}).get("id") == group_id:
                return entry.get("role")
        return None


async def exile_from_group(roblox_username: str) -> tuple[bool, str]:
    """
    Exile (kick) a user from the Roblox factions group.
    Returns (success, message).
    """
    cookie = _get_cookie()
    if not cookie:
        return False, "ROBLOX_SECURITY_COOKIE is not set."

    group_id = _get_group_id()

    user_id = await get_roblox_user_id(roblox_username)
    if not user_id:
        return False, f"Could not find Roblox user: `{roblox_username}`"

    try:
        async with aiohttp.ClientSession() as session:
            current_role = await get_user_group_role(session, user_id, group_id)
            if not current_role:
                return False, (
                    f"`{roblox_username}` (`{user_id}`) was not found in group `{group_id}`. "
                    f"(Check if `ROBLOX_GROUP_ID` in Railway is set to an old group ID!)"
                )

            token = await get_xcsrf_token(session)
            if not token:
                return False, "Failed to get x-csrf-token — `.ROBLOSECURITY` cookie may be expired or invalid."

            headers = {**_base_headers(), "x-csrf-token": token}

            async with session.delete(
                f"https://groups.roblox.com/v1/groups/{group_id}/users/{user_id}",
                headers=headers,
            ) as resp:
                if resp.status == 200:
                    return True, (
                        f"✅ `{roblox_username}` (was `{current_role.get('name')}`) "
                        f"has been exiled from group `{group_id}`."
                    )

                if "rblx-challenge-id" in resp.headers:
                    return False, (
                        "❌ Roblox triggered a 2-Step Verification / Security Challenge on the bot account. "
                        "Use a Roblox Open Cloud API Key or a bot account without challenge prompts."
                    )

                try:
                    error = await resp.json()
                    msg = error.get("errors", [{}])[0].get("message", f"HTTP {resp.status}")
                except Exception:
                    msg = f"HTTP {resp.status}"

                return False, f"❌ Roblox API error (HTTP {resp.status}, group `{group_id}`): {msg}"

    except Exception as e:
        return False, f"❌ Exception: {str(e)}"


async def resolve_roblox_user(identifier: str) -> tuple[Optional[int], Optional[str]]:
    """Accept either a numeric Roblox user ID or a Roblox username and return (user_id, username)."""
    raw = (identifier or "").strip()
    if not raw:
        return None, None

    async with aiohttp.ClientSession() as session:
        if raw.isdigit():
            uid = int(raw)
            async with session.get(f"https://users.roblox.com/v1/users/{uid}") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return uid, data.get("name", str(uid))
            return None, None

        async with session.post(
            "https://users.roblox.com/v1/usernames/users",
            json={"usernames": [raw], "excludeBannedUsers": False},
            headers={"Content-Type": "application/json"},
        ) as resp:
            if resp.status != 200:
                return None, None
            data = await resp.json()
            users = data.get("data", [])
            if not users:
                return None, None
            return int(users[0]["id"]), users[0]["name"]


async def set_group_rank_by_number(
    roblox_identifier: str,
    target_rank: int,
    group_id: int = MAIN_GROUP_ID,
) -> tuple[bool, str]:
    """
    Set a user's rank in the specified Roblox group by rank number (1-254).
    Accepts either a Roblox username or Roblox user ID.
    """
    cookie = _get_cookie()
    if not cookie:
        return False, "ROBLOX_SECURITY_COOKIE is not set."

    user_id, resolved_name = await resolve_roblox_user(roblox_identifier)
    if not user_id:
        return False, f"Could not find Roblox user `{roblox_identifier}`."

    try:
        async with aiohttp.ClientSession() as session:
            # 1. Verify user is currently in the main group
            current_role = await get_user_group_role(session, user_id, group_id)
            if not current_role:
                return False, f"`{resolved_name}` (`{user_id}`) is not currently in group `{group_id}`."

            # 2. Fetch group roles to map target_rank (e.g., 254) -> Roblox internal roleId
            async with session.get(
                f"https://groups.roblox.com/v1/groups/{group_id}/roles",
                headers=_base_headers(),
            ) as roles_resp:
                if roles_resp.status != 200:
                    return False, f"Failed to fetch roles for group `{group_id}` (HTTP {roles_resp.status})."
                roles_data = await roles_resp.json()

            matched_role = next(
                (r for r in roles_data.get("roles", []) if int(r.get("rank", -1)) == int(target_rank)),
                None,
            )
            if not matched_role:
                return False, f"No role with rank `{target_rank}` exists in group `{group_id}`."

            role_id = int(matched_role["id"])
            role_name = matched_role["name"]

            if int(current_role.get("id", -1)) == role_id:
                return False, f"`{resolved_name}` already holds **{role_name}** (Rank `{target_rank}`)."

            # 3. Get X-CSRF-Token and PATCH the user's roleId
            token = await get_xcsrf_token(session)
            if not token:
                return False, "Failed to get x-csrf-token — `.ROBLOSECURITY` cookie may be expired."

            headers = {**_base_headers(), "x-csrf-token": token}
            async with session.patch(
                f"https://groups.roblox.com/v1/groups/{group_id}/users/{user_id}",
                json={"roleId": role_id},
                headers=headers,
            ) as patch_resp:
                if patch_resp.status == 200:
                    return True, (
                        f"Updated `{resolved_name}` (`{user_id}`) from **{current_role.get('name')}** "
                        f"to **{role_name}** (Rank `{target_rank}`)."
                    )

                if "rblx-challenge-id" in patch_resp.headers:
                    return False, "Roblox triggered a 2-Step Verification challenge on the bot account."

                try:
                    err = await patch_resp.json()
                    msg = err.get("errors", [{}])[0].get("message", f"HTTP {patch_resp.status}")
                except Exception:
                    msg = f"HTTP {patch_resp.status}"

                return False, f"Roblox API error (HTTP {patch_resp.status}): {msg}"

    except Exception as exc:
        return False, f"Exception: {exc}"
