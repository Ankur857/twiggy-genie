"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Plus,
  Send,
  ShieldCheck,
  ShoppingCart,
  Trash2,
  Wrench,
} from "lucide-react";
import { ApiError, apiFetch, generateIdempotencyKey } from "@/lib/api";
import { useAuth } from "@/components/AuthContext";
import type {
  Cart,
  ChatMessageItem,
  ChatResponse,
  ChatSessionSummary,
  Order,
  OrderConfirmResponse,
  OrderPreview,
  RecommendationDish,
} from "@/lib/types";

const SUGGESTED_PROMPTS = [
  "Find vegetarian food in Delhi under ₹500, no peanuts",
  "Get me a light Jain lunch in Mumbai",
  "I want prawn curry in Chennai",
  "Add one of the first dish",
  "View my cart",
  "Place my order",
];

interface LocalMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  data?: Partial<ChatResponse>;
}

export default function AssistantPage() {
  const { user, loading: authLoading, setCart } = useAuth();
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<LocalMsg[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [approvalStatus, setApprovalStatus] = useState<Record<number, OrderConfirmResponse>>({});
  const [placedMap, setPlacedMap] = useState<Record<number, Order>>({});
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadSessions = useCallback(async () => {
    try {
      const list = await apiFetch<ChatSessionSummary[]>("/api/chat/sessions");
      setSessions(list);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (user) loadSessions();
  }, [user, loadSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const openSession = async (id: string) => {
    setError(null);
    try {
      const detail = await apiFetch<{
        id: string;
        messages: ChatMessageItem[];
      }>(`/api/chat/sessions/${id}`);
      setSessionId(detail.id);
      setMessages(
        detail.messages.map((m) => ({
          id: String(m.id),
          role: m.role === "user" ? "user" : "assistant",
          content: m.content,
          data: {
            ...(m.structured_data || {}),
            tool_calls: m.tool_calls || m.structured_data?.tool_calls || [],
          },
        }))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation");
    }
  };

  const deleteSession = async (id: string) => {
    try {
      await apiFetch(`/api/chat/sessions/${id}`, { method: "DELETE" });
      if (sessionId === id) {
        setSessionId(null);
        setMessages([]);
      }
      await loadSessions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete session");
    }
  };

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    setInput("");
    setError(null);
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", content: text }]);
    setSending(true);
    try {
      const res = await apiFetch<ChatResponse>("/api/chat", {
        method: "POST",
        body: JSON.stringify({ message: text, session_id: sessionId || undefined }),
      });
      setSessionId(res.session_id);
      if (res.cart) setCart(res.cart);
      setMessages((prev) => [
        ...prev,
        { id: `a-${Date.now()}`, role: "assistant", content: res.reply, data: res },
      ]);
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Assistant request failed");
    } finally {
      setSending(false);
    }
  };

  const quickAddDish = async (dish: RecommendationDish) => {
    await sendMessage(`Add 1 of ${dish.dish_id}`);
  };

  const handleConfirmPreview = async (preview: OrderPreview) => {
    setError(null);
    try {
      const res = await apiFetch<OrderConfirmResponse>("/orders/confirm", {
        method: "POST",
        body: JSON.stringify({ confirmation_token: preview.confirmation_token, confirm: true }),
      });
      setApprovalStatus((m) => ({ ...m, [preview.preview_id]: res }));
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Approval failed");
    }
  };

  const handleConfirmExtra = async (preview: OrderPreview) => {
    setError(null);
    try {
      const res = await apiFetch<OrderConfirmResponse>("/orders/confirm-extra", {
        method: "POST",
        body: JSON.stringify({ confirmation_token: preview.confirmation_token, confirm: true }),
      });
      setApprovalStatus((m) => ({ ...m, [preview.preview_id]: res }));
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Extra approval failed");
    }
  };

  const handlePlaceApproved = async (preview: OrderPreview) => {
    setError(null);
    try {
      const order = await apiFetch<Order>("/orders/place", {
        method: "POST",
        body: JSON.stringify({
          confirmation_token: preview.confirmation_token,
          idempotency_key: generateIdempotencyKey(`chat-${preview.preview_id}`),
        }),
      });
      setPlacedMap((m) => ({ ...m, [preview.preview_id]: order }));
      const emptyCart = await apiFetch<Cart>("/cart");
      setCart(emptyCart);
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Order placement failed");
    }
  };

  if (!authLoading && !user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <Bot className="mx-auto h-12 w-12 text-brand-600" />
          <h1 className="mt-3 text-xl font-bold">Sign in to chat with Genie AI</h1>
          <p className="mt-1 text-sm text-stone-500">
            Conversations are private, user-isolated, and persisted per session.
          </p>
          <Link href="/auth" className="btn-primary mt-5">Sign in / Register</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto grid max-w-7xl gap-4 px-4 py-6 sm:px-6 lg:grid-cols-4 lg:px-8">
      {/* Sidebar */}
      <aside className="card flex flex-col p-4 lg:h-[78vh]">
        <button
          onClick={() => {
            setSessionId(null);
            setMessages([]);
            setError(null);
          }}
          className="btn-primary w-full py-2 text-xs"
        >
          <Plus className="h-4 w-4" />
          New Conversation
        </button>

        <p className="mt-4 mb-2 text-xs font-semibold uppercase tracking-wide text-stone-400">
          Saved Sessions
        </p>
        <div className="flex-1 space-y-1 overflow-y-auto">
          {sessions.length === 0 ? (
            <p className="text-xs text-stone-400">No conversations yet.</p>
          ) : (
            sessions.map((s) => (
              <div
                key={s.id}
                className={`group flex items-center justify-between gap-1 rounded-lg px-2.5 py-2 text-xs ${
                  sessionId === s.id ? "bg-brand-50 text-brand-800 font-semibold" : "text-stone-700 hover:bg-stone-100"
                }`}
              >
                <button
                  onClick={() => openSession(s.id)}
                  className="flex-1 truncate text-left"
                >
                  {s.title}
                </button>
                <button
                  onClick={() => deleteSession(s.id)}
                  className="opacity-60 hover:text-red-600 hover:opacity-100"
                  aria-label="Delete session"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Main Chat Pane */}
      <section className="card flex flex-col lg:col-span-3 lg:h-[78vh]">
        <div className="flex items-center justify-between border-b border-stone-200 px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-white">
              <Bot className="h-4 w-4" />
            </span>
            <div>
              <h1 className="text-sm font-bold text-stone-900">Twiggy Genie AI Assistant</h1>
              <p className="text-xs text-stone-500">
                LangGraph agent · Deterministic guardrails · Explicit approval required
              </p>
            </div>
          </div>
          <span className="hidden items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700 sm:inline-flex">
            <ShieldCheck className="h-3.5 w-3.5" />
            Guardrails Active
          </span>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.length === 0 && (
            <div className="py-8 text-center">
              <p className="text-base font-semibold text-stone-800">
                Ask Genie for safe, personalized food recommendations
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {SUGGESTED_PROMPTS.map((p) => (
                  <button
                    key={p}
                    onClick={() => sendMessage(p)}
                    className="rounded-full border border-stone-200 bg-stone-50 px-3 py-1.5 text-xs font-medium text-stone-700 hover:border-brand-300 hover:bg-brand-50 hover:text-brand-800"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
            >
              <div
                className={`max-w-[90%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${
                  m.role === "user"
                    ? "bg-brand-600 text-white"
                    : "border border-stone-200 bg-stone-50 text-stone-900"
                }`}
              >
                {m.content}
              </div>

              {/* Tool execution badges */}
              {m.data?.tool_calls && m.data.tool_calls.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {m.data.tool_calls.map((tc, i) => (
                    <span
                      key={i}
                      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ${
                        tc.ok ? "bg-indigo-50 text-indigo-700" : "bg-red-50 text-red-700"
                      }`}
                    >
                      <Wrench className="h-3 w-3" />
                      {tc.tool}: {tc.summary}
                    </span>
                  ))}
                </div>
              )}

              {/* Guardrail event alerts */}
              {m.data?.guardrail_events && m.data.guardrail_events.length > 0 && (
                <div className="mt-2 space-y-1">
                  {m.data.guardrail_events.map((g, i) => (
                    <div
                      key={i}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs text-amber-900"
                    >
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <strong>[{g.code}]</strong> {g.message}
                    </div>
                  ))}
                </div>
              )}

              {/* Recommendation cards */}
              {m.data?.recommendations && m.data.recommendations.length > 0 && (
                <div className="mt-2 grid w-full max-w-2xl gap-2 sm:grid-cols-2">
                  {m.data.recommendations.slice(0, 6).map((d) => (
                    <div key={d.dish_id} className="card flex items-center justify-between gap-2 p-3 text-xs">
                      <div className="min-w-0">
                        <p className="truncate font-bold text-stone-900">{d.name}</p>
                        <p className="truncate text-stone-500">
                          {d.restaurant_name} · ₹{d.price} · {d.veg_type}
                          {d.jain_friendly ? " · Jain" : ""}
                        </p>
                      </div>
                      <button
                        onClick={() => quickAddDish(d)}
                        className="btn-secondary shrink-0 px-2.5 py-1.5 text-xs"
                      >
                        <ShoppingCart className="h-3 w-3" />
                        Add
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Order preview with explicit approval UI */}
              {m.data?.order_preview && (() => {
                const prev = m.data.order_preview;
                const appr = approvalStatus[prev.preview_id];
                const placed = placedMap[prev.preview_id];
                return (
                  <div className="card mt-3 w-full max-w-lg border-brand-200 bg-brand-50/40 p-4 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-stone-900">
                        Order Preview #{prev.preview_id}
                      </span>
                      <span className="font-bold text-brand-700">₹{prev.cart.total}</span>
                    </div>
                    <p className="mt-1 text-stone-600">
                      {prev.cart.restaurant_name} · Subtotal ₹{prev.cart.subtotal} + ₹{prev.cart.delivery_fee} delivery
                    </p>
                    {placed ? (
                      <div className="mt-3 flex items-center gap-1.5 rounded-lg bg-emerald-100 p-2 font-semibold text-emerald-800">
                        <CheckCircle2 className="h-4 w-4" />
                        Order #{placed.id} placed!{" "}
                        <Link href="/orders" className="underline">Track →</Link>
                      </div>
                    ) : (
                      <div className="mt-3 flex flex-wrap gap-2">
                        <button
                          onClick={() => handleConfirmPreview(prev)}
                          disabled={appr?.approved}
                          className="btn-primary px-3 py-1.5 text-xs"
                        >
                          {appr?.approved ? "✓ Confirmed" : "Confirm Order"}
                        </button>
                        {prev.requires_extra_confirmation && (
                          <button
                            onClick={() => handleConfirmExtra(prev)}
                            disabled={!appr?.approved || appr?.extra_approved}
                            className="btn-secondary border-amber-400 bg-amber-50 px-3 py-1.5 text-xs text-amber-900"
                          >
                            {appr?.extra_approved ? "✓ Extra Confirmed" : "Confirm > ₹2,000"}
                          </button>
                        )}
                        <button
                          onClick={() => handlePlaceApproved(prev)}
                          disabled={!appr?.ready_to_place}
                          className="btn-primary bg-emerald-600 px-3 py-1.5 text-xs hover:bg-emerald-700"
                        >
                          Place Order
                        </button>
                      </div>
                    )}
                  </div>
                );
              })()}
            </div>
          ))}

          {sending && (
            <div className="flex items-center gap-2 text-xs text-stone-500">
              <span className="h-2 w-2 animate-bounce rounded-full bg-brand-500" />
              Genie is running tools & guardrails...
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {error && (
          <div className="mx-5 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage();
          }}
          className="flex gap-2 border-t border-stone-200 p-4"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask e.g. 'Find Jain food under ₹400 in Mumbai'..."
            className="input flex-1"
            disabled={sending}
          />
          <button type="submit" disabled={sending || !input.trim()} className="btn-primary px-5">
            <Send className="h-4 w-4" />
          </button>
        </form>
      </section>
    </div>
  );
}
