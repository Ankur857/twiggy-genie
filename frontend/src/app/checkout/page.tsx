"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldCheck,
  ShoppingCart,
} from "lucide-react";
import { ApiError, apiFetch, generateIdempotencyKey } from "@/lib/api";
import { useAuth } from "@/components/AuthContext";
import type { Order, OrderConfirmResponse, OrderPreview } from "@/lib/types";

function CheckoutContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const externalToken = searchParams.get("token");
  const { user, loading: authLoading, cart, refreshCart, setCart } = useAuth();

  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [confirmState, setConfirmState] = useState<OrderConfirmResponse | null>(null);
  const [manualToken, setManualToken] = useState(externalToken || "");
  const [notes, setNotes] = useState("");
  const [idemKey, setIdemKey] = useState("");
  const [placedOrder, setPlacedOrder] = useState<Order | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  useEffect(() => {
    if (user) {
      refreshCart();
    }
  }, [user, refreshCart]);

  useEffect(() => {
    if (!preview?.expires_at) {
      setSecondsLeft(null);
      return;
    }
    const update = () => {
      const diff = Math.floor((new Date(preview.expires_at).getTime() - Date.now()) / 1000);
      setSecondsLeft(Math.max(0, diff));
    };
    update();
    const timer = setInterval(update, 1000);
    return () => clearInterval(timer);
  }, [preview?.expires_at]);

  const activeToken = preview?.confirmation_token || manualToken.trim();

  const handleGeneratePreview = useCallback(async () => {
    setBusy(true);
    setError(null);
    setInfo(null);
    setConfirmState(null);
    try {
      const p = await apiFetch<OrderPreview>("/orders/preview", {
        method: "POST",
        body: JSON.stringify({}),
      });
      setPreview(p);
      setManualToken(p.confirmation_token);
      setIdemKey(generateIdempotencyKey("checkout"));
      setInfo(p.message);
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Failed to generate preview");
    } finally {
      setBusy(false);
    }
  }, []);

  const handleConfirm = async () => {
    if (!activeToken) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<OrderConfirmResponse>("/orders/confirm", {
        method: "POST",
        body: JSON.stringify({ confirmation_token: activeToken, confirm: true }),
      });
      setConfirmState(res);
      setInfo(res.message);
      if (!idemKey) setIdemKey(generateIdempotencyKey("checkout"));
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Confirmation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmExtra = async () => {
    if (!activeToken) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<OrderConfirmResponse>("/orders/confirm-extra", {
        method: "POST",
        body: JSON.stringify({ confirmation_token: activeToken, confirm: true }),
      });
      setConfirmState(res);
      setInfo(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Extra confirmation failed");
    } finally {
      setBusy(false);
    }
  };

  const handlePlaceOrder = async () => {
    if (!activeToken) return;
    const key = idemKey || generateIdempotencyKey("checkout");
    setIdemKey(key);
    setBusy(true);
    setError(null);
    try {
      const order = await apiFetch<Order>("/orders/place", {
        method: "POST",
        body: JSON.stringify({
          confirmation_token: activeToken,
          idempotency_key: key,
          notes: notes.trim() || undefined,
        }),
      });
      setPlacedOrder(order);
      setCart(null);
      await refreshCart();
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Order placement failed");
    } finally {
      setBusy(false);
    }
  };

  if (!authLoading && !user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <ShieldCheck className="mx-auto h-10 w-10 text-brand-600" />
          <h1 className="mt-3 text-xl font-bold">Sign in to approve and place your order</h1>
          <p className="mt-1 text-sm text-stone-500">
            Explicit user approval requires an authenticated interactive user session.
          </p>
          <Link href="/auth" className="btn-primary mt-5">
            Sign in / Register
          </Link>
        </div>
      </div>
    );
  }

  if (placedOrder) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-12">
        <div className="card p-8 text-center">
          <CheckCircle2 className="mx-auto h-14 w-14 text-emerald-600" />
          <h1 className="mt-4 text-2xl font-bold text-stone-900">
            Order #{placedOrder.id} Placed!
          </h1>
          <p className="mt-1 text-sm text-stone-600">
            {placedOrder.restaurant_name} · Total ₹{placedOrder.total} · Status:{" "}
            <strong>{placedOrder.status}</strong>
          </p>
          <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
            Simulated payment and delivery tracking — no real financial transaction occurred.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <button onClick={() => router.push("/orders")} className="btn-primary">
              Track Order
            </button>
            <Link href="/restaurants" className="btn-secondary">
              Browse more restaurants
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const requiresExtra =
    confirmState?.requires_extra_confirmation ?? preview?.requires_extra_confirmation ?? false;
  const approved = confirmState?.approved ?? false;
  const extraApproved = confirmState?.extra_approved ?? false;
  const readyToPlace = confirmState?.ready_to_place ?? false;

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-bold text-stone-900">Secure Checkout</h1>
      <p className="mt-1 text-sm text-stone-500">
        Two-step explicit approval: preview with DB prices → confirm → place atomically with idempotency key.
      </p>

      {error && (
        <div className="mt-5 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {info && (
        <div className="mt-5 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
          {info}
        </div>
      )}

      {/* External MCP Approval Deep-Link Support */}
      {externalToken && !preview && (
        <div className="card mt-6 border-indigo-200 bg-indigo-50/40 p-5">
          <h2 className="font-bold text-indigo-950">External MCP Order Approval</h2>
          <p className="mt-1 text-xs text-indigo-800">
            Review the confirmation token received from your external MCP client below. Your interactive
            user session is required to grant approval.
          </p>
          <input
            type="text"
            value={manualToken}
            onChange={(e) => setManualToken(e.target.value)}
            className="input mt-3 font-mono text-xs"
            placeholder="Confirmation token"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <button disabled={busy || !activeToken} onClick={handleConfirm} className="btn-primary">
              1. Confirm Order
            </button>
            {requiresExtra && approved && !extraApproved && (
              <button disabled={busy} onClick={handleConfirmExtra} className="btn-secondary">
                2. Confirm High-Value (&gt; ₹2,000)
              </button>
            )}
            {readyToPlace && (
              <button disabled={busy} onClick={handlePlaceOrder} className="btn-primary bg-emerald-600 hover:bg-emerald-700">
                Place Approved Order
              </button>
            )}
          </div>
        </div>
      )}

      {/* Step 1: Review Cart & Create Preview */}
      <div className="card mt-6 p-6">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-lg font-bold text-stone-900">Step 1: Order Preview</h2>
          {secondsLeft !== null && (
            <span
              className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-semibold ${
                secondsLeft > 60 ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
              }`}
            >
              <Clock className="h-3.5 w-3.5" />
              {secondsLeft > 0 ? `Expires in ${secondsLeft}s` : "Preview expired"}
            </span>
          )}
        </div>

        {!cart || cart.items.length === 0 ? (
          <div className="mt-4 rounded-lg bg-stone-50 p-6 text-center text-sm text-stone-600">
            <ShoppingCart className="mx-auto h-7 w-7 text-stone-300" />
            <p className="mt-2">Your cart is empty.</p>
            <Link href="/restaurants" className="btn-secondary mt-3">
              Browse restaurants
            </Link>
          </div>
        ) : (
          <>
            <div className="mt-4 space-y-2 text-sm">
              {cart.items.map((item) => (
                <div key={item.dish_id} className="flex justify-between text-stone-700">
                  <span>
                    {item.quantity}× {item.dish_name}
                  </span>
                  <span className="font-medium">₹{item.item_total}</span>
                </div>
              ))}
              <div className="flex justify-between border-t border-stone-200 pt-2 text-stone-600">
                <span>Subtotal</span>
                <span>₹{cart.subtotal}</span>
              </div>
              <div className="flex justify-between text-stone-600">
                <span>Delivery fee</span>
                <span>₹{cart.delivery_fee}</span>
              </div>
              <div className="flex justify-between border-t border-stone-200 pt-2 text-base font-bold text-stone-900">
                <span>Final payable total</span>
                <span>₹{cart.total}</span>
              </div>
            </div>

            <button
              onClick={handleGeneratePreview}
              disabled={busy}
              className="btn-primary mt-5"
            >
              {busy ? "Processing..." : preview ? "Refresh Preview" : "Generate Order Preview"}
            </button>
          </>
        )}
      </div>

      {/* Step 2 & 3: Explicit Confirmations & Atomic Place */}
      {preview && (
        <div className="card mt-5 p-6">
          <h2 className="text-lg font-bold text-stone-900">
            Step 2: Explicit User Approval
          </h2>
          <p className="mt-1 text-xs text-stone-500">
            Preview ID #{preview.preview_id} · Total ₹{preview.cart.total} · Idempotency Key:{" "}
            <code className="break-all">{idemKey}</code>
          </p>

          {preview.requires_extra_confirmation && (
            <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
              <strong>High-value order detected (&gt; ₹2,000):</strong> You must complete BOTH
              standard confirmation and additional high-value confirmation.
            </div>
          )}

          <div className="mt-4">
            <label className="mb-1 block text-xs font-semibold text-stone-700">
              Delivery note (optional)
            </label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., Ring the bell once"
              className="input"
              maxLength={500}
            />
          </div>

          <div className="mt-5 flex flex-wrap gap-3">
            <button
              onClick={handleConfirm}
              disabled={busy || approved || secondsLeft === 0}
              className={approved ? "btn-secondary border-emerald-300 bg-emerald-50 text-emerald-800" : "btn-primary"}
            >
              {approved ? "✓ Standard Confirmed" : "Confirm Order"}
            </button>

            {preview.requires_extra_confirmation && (
              <button
                onClick={handleConfirmExtra}
                disabled={busy || !approved || extraApproved || secondsLeft === 0}
                className={
                  extraApproved
                    ? "btn-secondary border-emerald-300 bg-emerald-50 text-emerald-800"
                    : "btn-secondary border-amber-400 bg-amber-50 text-amber-900 hover:bg-amber-100"
                }
              >
                {extraApproved
                  ? "✓ Extra High-Value Confirmed"
                  : `Confirm High-Value (₹${preview.cart.total})`}
              </button>
            )}

            <button
              onClick={handlePlaceOrder}
              disabled={busy || !readyToPlace || secondsLeft === 0}
              className="btn-primary bg-emerald-600 hover:bg-emerald-700"
            >
              {busy ? "Placing..." : `Place Order · ₹${preview.cart.total}`}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function CheckoutPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-sm text-stone-500">Loading checkout...</div>}>
      <CheckoutContent />
    </Suspense>
  );
}
