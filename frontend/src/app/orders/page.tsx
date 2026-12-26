"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Circle, Package, RefreshCw, XCircle } from "lucide-react";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthContext";
import type { Order, OrderTracking } from "@/lib/types";

const STATUS_BADGE: Record<string, string> = {
  PLACED: "bg-blue-50 text-blue-700",
  PREPARING: "bg-amber-50 text-amber-800",
  OUT_FOR_DELIVERY: "bg-purple-50 text-purple-700",
  DELIVERED: "bg-emerald-50 text-emerald-700",
  CANCELLED: "bg-red-50 text-red-700",
};

export default function OrdersPage() {
  const { user, loading: authLoading } = useAuth();
  const [orders, setOrders] = useState<Order[]>([]);
  const [trackingMap, setTrackingMap] = useState<Record<number, OrderTracking>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ count: number; orders: Order[] }>("/orders");
      setOrders(res.orders);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load orders");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) loadOrders();
    else setLoading(false);
  }, [user, loadOrders]);

  const loadTracking = async (orderId: number) => {
    try {
      const tr = await apiFetch<OrderTracking>(`/orders/${orderId}/track`);
      setTrackingMap((m) => ({ ...m, [orderId]: tr }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tracking");
    }
  };

  const handleCancel = async (orderId: number) => {
    setBusyId(orderId);
    setError(null);
    try {
      await apiFetch<Order>(`/orders/${orderId}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Cancelled by user from Orders page" }),
      });
      await loadOrders();
      await loadTracking(orderId);
    } catch (err) {
      setError(err instanceof ApiError ? `[${err.code}] ${err.message}` : "Cancellation failed");
    } finally {
      setBusyId(null);
    }
  };

  if (!authLoading && !user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <Package className="mx-auto h-10 w-10 text-stone-400" />
          <h1 className="mt-3 text-xl font-bold">Sign in to view your orders</h1>
          <Link href="/auth" className="btn-primary mt-5">
            Sign in / Register
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">Your Orders</h1>
          <p className="mt-1 text-sm text-stone-500">
            Deterministic simulated delivery tracking · Cancellation allowed while status is PLACED.
          </p>
        </div>
        <button onClick={loadOrders} className="btn-secondary">
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          {[1, 2].map((i) => (
            <div key={i} className="card h-36 animate-pulse bg-stone-100" />
          ))}
        </div>
      ) : orders.length === 0 ? (
        <div className="card p-12 text-center">
          <Package className="mx-auto h-10 w-10 text-stone-300" />
          <p className="mt-3 font-semibold text-stone-800">No orders yet</p>
          <Link href="/restaurants" className="btn-primary mt-4">
            Order your first meal
          </Link>
        </div>
      ) : (
        <div className="space-y-5">
          {orders.map((order) => {
            const tr = trackingMap[order.id];
            return (
              <div key={order.id} className="card p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-lg font-bold text-stone-900">
                        Order #{order.id} · {order.restaurant_name}
                      </h2>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          STATUS_BADGE[order.status] || "bg-stone-100 text-stone-700"
                        }`}
                      >
                        {order.status}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-stone-500">
                      Placed: {new Date(order.placed_at || order.created_at).toLocaleString()} · Simulated
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-lg font-bold text-stone-900">₹{order.total}</p>
                    <p className="text-xs text-stone-500">
                      ₹{order.subtotal} + ₹{order.delivery_fee} delivery
                    </p>
                  </div>
                </div>

                {/* Historical Price Snapshot Items */}
                <div className="mt-4 rounded-lg bg-stone-50 p-3 text-sm">
                  {order.items.map((item, idx) => (
                    <div key={idx} className="flex justify-between py-0.5 text-stone-700">
                      <span>
                        {item.quantity}× {item.dish_name} (₹{item.unit_price} snapshot)
                      </span>
                      <span className="font-medium">₹{item.item_total}</span>
                    </div>
                  ))}
                </div>

                {/* Tracking Timeline */}
                {tr && (
                  <div className="mt-4 rounded-lg border border-stone-200 p-4">
                    <div className="mb-3 flex items-center justify-between text-xs text-stone-600">
                      <span className="font-semibold text-stone-800">
                        Live Tracking (Elapsed {tr.elapsed_seconds}s · ETA ~{tr.estimated_delivery_minutes}m)
                      </span>
                      <span>Simulated</span>
                    </div>
                    <div className="grid gap-2 sm:grid-cols-4">
                      {tr.timeline.map((step) => (
                        <div
                          key={step.status}
                          className={`rounded-lg border p-2.5 text-xs ${
                            step.status === "CANCELLED"
                              ? "border-red-200 bg-red-50 text-red-800"
                              : step.completed
                              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                              : "border-stone-200 bg-stone-50 text-stone-500"
                          }`}
                        >
                          <div className="flex items-center gap-1.5 font-semibold">
                            {step.status === "CANCELLED" ? (
                              <XCircle className="h-3.5 w-3.5" />
                            ) : step.completed ? (
                              <CheckCircle2 className="h-3.5 w-3.5" />
                            ) : (
                              <Circle className="h-3.5 w-3.5" />
                            )}
                            {step.label}
                          </div>
                          {step.timestamp && (
                            <p className="mt-1 opacity-75">
                              {new Date(step.timestamp).toLocaleTimeString()}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="mt-4 flex flex-wrap gap-2">
                  <button onClick={() => loadTracking(order.id)} className="btn-secondary py-2 text-xs">
                    {tr ? "Refresh Tracking" : "Track Order"}
                  </button>
                  {order.status === "PLACED" && (
                    <button
                      disabled={busyId === order.id}
                      onClick={() => handleCancel(order.id)}
                      className="btn-danger py-2 text-xs"
                    >
                      {busyId === order.id ? "Cancelling..." : "Cancel Order"}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
