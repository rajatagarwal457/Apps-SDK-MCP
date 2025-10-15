# Order Tracking MCP Server (Python)

This directory contains a Model Context Protocol (MCP) server that exposes an order tracking tool using the TrackingMore API. The server returns real-time shipment tracking data that can be rendered in an interactive widget.

## Prerequisites

- Python 3.10+
- A virtual environment (recommended)
- TrackingMore API key (currently hardcoded in main.py)

## Installation

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run the complete setup

### 1. Serve the widget assets (Terminal 1)

From the repository root:

```bash
pnpm run serve
```

This serves the built widget files on `http://localhost:4444` with CORS enabled.

### 2. Run the MCP server (Terminal 2)

```bash
python main.py
```

Alternatively, using uvicorn directly:

```bash
uvicorn tracking_mcp_server_python.main:app --port 8000
```

This starts a FastAPI server on `http://127.0.0.1:8000` with:
- `GET /mcp` - SSE stream endpoint
- `POST /mcp/messages?sessionId=...` - Message handling endpoint

## Usage

The server exposes one tool: **track_order**

**Parameters:**
- `tracking_number` (string) - The tracking/waybill number
- `courier_code` (string) - Courier service code (e.g., 'ups', 'fedex', 'usps', 'dhl', 'china-post')

**Example:**
```
Track package 1ZH29K250424569535 with UPS
```

The tool returns:
- Human-readable tracking status text
- Full shipment tracking data in `structuredContent`
- Widget metadata pointing to the `order-tracker` widget

## Widget Integration

The server returns tracking data formatted for the `order-tracker` widget to display:
- **Tracking timeline** - All tracking events with timestamps
- **Current status** - Latest shipment status
- **Delivery information** - Expected delivery date, location, etc.

### Widget Assets

The widget uses publicly accessible CDN URLs for ChatGPT integration:

```python
WIDGET_HTML = (
    "<div id=\"order-tracker-root\"></div>\n"
    "<link rel=\"stylesheet\" href=\"https://persistent.oaistatic.com/"
    "ecosystem-built-assets/order-tracker-2d2b.css\">\n"
    "<script type=\"module\" src=\"https://persistent.oaistatic.com/"
    "ecosystem-built-assets/order-tracker-2d2b.js\"></script>"
)
```

**To deploy your own assets:**

1. **Build the widgets** (already done):
   ```bash
   pnpm run build
   ```
   This creates `assets/order-tracker-2d2b.css` and `assets/order-tracker-2d2b.js`

2. **Upload to a public location**. Options:
   - **OpenAI's CDN** (if you have access): Upload to `persistent.oaistatic.com/ecosystem-built-assets/`
   - **Your own CDN**: Cloudflare, AWS S3 + CloudFront, or any static host
   - **GitHub Pages**: Push to a gh-pages branch
   - **Netlify/Vercel**: Deploy the `assets/` folder

3. **Update the URLs** in `main.py:24-27` to point to your hosted assets

**For local testing only:**
- You can temporarily use `http://localhost:4444/order-tracker-2d2b.{css,js}`
- But this won't work with ChatGPT since localhost isn't publicly accessible

## Tracking Data Structure

The `structuredContent` returned to the widget includes:

```json
{
  "tracking_number": "1ZH29K250424569535",
  "courier_code": "ups",
  "tracking_data": {
    "id": "...",
    "tracking_number": "...",
    "courier_code": "...",
    "status": "delivered",
    "substatus": "delivered_001",
    "origin_info": { ... },
    "destination_info": { ... },
    "tracking_detail": [
      {
        "date": "2024-10-11 14:30",
        "status": "Delivered",
        "location": "New York, NY"
      },
      ...
    ],
    "latest_status": { ... }
  }
}
```

See [TrackingMore API documentation](https://www.trackingmore.com/api-doc.html) for complete data structure.

## Supported Couriers

Common courier codes:
- `ups` - UPS
- `fedex` - FedEx
- `usps` - USPS
- `dhl` - DHL
- `china-post` - China Post
- `ontrac` - OnTrac
- And 1000+ more...

See full list: https://www.trackingmore.com/courier-list.html

## Testing with ChatGPT

1. Enable [developer mode](https://platform.openai.com/docs/guides/developer-mode)
2. Expose server with ngrok: `ngrok http 8000`
3. Add connector in ChatGPT Settings > Connectors with URL: `https://<endpoint>.ngrok-free.app/mcp`
4. Test: "Track package 1ZH29K250424569535 with UPS"

## Next Steps

- Create the `order-tracker` widget UI in `src/order-tracker/`
- Move API key to environment variable for security
- Add caching to reduce API calls
- Support multiple tracking numbers in one request
- Add automatic courier detection
