from playwright.async_api import async_playwright
from langchain_community.agent_toolkits import PlayWrightBrowserToolkit
from dotenv import load_dotenv
import os
import requests
from langchain.agents import Tool
from langchain_community.agent_toolkits import FileManagementToolkit
from langchain_community.tools.wikipedia.tool import WikipediaQueryRun
from langchain_experimental.tools import PythonREPLTool
from langchain_community.utilities import GoogleSerperAPIWrapper
from langchain_community.utilities.wikipedia import WikipediaAPIWrapper
import time
from typing import Optional
from urllib.parse import quote_plus
from pydantic import BaseModel, Field
from langchain.tools import StructuredTool



load_dotenv(override=True)
pushover_token = os.getenv("PUSHOVER_TOKEN")
pushover_user = os.getenv("PUSHOVER_USER")
pushover_url = "https://api.pushover.net/1/messages.json"
serper = GoogleSerperAPIWrapper()

async def playwright_tools():
    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch(headless=False)
    toolkit = PlayWrightBrowserToolkit.from_browser(async_browser=browser)
    return toolkit.get_tools(), browser, playwright

def push(text: str):
    """Send a push notification to the user"""
    requests.post(pushover_url, data = {"token": pushover_token, "user": pushover_user, "message": text})
    return "success"

def get_file_tools():
    toolkit = FileManagementToolkit(root_dir="sandbox")
    return toolkit.get_tools()

class GenerateImageArgs(BaseModel):
    prompt: str = Field(description="A detailed natural-language prompt for the image.")
    save_path: str | None = Field(
        default=None,
        description="Optional path (under sandbox/) to save the image, e.g. 'sandbox/images/cat.png'. If omitted, a file will be created automatically."
    )

class GenerateImageArgs(BaseModel):
    prompt: str = Field(description="A detailed natural-language prompt for the image.")
    save_path: Optional[str] = Field(
        default=None,
        description="Optional path (under sandbox/) to save the image, e.g. 'sandbox/images/cat.png'. If omitted, a file will be created automatically."
    )

def _generate_image_pollinations(prompt: str, save_path: Optional[str] = None) -> str:
    """
    Calls Pollinations image endpoint:
      GET https://image.pollinations.ai/prompt/{prompt}
    Saves the image into the sandbox and returns 'saved:<path> | source:<url>'.
    """
    base = "https://image.pollinations.ai/prompt/"
    url = base + quote_plus(prompt)

    # Decide file path (confined to sandbox/)
    if save_path:
        if not save_path.startswith("sandbox/"):
            return "ERROR: save_path must be under 'sandbox/'."
        out_path = save_path
    else:
        ts = int(time.time())
        safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in prompt[:40])
        out_dir = "sandbox/images"
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, f"{safe_name or 'image'}_{ts}.png")

    # Fetch and save
    try:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
    except Exception as e:
        return f"HTTP_ERROR: {e}"

    try:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(resp.content)
    except Exception as e:
        return f"WRITE_ERROR: {e}"

    return f"saved:{out_path} | source:{url}"

def get_pollinations_tool():
    return StructuredTool.from_function(
        name="generate_image",
        description=(
            "Generate an image from a natural-language prompt using Pollinations.ai "
            "(GET https://image.pollinations.ai/prompt/{prompt}). "
            "Returns the saved file path (under sandbox/) and the source URL."
        ),
        args_schema=GenerateImageArgs,
        func=_generate_image_pollinations,
    )


async def other_tools():
    push_tool = Tool(name="send_push_notification", func=push, description="Use this tool when you want to send a push notification")
    file_tools = get_file_tools()

    tool_search =Tool(
        name="search",
        func=serper.run,
        description="Use this tool when you want to get the results of an online web search"
    )

    wikipedia = WikipediaAPIWrapper()
    wiki_tool = WikipediaQueryRun(api_wrapper=wikipedia)

    python_repl = PythonREPLTool()
    pollinations = get_pollinations_tool()
    
    return file_tools + [push_tool, tool_search, python_repl,  wiki_tool, pollinations]

