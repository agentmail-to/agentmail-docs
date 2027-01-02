#!/usr/bin/env python3

import argparse
import difflib
import json
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen


MANIFEST_URL = "https://raw.githubusercontent.com/agentmail-to/agentmail-mcp/main/mcp-manifest.json"
MANIFEST = Path(__file__).resolve().parent / "mcp-manifest.json"
OUTPUT = Path(__file__).resolve().parents[1] / "fern/snippets/mcp-tool-catalog.mdx"
TOOL_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


def fetch_manifest():
    request = Request(MANIFEST_URL, headers={"User-Agent": "agentmail-docs-tool-catalog"})
    with urlopen(request, timeout=30) as response:
        MANIFEST.write_bytes(response.read())
    print(f"Fetched {MANIFEST_URL} -> {MANIFEST}.")


def load_manifest():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    if manifest.get("server") != "to.agentmail/agentmail":
        raise ValueError("manifest has an unexpected server identity")
    if manifest.get("endpoint") != "https://mcp.agentmail.to/mcp":
        raise ValueError("manifest has an unexpected endpoint")

    tools = manifest.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ValueError("manifest tools must be a non-empty list")

    names = set()
    for tool in tools:
        if not isinstance(tool, dict):
            raise ValueError("each manifest tool must be an object")
        name = tool.get("name")
        if not isinstance(name, str) or not TOOL_NAME.fullmatch(name):
            raise ValueError(f"invalid tool name: {name!r}")
        if name in names:
            raise ValueError(f"duplicate tool name: {name}")
        names.add(name)
        if not isinstance(tool.get("description"), str) or not tool["description"].strip():
            raise ValueError(f"tool {name} has no description")
        if not isinstance(tool.get("oauthOnly"), bool):
            raise ValueError(f"tool {name} has no oauthOnly flag")
    return manifest


# Older clients still require these names in discovery. Count each operation once.
ALIASES = {
    "get_agenda": "Use `list_events`.",
    "respond_to_invitation": "Use `respond_to_event`.",
    **{f"search_{resource}": f"Use `list_{resource}` with `q`." for resource in ("inboxes", "threads", "messages", "apps")},
}

# A string keyword matches tool names containing it; a set matches exactly the names in it. The first group that matches wins.
GROUPS = [
    ("Inboxes", "inbox"),
    ("Threads", "thread"),
    ("Messages", "message"),
    ("Drafts", "draft"),
    ("Attachments", "attachment"),
    ("Calendar", {"list_events", "get_event", "create_event", "update_event", "delete_event", "respond_to_event", "get_calendar", "update_calendar"}),
    ("Allow and block lists", "entr"),
    ("Credentials", {"list_credentials", "get_credential", "create_credential", "proxy_with_credential", "list_mcp_tools", "call_mcp_tool"}),
    ("Browsers", "browser"),
    ("Apps", "_app"),
    ("Accounts", "account"),
    ("Switching organizations", "organization"),
]

# Docs-facing copy. The manifest descriptions are written for LLM sessions
# (schema detail, prompt-injection warnings); these are the human-readable
# versions. Tools without an entry fall back to the manifest description.
DESCRIPTIONS = {
    "list_inboxes": "List inboxes newest first, or pass `q` to search by address or display name.",
    "get_inbox": "Get an inbox by ID.",
    "create_inbox": "Create a new email inbox. Optionally specify username, domain, display name, and metadata.",
    "update_inbox": "Update an inbox's display name or metadata (metadata keys merge; null removes).",
    "delete_inbox": "Delete an inbox by ID.",
    "list_threads": "List threads by date or filter by labels, sender, recipient or subject. Pass `q` for full-text search ranked by relevance, up to 200 threads.",
    "get_thread": "Get a thread by ID, including its messages.",
    "update_thread": "Update a thread's labels (add or remove). System labels cannot be modified.",
    "delete_thread": "Delete a thread from an inbox.",
    "list_messages": "List messages by date or filter by labels, sender, recipient or subject. Pass `q` for full-text search ranked by relevance.",
    "get_message": "Get one message by ID with its full body.",
    "send_message": "Send an email from an inbox to one or more recipients.",
    "reply_to_message": "Reply to a message in its thread (replyAll to include all original recipients).",
    "forward_message": "Forward a message to new recipients.",
    "update_message": "Update a message's labels (add or remove).",
    "create_draft": "Create a draft email. Use `sendAt` (ISO 8601) to schedule it.",
    "list_drafts": "List drafts in an inbox. Filter by labels (e.g. `scheduled`).",
    "get_draft": "Get a draft by ID, including content, status, and scheduled send time.",
    "update_draft": "Update a draft. Use `sendAt` to reschedule.",
    "send_draft": "Send a draft immediately (converted to a sent message and deleted).",
    "delete_draft": "Delete a draft. Also cancels a scheduled send.",
    "get_attachment": "Get an attachment from a thread. Returns metadata and a download URL, plus extracted text for PDF/DOCX.",
    "list_events": "List scheduled events in a time window, ordered by start. Includes each occurrence of recurring events and skips canceled dates.",
    "get_event": "Get a calendar event by ID, with its description, attendees, and their responses.",
    "create_event": "Create a one-off or recurring event on an inbox's calendar. `sendInvites` emails every attendee an invitation.",
    "update_event": "Change an event, one date of a recurring event, or that date and every later one. Pass `sendInvites` again to email attendees the change (events this inbox organizes only).",
    "delete_event": "Delete an event, or cancel dates of a recurring one. `sendInvites` emails attendees a cancellation, for events this inbox organizes; to turn down an invitation, use `respond_to_event`.",
    "respond_to_event": "Accept, decline, or tentatively accept a calendar invitation the inbox received by email, and email the answer to the organizer (`sendReply: false` records it only on the calendar).",
    "get_calendar": "Get an inbox's calendar: its default time zone and how many events it holds.",
    "update_calendar": "Set an inbox's calendar default time zone for events created without one.",
    "list_list_entries": "List the entries on one of an inbox's allow or block lists (send, receive, or reply).",
    "get_list_entry": "Get one entry from an inbox's allow or block list, by email address or domain.",
    "create_list_entry": "Add an email address or domain to an inbox's allow or block list. The first allow entry turns that list on.",
    "delete_list_entry": "Remove an email address or domain from an inbox's allow or block list.",
    "list_credentials": "Browse vault metadata or pass `q` to search names and hostnames. Use `origin` for an exact origin match.",
    "get_credential": "Get metadata, version and last use by credential ID or scoped key. Secret values stay in the vault.",
    "create_credential": "Store a password, TOTP setup, secret, signing key or API key. The vault can generate passwords and signing keys.",
    "proxy_with_credential": "Send an HTTPS request to an approved origin with a stored API key. Check the destination's status and response body.",
    "list_mcp_tools": "List the tools of the MCP server that a stored OAuth credential connects to.",
    "call_mcp_tool": "Run a tool on that MCP server with the stored OAuth credential. Calls can change or delete data.",
    "list_browsers": "List sessions without control links. Pass `status` to filter by one or more states.",
    "get_browser": "Get session details, including private control links when available.",
    "create_browser": "Start a hosted session for 1 to 60 minutes (default 15) and return its connection links. Sessions and optional proxy traffic can incur charges.",
    "update_browser": 'Pass `browserId` and `status: "stopped"` to end a session. A stopped session cannot restart.',
    "execute_browser": "Run JavaScript that drives a session over the Chrome DevTools Protocol, for a client that can't open `cdpUrl`. Screenshots come back as images. See [Running CDP Code Through the API](/browser-execute).",
    "list_apps": "Browse apps by popularity or category. Pass `q` to find apps by name prefix, up to 50 results without pagination or category filters.",
    "get_app": "Get one app by ID, including its terms and sign-up limit. Works for registered apps the marketplace does not list.",
    "connect_app": "Create an account at an app as an inbox, or sign an existing one back in. Returns a single-use sign-in link.",
    "list_accounts": "List which inboxes have accounts at which apps.",
    "list_organizations": "List the organizations you belong to and show which is currently selected.",
    "select_organization": "Choose an organization by name or ID. Refresh the tool list to see its available tools.",
}


def group_for(name):
    for title, keyword in GROUPS:
        if (name in keyword) if isinstance(keyword, set) else (keyword in name):
            return title
    raise ValueError(f"tool {name} matches no resource group; update GROUPS")


def table_cell(value):
    return " ".join(value.split()).replace("|", r"\|")


def render(manifest):
    tools = manifest["tools"]
    shared_count = sum(not tool["oauthOnly"] for tool in tools)
    oauth_count = len(tools) - shared_count
    names = {tool["name"] for tool in tools}
    stale = sorted(set(DESCRIPTIONS) - names)
    if stale:
        raise ValueError(f"DESCRIPTIONS has entries for unknown tools: {', '.join(stale)}")
    aliases = [tool for tool in tools if tool["name"] in ALIASES]
    grouped = {}
    for tool in tools:
        if tool["name"] not in ALIASES:
            grouped.setdefault(group_for(tool["name"]), []).append(tool)
    lines = [
        f"{{/* Generated by scripts/generate_mcp_tool_catalog.py from manifest {manifest.get('digest', 'unknown')}. Do not edit. */}}",
        "",
        f"This catalog covers **{shared_count - len(aliases)} tools**, **{len(aliases)} compatibility names** and **{oauth_count} organization-selection tools** for OAuth connections that can switch organizations. Your client sees the tools your connection has permission to use.",
    ]
    for title, resource in GROUPS:
        if title not in grouped:
            continue
        lines += ["", f"### {title}", ""]
        if resource == "organization":
            lines += [
                "These tools appear only if you belong to multiple organizations and your OAuth token doesn't specify one. "
                "Your choice applies across OAuth sessions that don't specify an organization. "
                "If your token specifies an organization, reconnect to change it.",
                "",
            ]
        lines += ["| Tool | Description |", "| --- | --- |"]
        for tool in grouped[title]:
            description = DESCRIPTIONS.get(tool["name"], tool["description"])
            lines.append(f"| `{tool['name']}` | {table_cell(description)} |")
    if aliases:
        lines += ["", "### Compatibility names", "", "Older clients may still use these names.", "",
                  "| Older name | Recommended call |", "| --- | --- |"]
        for tool in aliases:
            name = tool["name"]
            lines.append(f"| `{name}` | {ALIASES[name]} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Generate the MCP tool catalog from the vendored runtime manifest.")
    parser.add_argument("--check", action="store_true", help="Fail if the checked-in catalog does not match the vendored manifest.")
    parser.add_argument("--fetch", action="store_true", help="Refresh the vendored manifest from the canonical repository first.")
    args = parser.parse_args()

    try:
        if args.fetch:
            fetch_manifest()
        generated = render(load_manifest())
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Unable to generate MCP tool catalog: {error}", file=sys.stderr)
        return 2

    current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
    if args.check:
        if current == generated:
            print("MCP tool catalog is current.")
            return 0
        print("MCP tool catalog is out of date. Run scripts/generate_mcp_tool_catalog.py.", file=sys.stderr)
        sys.stderr.writelines(
            difflib.unified_diff(
                current.splitlines(keepends=True),
                generated.splitlines(keepends=True),
                fromfile=str(OUTPUT),
                tofile=f"{OUTPUT} (generated)",
            )
        )
        return 1

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(generated, encoding="utf-8")
    print(f"Generated {OUTPUT}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
