"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertTriangle, Minus, Plus, ShoppingCart, Trash2 } from "lucide-react";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthContext";
import type { Cart } from "@/lib/types";

export default function CartPage() {
  const { user, loading: authLoading, cart, setCart, refreshCart } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user) refreshCart();
  }, [user, refreshCart]);

  if (!authLoading && !user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <ShoppingCart className="mx-auto h-10 w-10 text-stone-400" />
          <h1 className="mt-3 text-xl font-bold">Sign in to view your cart</h1>
          <Link href="/auth" className="btn-primary mt-5">
            Sign in / Register
          </Link>
        </div>
      </div>
    );
  }

  const updateQty = async (dishId: string, qty: number) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiFetch<Cart>(`/cart/items/${encodeURIComponent(dishId)}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity: qty }),
      });
      setCart(updated);
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Failed to update item");
    } finally {
      setBusy(false);
    }
  };

  const removeItem = async (dishId: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiFetch<Cart>(`/cart/items/${encodeURIComponent(dishId)}`, {
        method: "DELETE",
      });
      setCart(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove item");
    } finally {
      setBusy(false);
    }
  };

  const clearCart = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiFetch<Cart>("/cart", { method: "DELETE" });
      setCart(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clear cart");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">Your Cart</h1>
          {cart?.restaurant_name && (
            <p className="mt-1 text-sm text-stone-500">
              Ordering from <strong>{cart.restaurant_name}</strong> ({cart.restaurant_city})
            </p>
          )}
        </div>
        {cart && cart.items.length > 0 && (
          <button onClick={clearCart} disabled={busy} className="btn-danger">
            <Trash2 className="h-4 w-4" />
            Clear cart
          </button>
        )}
      </div>

      {error && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {cart && cart.warnings && cart.warnings.length > 0 && (
        <div className="mb-4 space-y-2 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4" />
            Guardrail Warnings
          </p>
          {cart.warnings.map((w, i) => (
            <p key={i} className="text-xs">
              <strong>[{w.code}]</strong> {w.message}
            </p>
          ))}
        </div>
      )}

      {!cart || cart.items.length === 0 ? (
        <div className="card p-12 text-center">
          <ShoppingCart className="mx-auto h-10 w-10 text-stone-300" />
          <p className="mt-3 font-semibold text-stone-800">Your cart is empty</p>
          <p className="mt-1 text-sm text-stone-500">
            Browse restaurants or ask Genie AI for safe recommendations.
          </p>
          <div className="mt-5 flex justify-center gap-3">
            <Link href="/restaurants" className="btn-primary">Browse restaurants</Link>
            <Link href="/assistant" className="btn-secondary">Ask Genie AI</Link>
          </div>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {cart.items.map((item) => (
              <div key={item.dish_id} className="card flex flex-wrap items-center justify-between gap-4 p-4">
                <div>
                  <h3 className="font-bold text-stone-900">{item.dish_name}</h3>
                  <p className="text-xs text-stone-500">
                    ₹{item.unit_price} each · {item.dish_id}
                    {item.jain_friendly ? " · Jain" : ""}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <div className="inline-flex items-center rounded-lg border border-stone-200">
                    <button
                      disabled={busy || item.quantity <= 1}
                      onClick={() => updateQty(item.dish_id, item.quantity - 1)}
                      className="p-1.5 text-stone-600 hover:bg-stone-100 disabled:opacity-40"
                    >
                      <Minus className="h-3.5 w-3.5" />
                    </button>
                    <span className="w-8 text-center text-sm font-semibold">{item.quantity}</span>
                    <button
                      disabled={busy || item.quantity >= 20}
                      onClick={() => updateQty(item.dish_id, item.quantity + 1)}
                      className="p-1.5 text-stone-600 hover:bg-stone-100 disabled:opacity-40"
                    >
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <span className="w-16 text-right font-bold text-stone-900">₹{item.item_total}</span>
                  <button
                    disabled={busy}
                    onClick={() => removeItem(item.dish_id)}
                    className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"
                    aria-label="Remove item"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="card h-fit p-5">
            <h2 className="text-lg font-bold text-stone-900">Bill Summary</h2>
            <div className="mt-4 space-y-2 text-sm">
              <div className="flex justify-between text-stone-600">
                <span>Subtotal ({cart.total_items} items)</span>
                <span>₹{cart.subtotal}</span>
              </div>
              <div className="flex justify-between text-stone-600">
                <span>Delivery fee</span>
                <span>₹{cart.delivery_fee}</span>
              </div>
              <div className="flex justify-between border-t border-stone-200 pt-2 text-base font-bold text-stone-900">
                <span>Total payable</span>
                <span>₹{cart.total}</span>
              </div>
            </div>
            {cart.total > 2000 && (
              <p className="mt-3 rounded-lg bg-amber-50 p-2.5 text-xs text-amber-800">
                Orders above ₹2,000 require additional high-value confirmation during checkout.
              </p>
            )}
            <Link href="/checkout" className="btn-primary mt-5 w-full">
              Proceed to Checkout
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
