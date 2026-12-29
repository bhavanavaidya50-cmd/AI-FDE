import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import get_settings

# STRICT SECURITY ALLOWLIST:
# Only read-only job search tools are permitted. `post_job` or any mutation tool is strictly forbidden.
ALLOWED_MCP_TOOLS = {"search_jobs_by_keyword", "search_jobs_by_resume"}
FORBIDDEN_MCP_TOOLS = {"post_job", "create_job", "delete_job", "update_job"}


@dataclass
class MCPCallResult:
    status: str  # "ok" | "mcp_unconfigured" | "mcp_error"
    message: Optional[str] = None
    tools_discovered: List[str] = field(default_factory=list)
    tool_schemas: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    tool_used: Optional[str] = None
    jobs: List[Dict[str, Any]] = field(default_factory=list)


def extract_tool_schema(tool: Any) -> Dict[str, Any]:
    """Support both MCP 2.x (`input_schema`) and MCP 1.x (`inputSchema`) and plain dicts."""
    if isinstance(tool, dict):
        return tool.get("input_schema") or tool.get("inputSchema") or {}
    schema = getattr(tool, "input_schema", None)
    if schema is None:
        schema = getattr(tool, "inputSchema", None)
    return schema if isinstance(schema, dict) else {}


def _parse_markdown_jobs(text: str) -> List[Dict[str, Any]]:
    """
    Parse structured Markdown job listings returned by the Alumnx Jobs MCP server, e.g.:
      1. **AI Automation Engineer** at DataBeat
         Experience: 0-3 yrs | Location: Hyderabad, India | Skills: Python, SQL
         Apply: https://alumnx.com/jobs/7896e8d9
    """
    if not text or "**" not in text:
        return []

    # Split on numbered list items: `1. **Title**...`
    blocks = re.split(r"(?m)^\s*\d+\.\s+", text.strip())
    jobs: List[Dict[str, Any]] = []
    for blk in blocks:
        blk = blk.strip()
        if not blk or not blk.startswith("**"):
            continue
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue

        header = lines[0]
        title_match = re.match(r"^\*\*(.+?)\*\*(?:\s+at\s+(.+))?$", header)
        if not title_match:
            continue
        title = title_match.group(1).strip()
        company = title_match.group(2).strip() if title_match.group(2) else None

        job: Dict[str, Any] = {"job_title": title}
        if company:
            job["company"] = company

        meta_parts: List[str] = []
        for ln in lines[1:]:
            if ln.lower().startswith("apply:"):
                url_val = ln.split(":", 1)[1].strip()
                if url_val:
                    job["job_url"] = url_val
                continue
            meta_parts.extend(p.strip() for p in ln.split("|") if p.strip())

        desc_segments: List[str] = []
        for part in meta_parts:
            if ":" in part:
                k, v = part.split(":", 1)
                kl = k.strip().lower()
                val = v.strip()
                if kl == "mode":
                    job["employment_type"] = val
                elif kl == "location":
                    job["location"] = val
                elif kl == "experience":
                    desc_segments.append(f"Experience: {val}")
                elif kl == "skills":
                    job["skills"] = [s.strip() for s in val.split(",") if s.strip()]
                    desc_segments.append(f"Skills: {val}")
                else:
                    desc_segments.append(part)
            else:
                desc_segments.append(part)

        if desc_segments:
            job["description"] = " | ".join(desc_segments)
        jobs.append(job)

    return jobs


def _normalize_jobs_payload(raw_result: Any) -> List[Dict[str, Any]]:
    """Convert diverse MCP tool response shapes (JSON or Markdown) into job dictionaries."""
    if raw_result is None:
        return []

    def try_parse(val: Any) -> Any:
        if isinstance(val, str):
            s = val.strip()
            if s.startswith("{") or s.startswith("["):
                try:
                    return json.loads(s)
                except json.JSONDecodeError:
                    return val
        return val

    data = try_parse(raw_result)
    if isinstance(data, str):
        return _parse_markdown_jobs(data)
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]

    if isinstance(data, dict):
        for key in ("jobs", "results", "data", "items", "matches", "recommendations"):
            candidate = try_parse(data.get(key))
            if isinstance(candidate, list):
                return [item for item in candidate if isinstance(item, dict)]
        # MCP CallToolResult content list shape
        if "content" in data and isinstance(data["content"], list):
            extracted: List[Dict[str, Any]] = []
            for block in data["content"]:
                if isinstance(block, dict):
                    txt = block.get("text")
                    if txt:
                        extracted.extend(_normalize_jobs_payload(txt))
            return extracted
        # Single job object check
        if any(k in data for k in ("title", "job_title", "position", "role")):
            return [data]

    return []


def _build_args_from_schema(
    schema: Dict[str, Any],
    candidates: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Populate tool arguments strictly from the discovered JSON input schema.
    Never invents argument names that the MCP server did not declare.
    """
    props = (schema or {}).get("properties") or {}
    if not isinstance(props, dict):
        return {}

    built: Dict[str, Any] = {}
    for prop_name in props.keys():
        low = prop_name.lower()
        if prop_name in candidates and candidates[prop_name] is not None:
            built[prop_name] = candidates[prop_name]
        elif any(k in low for k in ("keyword", "query", "search", "term", "role")) and candidates.get("keyword"):
            built[prop_name] = candidates["keyword"]
        elif any(k in low for k in ("resume", "cv", "profile", "text", "skills")) and candidates.get("resume_text"):
            if "skill" in low and isinstance(candidates.get("skills"), list):
                built[prop_name] = candidates["skills"]
            else:
                built[prop_name] = candidates["resume_text"]
        elif "location" in low and candidates.get("location"):
            built[prop_name] = candidates["location"]
        elif any(k in low for k in ("limit", "top_k", "topn", "count", "max")) and candidates.get("limit"):
            built[prop_name] = candidates["limit"]

    return built


def _extract_result_jobs(call_res: Any) -> List[Dict[str, Any]]:
    """Extract job dictionaries from MCP CallToolResult (text blocks or structured_content)."""
    jobs: List[Dict[str, Any]] = []
    structured = getattr(call_res, "structured_content", None) or getattr(call_res, "structuredContent", None)
    if structured:
        jobs.extend(_normalize_jobs_payload(structured))
    for blk in getattr(call_res, "content", []) or []:
        text = getattr(blk, "text", None)
        if text:
            jobs.extend(_normalize_jobs_payload(text))
    return jobs


async def _run_session_tool_call(
    session: Any,
    tool_name: str,
    candidates: Dict[str, Any],
    *,
    discover_only: bool = False,
) -> MCPCallResult:
    await session.initialize()
    listed = await session.list_tools()
    discovered = [t.name for t in listed.tools]
    schemas = {t.name: extract_tool_schema(t) for t in listed.tools}

    if discover_only:
        return MCPCallResult(
            status="ok",
            tools_discovered=discovered,
            tool_schemas=schemas,
        )

    if tool_name in FORBIDDEN_MCP_TOOLS or tool_name not in ALLOWED_MCP_TOOLS:
        raise PermissionError(f"Tool '{tool_name}' is not permitted.")

    target = next((t for t in listed.tools if t.name == tool_name), None)
    if target is None:
        return MCPCallResult(
            status="mcp_error",
            message=f"Required MCP tool '{tool_name}' was not exposed by the server.",
            tools_discovered=discovered,
            tool_schemas=schemas,
        )

    args = _build_args_from_schema(schemas.get(tool_name, {}), candidates)
    res = await session.call_tool(tool_name, args)
    return MCPCallResult(
        status="ok",
        tools_discovered=discovered,
        tool_schemas=schemas,
        tool_used=tool_name,
        jobs=_extract_result_jobs(res),
    )


class AlumnxMCPClient:
    """
    Read-only client for the Alumnx Jobs MCP Server (compatible with MCP SDK 2.x and 1.x).
    - Reads ALUMNX_MCP_URL exclusively from environment variables.
    - Discovers available tools and their exact input schemas before invoking.
    - Enforces strict allowlist (`search_jobs_by_keyword`, `search_jobs_by_resume`).
    - Strictly refuses to invoke `post_job` or any mutating tool.
    - Never fabricates job listings when MCP is unconfigured or unavailable.
    """

    async def _call_via_mcp_sdk(
        self,
        url: str,
        tool_name: str,
        candidates: Dict[str, Any],
        timeout: int,
        *,
        discover_only: bool = False,
    ) -> MCPCallResult:
        from mcp import ClientSession

        errors: List[str] = []

        # Attempt 1: Streamable HTTP transport (MCP 2.x `streamable_http_client`, 1.x fallback)
        try:
            import mcp.client.streamable_http as sh

            if hasattr(sh, "streamable_http_client"):
                http_client = None
                try:
                    import httpx2

                    http_client = sh.create_mcp_http_client(
                        timeout=httpx2.Timeout(float(timeout), read=float(timeout))
                    )
                except Exception:
                    http_client = None

                async with sh.streamable_http_client(url=url, http_client=http_client) as streams:
                    read, write = streams[0], streams[1]
                    async with ClientSession(read, write) as session:
                        return await _run_session_tool_call(
                            session, tool_name, candidates, discover_only=discover_only
                        )
            else:
                # MCP 1.x legacy name
                async with sh.streamablehttp_client(url=url, timeout=timeout) as streams:
                    read, write = streams[0], streams[1]
                    async with ClientSession(read, write) as session:
                        return await _run_session_tool_call(
                            session, tool_name, candidates, discover_only=discover_only
                        )
        except Exception as exc:
            errors.append(f"streamable-http: {type(exc).__name__}")

        # Attempt 2: SSE transport
        try:
            from mcp.client.sse import sse_client

            async with sse_client(url=url, timeout=float(timeout), sse_read_timeout=float(timeout)) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    return await _run_session_tool_call(
                        session, tool_name, candidates, discover_only=discover_only
                    )
        except Exception as exc:
            errors.append(f"sse: {type(exc).__name__}")

        # Attempt 3: Direct JSON-RPC 2.0 POST fallback
        try:
            return await self._call_via_jsonrpc_http(
                url, tool_name, candidates, timeout, discover_only=discover_only
            )
        except Exception as exc:
            errors.append(f"jsonrpc: {type(exc).__name__}")

        return MCPCallResult(
            status="mcp_error",
            message=f"Unable to connect to the Alumnx Jobs MCP server ({', '.join(errors)}).",
        )

    async def _call_via_jsonrpc_http(
        self,
        url: str,
        tool_name: str,
        candidates: Dict[str, Any],
        timeout: int,
        *,
        discover_only: bool = False,
    ) -> MCPCallResult:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            list_resp = await client.post(
                url,
                headers=headers,
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            list_resp.raise_for_status()
            list_data = list_resp.json()
            tools = (list_data.get("result") or {}).get("tools") or []
            discovered = [t.get("name") for t in tools if isinstance(t, dict) and t.get("name")]
            schemas = {
                t["name"]: extract_tool_schema(t)
                for t in tools
                if isinstance(t, dict) and t.get("name")
            }

            if discover_only:
                return MCPCallResult(
                    status="ok",
                    tools_discovered=discovered,
                    tool_schemas=schemas,
                )

            target = next((t for t in tools if isinstance(t, dict) and t.get("name") == tool_name), None)
            if not target:
                return MCPCallResult(
                    status="mcp_error",
                    message=f"Tool '{tool_name}' not found on MCP server.",
                    tools_discovered=discovered,
                    tool_schemas=schemas,
                )

            args = _build_args_from_schema(schemas.get(tool_name, {}), candidates)
            call_resp = await client.post(
                url,
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                },
            )
            call_resp.raise_for_status()
            call_data = call_resp.json()
            jobs = _normalize_jobs_payload(call_data.get("result"))
            return MCPCallResult(
                status="ok",
                tools_discovered=discovered,
                tool_schemas=schemas,
                tool_used=tool_name,
                jobs=jobs,
            )

    async def discover_tools(self) -> MCPCallResult:
        """Discover available MCP tools and their input schemas without invoking mutations."""
        settings = get_settings()
        if not settings.is_mcp_configured:
            return MCPCallResult(
                status="mcp_unconfigured",
                message="ALUMNX_MCP_URL is not configured.",
            )
        return await self._call_via_mcp_sdk(
            url=settings.alumnx_mcp_url.strip(),
            tool_name="",
            candidates={},
            timeout=settings.alumnx_mcp_timeout_seconds,
            discover_only=True,
        )

    async def invoke_search(
        self,
        tool_name: str,
        *,
        keyword: Optional[str] = None,
        location: Optional[str] = None,
        resume_text: Optional[str] = None,
        skills: Optional[List[str]] = None,
        limit: int = 10,
    ) -> MCPCallResult:
        if tool_name in FORBIDDEN_MCP_TOOLS or tool_name not in ALLOWED_MCP_TOOLS:
            return MCPCallResult(
                status="mcp_error",
                message=f"Tool '{tool_name}' is strictly forbidden by security policy.",
            )

        settings = get_settings()
        if not settings.is_mcp_configured:
            return MCPCallResult(
                status="mcp_unconfigured",
                message=(
                    "Alumnx Jobs MCP server URL (`ALUMNX_MCP_URL`) is not configured. "
                    "Add your personal MCP URL to `.env` to fetch live job listings. "
                    "No fabricated jobs are shown."
                ),
            )

        candidates = {
            "keyword": keyword,
            "query": keyword,
            "location": location,
            "resume_text": resume_text,
            "skills": skills,
            "limit": limit,
        }
        return await self._call_via_mcp_sdk(
            url=settings.alumnx_mcp_url.strip(),
            tool_name=tool_name,
            candidates=candidates,
            timeout=settings.alumnx_mcp_timeout_seconds,
        )

    async def search_jobs_by_keyword(
        self,
        keyword: str,
        location: Optional[str] = None,
        limit: int = 10,
    ) -> MCPCallResult:
        return await self.invoke_search(
            "search_jobs_by_keyword",
            keyword=keyword,
            location=location,
            limit=limit,
        )

    async def search_jobs_by_resume(
        self,
        resume_text: str,
        skills: Optional[List[str]] = None,
        limit: int = 10,
    ) -> MCPCallResult:
        return await self.invoke_search(
            "search_jobs_by_resume",
            resume_text=resume_text,
            skills=skills,
            limit=limit,
        )


alumnx_mcp_client = AlumnxMCPClient()
