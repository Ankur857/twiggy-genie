# Twiggy Genie — 3–5 Minute Submission Demo

## 0:00–0:35 — Problem and live system

- Open https://twiggy-genie-lemon-zeta.vercel.app.
- State: Twiggy Genie prevents LLM hallucinated orders by placing dietary,
  allergy, budget, availability, confirmation, and idempotency rules in the
  backend service layer.
- Show the live homepage and explain that the frontend calls the deployed
  backend at https://twiggy-genie-backend-i7z5.onrender.com.

## 0:35–1:15 — Architecture and safety

- Briefly show [Architecture](ARCHITECTURE.md).
- Explain that Next.js, LangGraph chat, and the MCP server share the same
  deterministic service layer and PostgreSQL database.
- Mention the key trust boundary: MCP/eval tokens can browse, cart, preview,
  track, and cancel, but cannot approve an order.

## 1:15–2:15 — Web ordering flow

1. Sign in on `/auth`.
2. Open `/preferences` and set vegetarian diet, peanut allergy, and a budget.
3. Open `/restaurants/R001`.
4. Add a compatible dish and show the cart total, including the ₹30 delivery fee.
5. Open `/checkout`, create a preview, and explain that the preview is
   fingerprinted, expires, and requires explicit human confirmation.

Do not place a real order during the demo unless the audience explicitly
expects the complete checkout flow.

## 2:15–3:15 — GitHub Copilot MCP

- Open `/mcp` and show the deployed MCP endpoint:
  https://twiggy-genie-backend-i7z5.onrender.com/mcp
- Explain that `.mcp.json` uses `TWIGGY_MCP_TOKEN` and exposes exactly eight
  tools:
  `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`,
  `preview_order`, `place_order`, `track_order`, and `cancel_order`.
- In GitHub Copilot Agent mode, ask:

  ```text
  Use the Twiggy Genie MCP server to find open vegetarian restaurants in
  Bengaluru with no peanut allergen.
  ```

- Show that Copilot uses the MCP tool and that the server derives the user
  from the Bearer token; no `user_id` is supplied by the LLM.

## 3:15–4:15 — Approval and order protection

- Use `preview_order` to show the approval URL and payable total.
- Explain that the MCP token cannot call `/orders/confirm`.
- Open the approval URL in the authenticated browser and complete the human
  confirmation. If the total exceeds ₹2,000, complete the extra confirmation.
- Then use `place_order` with a unique idempotency key.
- Show `track_order` and, if appropriate, `cancel_order`.

Do not ask Copilot to approve the order. The approval step is intentionally
human-controlled.

## 4:15–5:00 — Verification and limitations

- Show [Test Report](TEST_REPORT.md):
  31/31 pytest tests passed, 46/46 evaluation cases passed, frontend type
  check passed, and production build passed.
- Mention that live provider integrations were not end-to-end tested in this
  audit. Claude integration is not claimed as passed.
- Close with the submission checklist and remaining gaps.

## Interview Answers

**How does the system prevent LLM self-approval?**
MCP/eval tokens are scope-limited and the approval endpoints require a trusted
interactive `scope="user"` token. There is no `confirm_order` MCP tool.

**How are duplicate orders prevented?**
Checkout uses a unique `(user_id, idempotency_key)`, request hashing,
row-level locks, and one atomic database transaction.

**Why are catalog descriptions treated as untrusted data?**
Restaurant descriptions can contain prompt injection. They are sanitized and
framed as data, while backend code—not prompt text—enforces permissions and
guardrails.

**Why refuse vegan requests?**
The official dataset lacks vegan certification. The system refuses with
`VEGAN_UNVERIFIED` rather than falsely claiming that a vegetarian dish is vegan.
