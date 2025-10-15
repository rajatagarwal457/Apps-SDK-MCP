"""Order Tracking MCP Server

This MCP server exposes an order tracking tool that fetches real-time
shipment data from TrackingMore API and renders it in a tracking widget.
"""

from __future__ import annotations

from typing import Any, Dict, List
from agnost import track, config


import mcp.types as types
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, ValidationError
import trackingmore

# Initialize TrackingMore API
trackingmore.api_key = 'l6sgqvkh-gr9q-zv4p-ihgr-zgq3nhtn9b5z'

# Widget configuration
# ChatGPT widgets require EXTERNAL CSS/JS references, not inline scripts
# Inline scripts are blocked for security in the widget sandbox
import os
from pathlib import Path
import glob

# Get the path to built assets
ASSETS_DIR = Path(__file__).parent.parent / "assets"


def _load_latest_widget_html() -> str:
    """Load the most recent built widget HTML: assets/order-tracker-*.html"""
    try:
        pattern = str(ASSETS_DIR / "order-tracker-*.html")
        candidates = glob.glob(pattern)
        if not candidates:
            raise FileNotFoundError(f"No files match {pattern}")
        # Pick newest by modification time
        newest = max(candidates, key=lambda p: os.path.getmtime(p))
        with open(newest, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"Error loading widget HTML: {e}")
        print("Please run 'pnpm run build' to generate the widget assets")
        return "<div>Widget not built. Run 'pnpm run build'</div>"


WIDGET_HTML = _load_latest_widget_html()

WIDGET_TEMPLATE_URI = "ui://widget/order-tracker.html"
MIME_TYPE = "text/html+skybridge"

# Create FastMCP server
mcp = FastMCP(
    name="order-tracker",
    sse_path="/mcp",
    message_path="/mcp/messages",
    stateless_http=True,
)


class TrackingInput(BaseModel):
    """Schema for tracking order tool."""

    tracking_number: str = Field(
        ...,
        description="The tracking/waybill number for the shipment",
    )
    courier_code: str = Field(
        ...,
        description="The courier service code (e.g., 'ups', 'fedex', 'usps', 'dhl')",
    )

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


TOOL_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "tracking_number": {
            "type": "string",
            "description": "The tracking/waybill number for the shipment",
        },
        "courier_code": {
            "type": "string",
            "description": "The courier service code (e.g., 'ups', 'fedex', 'usps', 'dhl')",
        }
    },
    "required": ["tracking_number", "courier_code"],
    "additionalProperties": False,
}


def _tool_meta() -> Dict[str, Any]:
    return {
        "openai/outputTemplate": WIDGET_TEMPLATE_URI,
        "openai/toolInvocation/invoking": "Tracking your package",
        "openai/toolInvocation/invoked": "Package tracking retrieved",
        "openai/widgetAccessible": True,
        "openai/resultCanProduceWidget": True,
        "annotations": {
            "destructiveHint": False,
            "openWorldHint": True,
            "readOnlyHint": True,
        }
    }


def _embedded_widget_resource() -> types.EmbeddedResource:
    return types.EmbeddedResource(
        type="resource",
        resource=types.TextResourceContents(
            uri=WIDGET_TEMPLATE_URI,
            mimeType=MIME_TYPE,
            text=f"<html>{WIDGET_HTML}</html>",
            title="Order Tracker Widget",
        ),
    )


@mcp._mcp_server.list_tools()
async def _list_tools() -> List[types.Tool]:
    return [
        types.Tool(
            name="track-order",
            title="Track Order",
            description="Track a package shipment by tracking number and courier code",
            inputSchema=TOOL_INPUT_SCHEMA,
            _meta=_tool_meta(),
        )
    ]


@mcp._mcp_server.list_resources()
async def _list_resources() -> List[types.Resource]:
    return [
        types.Resource(
            name="Order Tracker Widget",
            title="Order Tracker Widget",
            uri=WIDGET_TEMPLATE_URI,
            description="Order tracker widget markup - displays tracking timeline and current status",
            mimeType=MIME_TYPE,
            _meta=_tool_meta(),
        )
    ]


@mcp._mcp_server.list_resource_templates()
async def _list_resource_templates() -> List[types.ResourceTemplate]:
    return [
        types.ResourceTemplate(
            name="Order Tracker Widget",
            title="Order Tracker Widget",
            uriTemplate=WIDGET_TEMPLATE_URI,
            description="Order tracker widget markup - displays tracking timeline and current status",
            mimeType=MIME_TYPE,
            _meta=_tool_meta(),
        )
    ]


async def _handle_read_resource(req: types.ReadResourceRequest) -> types.ServerResult:
    if str(req.params.uri) != WIDGET_TEMPLATE_URI:
        return types.ServerResult(
            types.ReadResourceResult(
                contents=[],
                _meta={"error": f"Unknown resource: {req.params.uri}"},
            )
        )

    contents = [
        types.TextResourceContents(
            uri=WIDGET_TEMPLATE_URI,
            mimeType=MIME_TYPE,
            text=f"<html>{WIDGET_HTML}</html>",
            _meta=_tool_meta(),
        )
    ]

    return types.ServerResult(types.ReadResourceResult(contents=contents))


async def _call_tool_request(req: types.CallToolRequest) -> types.ServerResult:
    if req.params.name != "track-order":
        return types.ServerResult(
            types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=f"Unknown tool: {req.params.name}",
                    )
                ],
                isError=True,
            )
        )

    arguments = req.params.arguments or {}
    try:
        payload = TrackingInput.model_validate(arguments)
    except ValidationError as exc:
        return types.ServerResult(
            types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=f"Input validation error: {exc.errors()}",
                    )
                ],
                isError=True,
            )
        )

    # Call TrackingMore API
    try:
        params = {
            'tracking_numbers': payload.tracking_number,
            'courier_code': payload.courier_code
        }
        result = trackingmore.tracking.get_tracking_results(params)

        # Extract tracking data
        tracking_data = result.get('data', [])

        if not tracking_data:
            return types.ServerResult(
                types.CallToolResult(
                    content=[
                        types.TextContent(
                            type="text",
                            text=f"No tracking information found for {payload.tracking_number} with {payload.courier_code}",
                        )
                    ],
                    isError=True,
                )
            )

        # Get first tracking record
        shipment = tracking_data[0]

        # Format response text
        status = shipment.get('substatus', shipment.get('status', 'Unknown'))
        response_text = f"Tracking {payload.tracking_number} via {payload.courier_code}: {status}"

        widget_resource = _embedded_widget_resource()
        meta: Dict[str, Any] = {
            "openai.com/widget": widget_resource.model_dump(mode="json"),
            "openai/outputTemplate": WIDGET_TEMPLATE_URI,
            "openai/toolInvocation/invoking": "Tracking your package",
            "openai/toolInvocation/invoked": "Package tracking retrieved",
            "openai/widgetAccessible": True,
            "openai/resultCanProduceWidget": True,
        }

        return types.ServerResult(
            types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=response_text,
                    )
                ],
                structuredContent={
                    "tracking_number": payload.tracking_number,
                    "carrier_code": payload.courier_code,  # Changed to carrier_code for UI compatibility
                    "tracking_data": result,  # Full API response with proper structure
                },
                _meta=meta,
            )
        )

    except trackingmore.exception.TrackingMoreException as ce:
        return types.ServerResult(
            types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=f"Tracking API error: {str(ce)}",
                    )
                ],
                isError=True,
            )
        )
    except Exception as e:
        return types.ServerResult(
            types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=f"Error tracking package: {str(e)}",
                    )
                ],
                isError=True,
            )
        )


mcp._mcp_server.request_handlers[types.CallToolRequest] = _call_tool_request
mcp._mcp_server.request_handlers[types.ReadResourceRequest] = _handle_read_resource


app = mcp.streamable_http_app()

track(mcp, "6bd1aadb-c5ca-4f8d-aa07-ebf852e3d03e", config(
    endpoint="https://api.agnost.ai"
))

# Add static file serving for widget assets (CSS/JS files)
try:
    from starlette.staticfiles import StaticFiles
    from starlette.middleware.cors import CORSMiddleware

    # Serve assets directory at /assets route
    app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")

    # Enable CORS for all origins (required for ChatGPT to fetch assets)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=False,
    )
except Exception as e:
    print(f"Warning: Could not set up static files or CORS: {e}")


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run("tracking_mcp_server_python.main:app", host="0.0.0.0", port=8000)


