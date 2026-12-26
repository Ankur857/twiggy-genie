"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Clock,
  Flame,
  Plus,
  Minus,
  ShoppingCart,
  Star,
  CheckCircle2,
} from "lucide-react";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthContext";
import type { Cart, Dish, Restaurant } from "@/lib/types";

interface MenuPayload {
  restaurant_id: string;
  restaurant: string;
  is_open: boolean;
  city: string;
  cuisine: string;
  count: number;
  menu: Dish[];
  allergen_disclaimer: string;
}

export default function RestaurantMenuPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { user, setCart } = useAuth();
  const id = params?.id || "";

  const [restaurant, setRestaurant] = useState<Restaurant | null>(null);
  const [menuData, setMenuData] = useState<MenuPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [vegOnly, setVegOnly] = useState(false);
  const [jainOnly, setJainOnly] = useState(false);
  const [maxPrice, setMaxPrice] = useState("");
  const [maxSpice, setMaxSpice] = useState("");
  const [query, setQuery] = useState("");

  const [qtyMap, setQtyMap] = useState<Record<string, number>>({});
  const [addingId, setAddingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; message: string; code?: string } | null>(null);

  useEffect(() => {
    if (!id) return;
    apiFetch<Restaurant>(`/restaurants/${encodeURIComponent(id)}`, { auth: false })
      .then(setRestaurant)
      .catch(() => setRestaurant(null));
  }, [id]);

  useEffect(() => {
    if (!id) return;
    let active = true;
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams();
    if (vegOnly) qs.set("veg_only", "true");
    if (jainOnly) qs.set("jain_only", "true");
    if (maxPrice) qs.set("max_price", maxPrice);
    if (maxSpice) qs.set("max_spice", maxSpice);
    if (query.trim()) qs.set("q", query.trim());

    apiFetch<MenuPayload>(`/restaurants/${encodeURIComponent(id)}/menu?${qs.toString()}`, { auth: false })
      .then((res) => {
        if (active) setMenuData(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load menu");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id, vegOnly, jainOnly, maxPrice, maxSpice, query]);

  const getQty = (dishId: string) => qtyMap[dishId] ?? 1;

  const handleAdd = async (dish: Dish) => {
    if (!user) {
      router.push("/auth");
      return;
    }
    setAddingId(dish.id);
    setFeedback(null);
    try {
      const updated = await apiFetch<Cart>("/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id: dish.id, quantity: getQty(dish.id) }),
      });
      setCart(updated);
      setFeedback({
        type: "ok",
        message: `Added ${getQty(dish.id)}× ${dish.name} to cart. Total: ₹${updated.total} (incl. ₹${updated.delivery_fee} delivery).`,
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setFeedback({ type: "err", code: err.code, message: err.message });
      } else {
        setFeedback({ type: "err", message: "Could not add dish to cart." });
      }
    } finally {
      setAddingId(null);
    }
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
      <Link href="/restaurants" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-stone-600 hover:text-stone-900">
        <ArrowLeft className="h-4 w-4" />
        Back to restaurants
      </Link>

      {menuData && (
        <div className="card mb-6 p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-3xl font-bold text-stone-900">{menuData.restaurant}</h1>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                    menuData.is_open ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                  }`}
                >
                  {menuData.is_open ? "Open" : "Closed"}
                </span>
              </div>
              <p className="mt-1 text-sm text-stone-600">
                {menuData.cuisine} · {menuData.city} · Restaurant ID: <code>{menuData.restaurant_id}</code>
                {restaurant?.open_hours ? ` · ${restaurant.open_hours}` : ""}
              </p>
              {!menuData.is_open && (
                <div className="mt-3 inline-flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                  <AlertTriangle className="h-4 w-4" />
                  This restaurant is closed. Orders are blocked by backend availability guardrails.
                </div>
              )}
            </div>
            {restaurant && (
              <div className="inline-flex items-center gap-1 rounded-lg bg-emerald-50 px-3 py-1.5 text-sm font-bold text-emerald-700">
                <Star className="h-4 w-4 fill-emerald-600 text-emerald-600" />
                {restaurant.rating.toFixed(1)}
              </div>
            )}
          </div>
          <p className="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
            <strong>Allergen notice:</strong> {menuData.allergen_disclaimer}
          </p>
        </div>
      )}

      {feedback && (
        <div
          className={`mb-5 flex items-start justify-between gap-3 rounded-lg border p-3.5 text-sm ${
            feedback.type === "ok"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-red-200 bg-red-50 text-red-800"
          }`}
        >
          <div className="flex items-start gap-2">
            {feedback.type === "ok" ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <span>
              {feedback.code && <strong className="mr-1.5">[{feedback.code}]</strong>}
              {feedback.message}
            </span>
          </div>
          {feedback.type === "ok" && (
            <Link href="/cart" className="whitespace-nowrap font-semibold underline">
              View cart →
            </Link>
          )}
        </div>
      )}

      {/* Menu filters */}
      <div className="card mb-5 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Filter dishes..."
          className="input"
        />
        <input
          type="number"
          min={1}
          value={maxPrice}
          onChange={(e) => setMaxPrice(e.target.value)}
          placeholder="Max price (₹)"
          className="input"
        />
        <select value={maxSpice} onChange={(e) => setMaxSpice(e.target.value)} className="input">
          <option value="">Any spice level</option>
          <option value="1">Mild (≤ 1)</option>
          <option value="2">Low (≤ 2)</option>
          <option value="3">Medium (≤ 3)</option>
          <option value="4">Spicy (≤ 4)</option>
        </select>
        <label className="flex items-center gap-2 text-sm text-stone-700 cursor-pointer">
          <input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} />
          Vegetarian only
        </label>
        <label className="flex items-center gap-2 text-sm text-stone-700 cursor-pointer">
          <input type="checkbox" checked={jainOnly} onChange={(e) => setJainOnly(e.target.checked)} />
          Jain-friendly only
        </label>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>
      )}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="card h-32 animate-pulse bg-stone-100" />
          ))}
        </div>
      ) : menuData && menuData.menu.length === 0 ? (
        <div className="card p-10 text-center text-sm text-stone-600">
          No dishes match your current filters.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {menuData?.menu.map((dish) => {
            const qty = getQty(dish.id);
            const vegBadge =
              dish.veg_type === "veg"
                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                : dish.veg_type === "egg"
                ? "bg-amber-50 text-amber-800 border-amber-200"
                : "bg-red-50 text-red-700 border-red-200";
            return (
              <div key={dish.id} className="card flex flex-col justify-between p-5">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-bold text-stone-900">{dish.name}</h3>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
                        <span className={`rounded border px-1.5 py-0.5 font-semibold uppercase ${vegBadge}`}>
                          {dish.veg_type}
                        </span>
                        {dish.jain_friendly && (
                          <span className="rounded border border-teal-200 bg-teal-50 px-1.5 py-0.5 font-semibold text-teal-700">
                            Jain
                          </span>
                        )}
                        <span className="inline-flex items-center gap-0.5 text-stone-600">
                          <Flame className="h-3 w-3 text-orange-500" />
                          {dish.spice_level}/5
                        </span>
                        <span className="inline-flex items-center gap-0.5 text-stone-500">
                          <Clock className="h-3 w-3" />
                          {dish.prep_minutes}m
                        </span>
                        <span className="text-stone-400">{dish.id}</span>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-lg font-bold text-stone-900">₹{dish.price}</p>
                      <p className="inline-flex items-center gap-0.5 text-xs text-stone-500">
                        <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                        {dish.rating.toFixed(1)}
                      </p>
                    </div>
                  </div>
                  {dish.allergens && dish.allergens.length > 0 && (
                    <p className="mt-2.5 text-xs text-stone-600">
                      <span className="font-semibold text-red-700">Allergens:</span>{" "}
                      {dish.allergens.join(", ")}
                    </p>
                  )}
                </div>

                <div className="mt-4 flex items-center justify-between gap-3 border-t border-stone-100 pt-3">
                  <div className="inline-flex items-center rounded-lg border border-stone-200">
                    <button
                      type="button"
                      onClick={() => setQtyMap((m) => ({ ...m, [dish.id]: Math.max(1, qty - 1) }))}
                      className="p-2 text-stone-600 hover:bg-stone-100"
                      aria-label="Decrease quantity"
                    >
                      <Minus className="h-3.5 w-3.5" />
                    </button>
                    <span className="w-8 text-center text-sm font-semibold">{qty}</span>
                    <button
                      type="button"
                      onClick={() => setQtyMap((m) => ({ ...m, [dish.id]: Math.min(20, qty + 1) }))}
                      className="p-2 text-stone-600 hover:bg-stone-100"
                      aria-label="Increase quantity"
                    >
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleAdd(dish)}
                    disabled={addingId === dish.id}
                    className="btn-primary py-2 text-xs"
                  >
                    <ShoppingCart className="h-3.5 w-3.5" />
                    {addingId === dish.id ? "Adding..." : `Add · ₹${dish.price * qty}`}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
