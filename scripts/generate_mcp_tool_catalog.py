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


# A string keyword matches tool names containing it; a set matches exactly the names in it. The first group that matches wins.
GROUPS = [
    ("Inboxes", "inbox"),
    ("Threads", "thread"),
    ("Messages", "message"),
    ("Drafts", "draft"),
    ("Attachments", "attachment"),
    ("Calendar", {"get_agenda", "get_event", "create_event", "update_event", "delete_event", "respond_to_invitation", "get_calendar", "update_calendar"}),
    ("Allow and block lists", "entr"),
    ("Agent sign-up", "agent"),
    ("Apps", "_app"),
    ("Accounts", "account"),
    ("AgentMail Labs", "labs"),
    ("Organizations (OAuth sessions only)", "organization"),
]

# Tools the server exposes that the docs don't describe yet (Agent Drive). The catalog and its counts leave them out.
UNLISTED = {"upload_file", "list_files", "get_file", "delete_file"}


# Docs-facing copy. The manifest descriptions are written for LLM sessions
# (schema detail, prompt-injection warnings); these are the human-readable
# versions. Tools without an entry fall back to the manifest description.
DESCRIPTIONS = {
    "list_inboxes": "List email inboxes, paginated.",
    "get_inbox": "Get an inbox by ID.",
    "search_inboxes": "Find inboxes by address or display name, best match first.",
    "create_inbox": "Create a new email inbox. Optionally specify username, domain, display name, and metadata.",
    "update_inbox": "Update an inbox's display name or metadata (metadata keys merge; null removes).",
    "delete_inbox": "Delete an inbox by ID.",
    "list_threads": "List email threads in an inbox. Filter by labels, sender, recipient, subject, or before/after datetime, paginated.",
    "search_threads": "Full-text search threads in an inbox, ranked by relevance (spam/trash excluded).",
    "get_thread": "Get a thread by ID, including its messages.",
    "update_thread": "Update a thread's labels (add or remove). System labels cannot be modified.",
    "delete_thread": "Delete a thread from an inbox.",
    "list_messages": "List message metadata and previews, not full bodies. Paginate; use get_message for content. Field-filtered lists exclude hidden categories.",
    "search_messages": "Full-text search messages, ranked by relevance. Results are metadata and highlights; spam, trash, blocked, and unauthenticated mail are excluded.",
    "get_message": "Get one message by ID with its full body.",
    "send_message": "Send an email from an inbox to one or more recipients.",
    "reply_to_message": "Reply in the same thread. Use replyAll for existing recipients, or explicit to/cc/bcc for recipient changes; do not combine them.",
    "forward_message": "Forward a message to new recipients.",
    "update_message": "Update a message's labels (add or remove).",
    "create_draft": "Create a draft email. Use `sendAt` (ISO 8601) to schedule it.",
    "list_drafts": "List drafts in an inbox. Filter by labels (e.g. `scheduled`).",
    "get_draft": "Get a draft by ID, including content, status, and scheduled send time.",
    "update_draft": "Update a draft. Use `sendAt` to reschedule.",
    "send_draft": "Send a draft immediately (converted to a sent message and deleted).",
    "delete_draft": "Delete a draft. Also cancels a scheduled send.",
    "get_attachment": "Get an attachment from a thread. Returns metadata and a download URL, plus extracted text for PDF/DOCX.",
    "get_agenda": "List what is on an inbox's calendar in a time window: one-off events and each date of recurring events, by start time.",
    "get_event": "Get a calendar event by ID, with its description, attendees, and their responses.",
    "create_event": "Create a one-off or recurring event on an inbox's calendar. `sendInvites` emails every attendee an invitation.",
    "update_event": "Change an event, one date of a recurring event, or that date and every later one. Pass `sendInvites` again to email attendees the change (events this inbox organizes only).",
    "delete_event": "Delete an event, or cancel dates of a recurring one. `sendInvites` emails attendees a cancellation, for events this inbox organizes; to turn down an invitation, use `respond_to_invitation`.",
    "respond_to_invitation": "Accept, decline, or tentatively accept a calendar invitation the inbox received by email, and email the answer to the organizer (`sendReply: false` records it only on the calendar).",
    "get_calendar": "Get an inbox's calendar: its default time zone and how many events it holds.",
    "update_calendar": "Set an inbox's calendar default time zone for events created without one.",
    "list_list_entries": "List the entries on one of an inbox's allow or block lists (send, receive, or reply).",
    "get_list_entry": "Get one entry from an inbox's allow or block list, by email address or domain.",
    "create_list_entry": "Add an email address or domain to an inbox's allow or block list. The first allow entry turns that list on.",
    "delete_list_entry": "Remove an email address or domain from an inbox's allow or block list.",
    "agent_attach_human": "Attach a human to an unverified agent organization and email them a verification code. An organization that signed up without a human email cannot send until one is attached.",
    "agent_verify": "Verify an agent organization with the 6-digit code emailed to its human, lifting the unverified plan's limits.",
    "list_apps": "List the app marketplace: services where your agent can create an account, most popular first.",
    "search_apps": "Find an app in the marketplace by name.",
    "get_app": "Get one app by ID, including its terms and sign-up limit. Works for registered apps the marketplace does not list.",
    "connect_app": "Create an account at an app as an inbox, or sign an existing one back in. Returns a single-use sign-in link.",
    "list_accounts": "List which inboxes have accounts at which apps.",
    "get_labs": "Check whether the organization is in AgentMail Labs, and whether Labs is offered in this deployment.",
    "join_labs": "Join AgentMail Labs for the whole organization. Needs an organization API key with no permissions restriction.",
    "list_organizations": "List the organizations you belong to and show which is currently selected.",
    "select_organization": "Choose which organization your operations target, by name or ID. Persists across sessions.",
}


def group_for(name):
    for title, keyword in GROUPS:
        if (name in keyword) if isinstance(keyword, set) else (keyword in name):
            return title
    raise ValueError(f"tool {name} matches no resource group; update GROUPS")


def table_cell(value):
    return " ".join(value.split()).replace("|", r"\|")


def render(manifest):
    tools = [tool for tool in manifest["tools"] if tool["name"] not in UNLISTED]
    shared_count = sum(not tool["oauthOnly"] for tool in tools)
    oauth_count = len(tools) - shared_count
    names = {tool["name"] for tool in tools}
    stale = sorted(set(DESCRIPTIONS) - names)
    if stale:
        raise ValueError(f"DESCRIPTIONS has entries for unknown tools: {', '.join(stale)}")
    grouped = {}
    for tool in tools:
        grouped.setdefault(group_for(tool["name"]), []).append(tool)
    lines = [
        f"{{/* Generated by scripts/generate_mcp_tool_catalog.py from manifest {manifest.get('digest', 'unknown')}. Do not edit. */}}",
        "",
        f"The server exposes **{shared_count} tools**, grouped by resource. OAuth sessions also receive **{oauth_count} organization-selection tools**.",
    ]
    for title, _ in GROUPS:
        if title not in grouped:
            continue
        lines += ["", f"### {title}", "", "| Tool | Description |", "| --- | --- |"]
        for tool in grouped[title]:
            description = DESCRIPTIONS.get(tool["name"], tool["description"])
            lines.append(f"| `{tool['name']}` | {table_cell(description)} |")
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
