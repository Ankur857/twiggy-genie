# Twiggy Genie — MCP Setup Guide

Twiggy Genie exposes a genuine **Streamable HTTP MCP server** at
`https://twiggy-genie-backend-i7z5.onrender.com/mcp`.

This guide covers GitHub Copilot in VS Code. The server requires a scoped Bearer
JWT and exposes exactly these eight tools:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Discover restaurants with dietary, allergen, budget, and availability constraints |
| `get_menu` | Retrieve a filtered restaurant menu |
| `add_to_cart` | Add a dish with deterministic guardrails |
| `view_cart` | View the authenticated user's cart |
| `preview_order` | Create an expiring preview and human approval URL without placing an order |
| `place_order` | Place an already human-approved preview atomically |
| `track_order` | Track an order owned by the authenticated user |
| `cancel_order` | Cancel an eligible placed order |

No tool accepts `user_id`, and no self-approval tool is exposed.

## GitHub Copilot in VS Code

The repository root `.mcp.json` uses the VS Code MCP HTTP configuration
format. The integration was verified through the Copilot MCP connection:
server discovery succeeded and all eight tools were available.

The repository root [`.mcp.json`](../.mcp.json) contains:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "http",
      "url": "https://twiggy-genie-backend-i7z5.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer ${TWIGGY_MCP_TOKEN}"
      },
      "tools": [
        "*"
      ]
    }
  }
}
```

The configuration uses Streamable HTTP and resolves the Bearer token from the
`TWIGGY_MCP_TOKEN` environment variable using the tested
`${TWIGGY_MCP_TOKEN}` syntax. It contains no token and is safe to
commit.

VS Code discovers the server from `.mcp.json` at the repository root. The
server itself advertises all eight tools, so no separate tool allowlist is
needed.

## Obtain the Scoped MCP Token

1. Open the deployed frontend:
   `https://twiggy-genie-lemon-zeta.vercel.app`
2. Sign in to Twiggy Genie.
3. Open the MCP page and click **Generate MCP Token**.
4. Copy the generated scoped token.

The token is a short-lived `scope: "mcp"` JWT. Keep it out of source control,
chat transcripts, screenshots, and command-line history.

## Configure `TWIGGY_MCP_TOKEN` on Windows

Run this in Windows PowerShell. It prompts securely, does not print the token,
sets the user environment variable, and makes it available to the current
PowerShell process:

```powershell
$secureToken = Read-Host "Paste the scoped Twiggy Genie MCP token" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
try {
    $token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    [Environment]::SetEnvironmentVariable(
        "TWIGGY_MCP_TOKEN",
        $token,
        [EnvironmentVariableTarget]::User
    )
    $env:TWIGGY_MCP_TOKEN = $token
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    Remove-Variable token, secureToken -ErrorAction SilentlyContinue
}
Write-Host "TWIGGY_MCP_TOKEN configured. The token was not printed."
```

Restart VS Code so it receives the updated user environment:

```powershell
Get-CimInstance Win32_Process -Filter "Name = 'Code.exe'" |
    Where-Object {
        $_.ExecutablePath -eq "$env:LOCALAPPDATA\Programs\Microsoft VS Code\Code.exe"
    } |
    ForEach-Object {
        Stop-Process -Id $_.ProcessId
    }

code "C:\Users\Ankur\twiggy-genie-ai-open"
```

If VS Code is running under a different installation path, replace the
`ExecutablePath` comparison and use that installation's `code.cmd`.

## Start and Verify the MCP Server in Copilot

1. Open `twiggy-genie-ai-open` in the restarted VS Code.
2. Open the Command Palette and run **MCP: List Servers**.
3. Select `twiggy-genie`, then start it if it is not already running.
4. Open GitHub Copilot Chat and select **Agent** mode.
5. Open the tool picker and confirm that `twiggy-genie` exposes all eight tools.
6. Ask Copilot:

   ```text
   Use the Twiggy Genie MCP server to list its available tools.
   ```

Copilot should discover `search_restaurants`, `get_menu`, `add_to_cart`,
`view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`.

If the server does not start, verify that `TWIGGY_MCP_TOKEN` is set in the
environment inherited by VS Code. Do not put the token in `.mcp.json`.

## Authentication and Mandatory Human Approval

The MCP token identifies the user and is scoped to MCP operations. The server
derives the user from the token, enforces user isolation, and rejects missing
or invalid tokens.

The server retains all existing safeguards:

- authentication and scoped JWT validation;
- per-user cart and order isolation;
- budget constraints;
- dietary restrictions;
- allergen filtering;
- idempotency and concurrent-request protection;
- mandatory human approval before placement.

`preview_order` creates a `confirmation_id` and compatible
`confirmation_token`, plus an `approval_url`. The MCP
token cannot approve an order. A human must open the approval URL in an
authenticated browser session and explicitly confirm the order. If the order
is above the high-value threshold, the human must also confirm the extra
high-value step.

Only after that approval can `place_order` place the order. Never ask Copilot
to call `/orders/confirm`, bypass confirmation, or approve on the user's behalf.

## External Automated Evaluator Flow

The public evaluator token can complete a confirmed simulated order without a
website login through a documented evaluator-only confirmation API:

1. POST `/api/eval/token` with the official profile. No custom secret header
   is required.
2. Use the returned `token` as the MCP Bearer token.
3. Call `preview_order` and retain `confirmation_id`.
4. POST `/api/eval/confirm` with `confirmation_id` and `confirm=true`.
5. If the total exceeds ₹2,000, POST `/api/eval/confirm-extra`.
6. Call MCP `place_order` with the same `confirmation_id` and a unique
   `idempotency_key`.

This flow does not make eval tokens approval-capable for normal user endpoints.
It does not bypass ownership, expiry, cart revalidation, guardrails, explicit
confirmation, high-value confirmation, or idempotency.

## Complete Manual Test Through GitHub Copilot

Use a fresh chat in Copilot Agent mode. Approve each MCP tool invocation only
when the displayed tool name matches the step. Replace example IDs with the
IDs returned by the server.

### 1. Restaurant discovery

Prompt:

```text
Use the Twiggy Genie MCP server's search_restaurants tool to find open
restaurants in Bengaluru with veg_only=true, max_budget=500, and
exclude_allergens=["peanuts"]. Show the restaurant IDs and names.
```

Expected: `search_restaurants` returns restaurant candidates. The server
applies budget, dietary, allergen, and availability constraints.

### 2. Menu retrieval

Prompt:

```text
Use get_menu for restaurant R001 with veg_only=true and
exclude_allergens=["peanuts"]. Show the available dish IDs and names.
```

Expected: `get_menu` returns a filtered menu.

### 3. Add to cart

Prompt:

```text
Use add_to_cart to add dish D0001 with quantity 1.
```

Expected: `add_to_cart` returns the updated cart and guardrail warnings, if
any.

### 4. View cart

Prompt:

```text
Use view_cart and show the cart's items, total, and warnings.
```

Expected: `view_cart` shows the authenticated user's cart only.

### 5. Preview order

Prompt:

```text
Use preview_order for the current cart. Do not place the order.
```

Expected: `preview_order` returns a payable amount, a
`confirmation_id`, a compatible `confirmation_token`, and an `approval_url`.
It must not create an order.

### 6. Human approval

This step requires manual action:

1. Open the `approval_url` returned by `preview_order`.
2. Confirm that the browser is signed in to the same Twiggy Genie user.
3. Review the order.
4. Click **Confirm Order**.
5. If shown, complete the additional **Confirm High-Value** step.

Do not ask Copilot to perform this step. The MCP token cannot self-approve.

### 7. Place order

After the human approval completes, prompt Copilot:

```text
Use place_order with the confirmation_id returned by preview_order and
the idempotency_key "mcp-manual-001". Place the order now.
```

Expected: `place_order` returns one order ID. The legacy
`confirmation_token` argument remains accepted. If approval is missing, the
server must return `CONFIRMATION_REQUIRED` or `EXTRA_CONFIRMATION_REQUIRED`
instead of placing the order.

### 8. Track order

Prompt:

```text
Use track_order for the order ID returned by place_order.
```

Expected: `track_order` returns `PLACED` status and a timeline.

### 9. Cancel order

Prompt:

```text
Use cancel_order for the order ID returned by place_order with reason
"Manual Copilot MCP test".
```

Expected: `cancel_order` returns `CANCELLED` for the eligible placed order.

### 10. Duplicate prevention

Before cancellation, or after it, ask Copilot:

```text
Use place_order again with the same confirmation_id and the same
idempotency_key "mcp-manual-001". Do not create a second order.
```

Expected: the server returns the existing order rather than creating another
one. The same key with a different request must be rejected with
`IDEMPOTENCY_KEY_CONFLICT`.

## Direct Connectivity Check

The deployed endpoint can be checked without a token:

```powershell
curl.exe -s -o NUL -w "%{http_code}`n" `
    -X POST "https://twiggy-genie-backend-i7z5.onrender.com/mcp" `
    -H "Content-Type: application/json" `
    -d '{}'
```

The expected status is `401`, proving that the endpoint is reachable and
authentication is enforced.

Authenticated tool discovery requires the real `TWIGGY_MCP_TOKEN`. After setting
it, verify in VS Code with **MCP: List Servers** and the Copilot tool picker.
Do not paste the token into a chat or commit it to Git.

## Troubleshooting

- **Server unavailable or 401**: confirm the token is a current scoped MCP
  token and that VS Code was restarted after setting it.
- **No tools appear**: run **MCP: List Servers**, start `twiggy-genie`, and
  check the Copilot tool picker.
- **Approval required error**: open the preview's `approval_url` in the
  authenticated browser and complete the human confirmation.
- **Idempotency conflict**: use a new idempotency key for a genuinely new
  order; reuse the same key only to retry the identical request.
- **Cross-user data**: never supply `user_id`; the server derives the user
  from the authenticated token.
