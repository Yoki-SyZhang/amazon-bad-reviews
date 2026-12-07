# ⑦ Dashboard page "Chat": ask the data in plain English.
#
# Three parts work together; MCP itself is only a protocol, with no language model in it:
#   DeepSeek (LLM)      reads the question, decides which query to run, reads the result, writes the answer
#   MongoDB MCP server  turns Atlas into tools (find, aggregate, ...) and runs them; it does not think
#   this page (client)  starts the server, hands its tools to DeepSeek, passes each tool call to the server and the
#                       result back, until DeepSeek answers
# The server runs locally (Node.js, `npx`), read-only, as the database user amz_chat: it can read products, reviews
# and the four complaint summaries, not the LLM labels (review_labels). What the collections hold and the answer
# rules are in chat_prompt.md, sent to DeepSeek with every question.
# Needs: Node.js; .env with MONGODB_URI_CHAT, MONGODB_DB, DEEPSEEK_API_KEY.
import asyncio
import json
import os
import shutil
import time
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import OpenAI

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")
SERVER = "mongodb-mcp-server@3.3.0"                # a fixed version, so a new release cannot change the tools
TOOLS = ["find", "aggregate", "count", "collection-schema", "list-collections"]   # the server has 20; reading only
FIXED = {"connectionId", "database", "responseBytesLimit"}                         # filled in here, not by DeepSeek
MAX_CALLS = 6
PROMPT = (HERE / "chat_prompt.md").read_text()
EXAMPLES = ["In Health, which 5 brands have the highest share of low-star reviews about bad taste?",
            "What do customers complain about most for product B000BBF4KO? Quote two reviews.",
            "How did the share of shipping complaints in Beauty change from 2021 to 2023?",
            "Find low-star Health reviews of bad-tier products that mention a leak."]


def server():
    """How to start the MCP server. The connection string goes in its environment, never on the command line."""
    env = {"PATH": os.environ["PATH"] + ":/usr/local/bin", "HOME": os.environ["HOME"],
           "MDB_MCP_CONNECTION_STRING": os.environ["MONGODB_URI_CHAT"],
           "MDB_MCP_READ_ONLY": "true", "MDB_MCP_TELEMETRY": "disabled"}
    npx = shutil.which("npx", path=env["PATH"]) or "npx"
    return StdioServerParameters(command=npx, args=["-y", SERVER], env=env)


def for_deepseek(tool):
    """An MCP tool in DeepSeek's (OpenAI's) tools format, without the parameters this page fills in."""
    schema = tool.input_schema
    props = {k: v for k, v in schema.get("properties", {}).items() if k not in FIXED}
    for k, v in props.items():
        if len(json.dumps(v)) > 1500:              # the pipeline's schema spells out every stage: keep it short
            props[k] = {"type": "array", "items": {"type": "object"}, "description": "Aggregation pipeline stages"}
    return {"type": "function", "function": {
        "name": tool.name, "description": tool.description[:1000],
        "parameters": {"type": "object", "properties": props,
                       "required": [r for r in schema.get("required", []) if r not in FIXED]}}}


async def ask(history):
    """Answer the last question in history (a list of {role, content}). Returns (answer, the queries run)."""
    llm = OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com", timeout=120)
    steps = []
    async with stdio_client(server()) as (read, write), ClientSession(read, write) as mcp:
        await mcp.initialize()
        tools = [for_deepseek(t) for t in (await mcp.list_tools()).tools if t.name in TOOLS]
        messages = [{"role": "system", "content": PROMPT}] + history
        while True:
            reply = (await asyncio.to_thread(llm.chat.completions.create, model="deepseek-chat", temperature=0,
                                             messages=messages, tools=tools)).choices[0].message
            if not reply.tool_calls:
                return reply.content, steps
            messages.append({"role": "assistant", "content": reply.content or "",
                             "tool_calls": [c.model_dump() for c in reply.tool_calls]})
            for call in reply.tool_calls:
                args = json.loads(call.function.arguments or "{}")
                if len(steps) >= MAX_CALLS:
                    text = f"Not run: the limit of {MAX_CALLS} queries is reached. Answer with what you have."
                else:
                    t = time.time()
                    res = await mcp.call_tool(call.function.name, {"connectionId": "preconfigured",
                                                                   "database": os.environ["MONGODB_DB"], **args})
                    text = "\n".join(c.text for c in res.content if hasattr(c, "text"))
                    steps.append({"tool": call.function.name, "args": args, "error": res.is_error,
                                  "said": text.split("\n")[0][:200], "secs": time.time() - t})
                messages.append({"role": "tool", "tool_call_id": call.id, "content": text[:20_000]})


def show_steps(steps):
    with st.expander(f"Queries run ({len(steps)})"):
        for i, s in enumerate(steps, 1):
            where = s["args"].get("collection", "")
            st.markdown(f"**{i}. {s['tool']}**" + (f" on `{where}`" if where else "") +
                        f" — {'error: ' if s['error'] else ''}{s['said']} ({s['secs']:.1f} s)")
            st.code(json.dumps({k: v for k, v in s["args"].items() if k != "collection"}, indent=1), language="json")


def render():
    st.title("Ask the data")
    st.markdown(  # what a reader can ask about, not where the data is stored
        "Ask about reviews (**Beauty & Personal Care** and **Health & Household** only), up to **September 2023**. "
        "Low-star = 1 or 2 stars.\n\n"
        "It knows information about products, brands, categories and complaints:\n"
        "- **Products** (with ≥ 100 reviews): subcategory, brand, tier (good / mid / bad within the subcategory), "
        "reviews, low-star rate, and what their low-star reviews complain about.\n"
        "- **Brands** (≥ 500 reviews in a category): number of products, reviews, low-star rate, complaints.\n"
        "- **Categories by month**, since 2001: how many low-star reviews and what they complain about.\n"
        "- **Complaint types**: 12 in Beauty, 14 in Health (not effective, bad smell, shipping problem, ...), and how "
        "reliably each one is measured.\n"
        "- **What customers wrote**: the most helpful reviews of about 10,000 products, searchable by words "
        "(e.g. \"leak\").\n\n"
        "It cannot answer about other categories, sales, prices over time, or total reviews per month. "
        "Each answer lists the queries it ran.")
    chat = st.session_state.setdefault("chat", [])
    for m in chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("steps"):
                show_steps(m["steps"])
    with st.bottom:                                # pinned to the bottom of the page, with or without a chat
        st.caption("Try an example:")              # right above the input box
        cols = st.columns(len(EXAMPLES))
        hits = [q for c, q in zip(cols, EXAMPLES) if c.button(q, width="stretch")]   # draw every button, then look
        left, right = st.columns([9, 1], vertical_alignment="center")
        typed = left.chat_input("Ask about complaints, products, brands or reviews")
        if right.button("Clear chat", width="stretch"):
            chat.clear()
            st.rerun()
    question = typed or (hits[0] if hits else None)
    if not question:
        return
    chat.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("DeepSeek is querying Atlas..."):
            try:
                answer, steps = asyncio.run(ask([{"role": m["role"], "content": m["content"]} for m in chat]))
            except Exception as e:                 # show what failed, keep the page running
                answer, steps = f"Something went wrong: {type(e).__name__}. Try again or rephrase.", []
        st.markdown(answer)
        if steps:
            show_steps(steps)
    chat.append({"role": "assistant", "content": answer, "steps": steps})
    st.rerun()                                     # redraw: the new answer joins the chat, examples stay above the input
