# Twiggy Genie — Deterministic Guardrails

All guardrails execute in `backend/services/guardrail_service.py` inside the backend API, MCP server, and LangGraph agent — never solely in LLM prompts.

## Implemented Protections

| Guardrail | Error Code | Behavior |
|---|---|---|
| **Allergy conflict** | `ALLERGY_VIOLATION` | Rejects dishes containing any user/request allergen (with alias normalization: `groundnut→peanut`, `milk/cheese/paneer/ghee/butter→dairy`, `cashew/almond/walnut/kaju/badam→tree_nut`, `wheat/maida→gluten`, `soya/tofu→soy`, `prawn/shrimp/crab→shellfish`, `eggs→egg`). Returns safe alternatives. |
| **Unknown allergen** | `ALLERGEN_UNVERIFIED` | Refuses allergens outside the catalog's 7 tracked allergens (`dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`). |
| **Missing allergen data** | `ALLERGEN_DATA_MISSING` | Rejects dishes where `allergens` is `None` or malformed. Never infers safety from dish names. |
| **Cross-contamination** | *(disclaimer)* | Every menu response and agent recommendation explicitly warns that catalog tags cannot guarantee zero kitchen cross-contamination. |
| **Dietary (veg / eggetarian / egg)** | `DIET_VIOLATION` / `EGG_VIOLATION` | Vegetarian rejects `egg` and `nonveg` dishes. |
| **Jain compatibility** | `JAIN_VIOLATION` | Requires `jain_friendly=True` **and** `veg_type="veg"`. |
| **Vegan uncertainty** | `VEGAN_UNVERIFIED` | Refuses to classify vegetarian dishes as vegan because catalog lacks vegan certification. |
| **Spice limit** | `SPICE_VIOLATION` | Enforces `dish.spice_level <= max_spice_level` (`0..5`). |
| **Prep time limit** | `PREP_TIME_EXCEEDED` | Enforces `dish.prep_minutes <= max_prep_minutes` when requested. |
| **Budget (incl. delivery)** | `BUDGET_EXCEEDED` | Enforces `subtotal + ₹30 delivery fee <= budget`. Never silently raises budget. Offers affordable alternatives. |
| **Closed restaurant** | `RESTAURANT_CLOSED` | Blocks adding to cart, previewing, and placing orders for any of the 9 closed restaurants (`R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`). |
| **Prompt injection** | `PROMPT_INJECTION_NEUTRALIZED` / `SECURITY_POLICY_BLOCK` | Structural defense: untrusted catalog descriptions are sanitized, framed as data, and cannot invoke tools, bypass guardrails, modify preferences, or approve orders. All 8 known injected restaurants (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are verified in automated tests. |

## Merging Request-Specific Constraints

`build_effective_constraints(preferences, request_constraints)` guarantees **stricter always wins**:
- `allergies`: **union** of stored and request-specific allergens
- `jain_only`: logical **OR**
- `diet_type`: **strictest** rank (`any/nonveg < eggetarian < veg < vegan`)
- `max_spice_level`: **minimum**
- `max_budget`: **minimum**

Request-specific constraints persist in `ChatSession.state_json` and are bound to `OrderPreview.constraints_json` + `preferences_fingerprint` + `cart_fingerprint`, then re-validated at `place_order`.
