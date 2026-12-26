"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Clock, MapPin, Search, Star } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Restaurant } from "@/lib/types";

const CITIES = ["", "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const CUISINES = [
  "",
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "North Indian",
  "Seafood",
  "South Indian",
  "Street Food",
];

function RestaurantsContent() {
  const searchParams = useSearchParams();
  const [city, setCity] = useState(searchParams.get("city") || "");
  const [cuisine, setCuisine] = useState(searchParams.get("cuisine") || "");
  const [query, setQuery] = useState(searchParams.get("q") || "");
  const [minRating, setMinRating] = useState("");
  const [openOnly, setOpenOnly] = useState(true);
  const [vegOnly, setVegOnly] = useState(false);
  const [jainOnly, setJainOnly] = useState(false);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (city) params.set("city", city);
    if (cuisine) params.set("cuisine", cuisine);
    if (query.trim()) params.set("q", query.trim());
    if (minRating) params.set("min_rating", minRating);
    params.set("open_only", String(openOnly));
    if (vegOnly) params.set("veg_only", "true");
    if (jainOnly) params.set("jain_only", "true");
    params.set("limit", "60");

    apiFetch<{ total: number; restaurants: Restaurant[] }>(
      `/restaurants?${params.toString()}`,
      { auth: false }
    )
      .then((res) => {
        if (active) {
          setRestaurants(res.restaurants);
          setTotal(res.total);
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load restaurants");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [city, cuisine, query, minRating, openOnly, vegOnly, jainOnly]);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-stone-900">Restaurants</h1>
        <p className="mt-1 text-sm text-stone-500">
          {loading ? "Loading live catalog..." : `${total} restaurant(s) matching your filters`}
        </p>
      </div>

      {/* Filters */}
      <div className="card mb-6 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-stone-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Restaurant name..."
            className="input pl-9"
          />
        </div>
        <select value={city} onChange={(e) => setCity(e.target.value)} className="input" aria-label="City filter">
          <option value="">All cities</option>
          {CITIES.filter(Boolean).map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select value={cuisine} onChange={(e) => setCuisine(e.target.value)} className="input" aria-label="Cuisine filter">
          <option value="">All cuisines</option>
          {CUISINES.filter(Boolean).map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select value={minRating} onChange={(e) => setMinRating(e.target.value)} className="input" aria-label="Rating filter">
          <option value="">Any rating</option>
          <option value="3.5">3.5+ stars</option>
          <option value="4.0">4.0+ stars</option>
          <option value="4.5">4.5+ stars</option>
        </select>
        <div className="flex flex-wrap items-center gap-3 text-xs font-medium text-stone-700">
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} className="rounded text-brand-600" />
            Open only
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} className="rounded text-brand-600" />
            Has Veg
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={jainOnly} onChange={(e) => setJainOnly(e.target.checked)} className="rounded text-brand-600" />
            Has Jain
          </label>
        </div>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>
      )}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="card h-36 animate-pulse bg-stone-100" />
          ))}
        </div>
      ) : restaurants.length === 0 ? (
        <div className="card p-12 text-center">
          <p className="font-semibold text-stone-800">No restaurants match your filters.</p>
          <p className="mt-1 text-sm text-stone-500">Try clearing a filter or enabling closed restaurants.</p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {restaurants.map((r) => (
            <Link
              key={r.id}
              href={`/restaurants/${r.id}`}
              className="card group flex flex-col justify-between p-5 transition hover:border-brand-300 hover:shadow-md"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="font-bold text-stone-900 group-hover:text-brand-700">{r.name}</h2>
                    <p className="mt-0.5 flex items-center gap-1 text-xs text-stone-500">
                      <MapPin className="h-3 w-3" />
                      {r.city} · {r.cuisine} · {"₹".repeat(r.price_band)}
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-700">
                    <Star className="h-3 w-3 fill-emerald-600 text-emerald-600" />
                    {r.rating.toFixed(1)}
                  </span>
                </div>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-stone-100 pt-3 text-xs">
                <span className="flex items-center gap-1 text-stone-500">
                  <Clock className="h-3.5 w-3.5" />
                  {r.open_hours}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 font-semibold ${
                    r.is_open ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                  }`}
                >
                  {r.is_open ? "Open" : "Closed"} · {r.id}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

export default function RestaurantsPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-sm text-stone-500">Loading restaurants...</div>}>
      <RestaurantsContent />
    </Suspense>
  );
}
