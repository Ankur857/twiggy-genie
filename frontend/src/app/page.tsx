"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Bot, Clock, MapPin, Search, ShieldCheck, Star, Plug } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Restaurant } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function HomePage() {
  const router = useRouter();
  const [city, setCity] = useState("Bengaluru");
  const [query, setQuery] = useState("");
  const [featured, setFeatured] = useState<Restaurant[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    apiFetch<{ restaurants: Restaurant[] }>(
      `/restaurants?city=${encodeURIComponent(city)}&open_only=true&limit=6`,
      { auth: false }
    )
      .then((res) => {
        if (active) setFeatured(res.restaurants);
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
  }, [city]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const params = new URLSearchParams();
    if (city) params.set("city", city);
    if (query.trim()) params.set("q", query.trim());
    router.push(`/restaurants?${params.toString()}`);
  };

  return (
    <div>
      {/* Hero */}
      <section className="border-b border-stone-200 bg-gradient-to-br from-brand-50 via-white to-amber-50">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-20">
          <div className="max-w-3xl">
            <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-brand-200 bg-brand-100/70 px-3 py-1 text-xs font-semibold text-brand-800">
              <ShieldCheck className="h-3.5 w-3.5" />
              Deterministic Guardrails · Explicit Approval · Remote MCP
            </div>
            <h1 className="text-4xl font-extrabold tracking-tight text-stone-900 sm:text-5xl">
              Order food safely with{" "}
              <span className="text-brand-600">Twiggy Genie</span>
            </h1>
            <p className="mt-4 text-lg text-stone-600">
              Browse 120 real restaurants and 3,000 dishes across 6 Indian cities — or ask
              our LangGraph AI assistant to discover allergy-safe, Jain, vegetarian, and
              budget-compliant meals with zero hallucinated orders.
            </p>

            <form
              onSubmit={handleSearch}
              className="mt-8 flex flex-col gap-3 rounded-2xl border border-stone-200 bg-white p-3 shadow-md sm:flex-row"
            >
              <div className="relative sm:w-44">
                <MapPin className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-brand-600" />
                <select
                  aria-label="City"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="input pl-9"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-stone-400" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search restaurants by name..."
                  className="input pl-9"
                />
              </div>
              <button type="submit" className="btn-primary whitespace-nowrap px-6">
                Search
              </button>
            </form>

            <div className="mt-6 flex flex-wrap gap-3">
              <Link href="/assistant" className="btn-primary">
                <Bot className="h-4 w-4" />
                Chat with Genie AI
              </Link>
              <Link href="/restaurants" className="btn-secondary">
                Explore all restaurants
              </Link>
              <Link href="/mcp" className="btn-secondary">
                <Plug className="h-4 w-4" />
                Connect MCP Client
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Highlights */}
      <section className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="card p-5">
            <ShieldCheck className="h-6 w-6 text-emerald-600" />
            <h2 className="mt-3 font-semibold text-stone-900">Backend Safety Guardrails</h2>
            <p className="mt-1 text-sm text-stone-600">
              Allergies, Jain compatibility, spice limits, budgets (including ₹30 delivery),
              closed restaurants, and vegan uncertainty are enforced deterministically.
            </p>
          </div>
          <div className="card p-5">
            <Bot className="h-6 w-6 text-brand-600" />
            <h2 className="mt-3 font-semibold text-stone-900">Multi-Turn LangGraph Agent</h2>
            <p className="mt-1 text-sm text-stone-600">
              Persistent session constraints, ordinal dish references, clarifying questions,
              and explicit human approval gates before any order is placed.
            </p>
          </div>
          <div className="card p-5">
            <Plug className="h-6 w-6 text-indigo-600" />
            <h2 className="mt-3 font-semibold text-stone-900">Authenticated Remote MCP</h2>
            <p className="mt-1 text-sm text-stone-600">
              All 8 required tools exposed at <code>/mcp</code> via the official Python MCP SDK
              with Bearer JWT isolation and scoped non-approval tokens.
            </p>
          </div>
        </div>
      </section>

      {/* Featured Restaurants from live DB */}
      <section className="mx-auto max-w-7xl px-4 pb-8 sm:px-6 lg:px-8">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-2xl font-bold text-stone-900">
              Top open restaurants in {city}
            </h2>
            <p className="text-sm text-stone-500">Live data fetched directly from PostgreSQL</p>
          </div>
          <Link
            href={`/restaurants?city=${encodeURIComponent(city)}`}
            className="text-sm font-semibold text-brand-600 hover:text-brand-700"
          >
            View all in {city} →
          </Link>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            Could not load restaurants: {error}. Verify the backend API is running.
          </div>
        )}

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <div key={i} className="card h-36 animate-pulse bg-stone-100" />
            ))}
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {featured.map((r) => (
              <Link
                key={r.id}
                href={`/restaurants/${r.id}`}
                className="card group flex flex-col justify-between p-5 transition hover:border-brand-300 hover:shadow-md"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-bold text-stone-900 group-hover:text-brand-700">
                        {r.name}
                      </h3>
                      <p className="text-xs text-stone-500">
                        {r.cuisine} · {r.city} · {"₹".repeat(r.price_band)}
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-700">
                      <Star className="h-3 w-3 fill-emerald-600 text-emerald-600" />
                      {r.rating.toFixed(1)}
                    </span>
                  </div>
                </div>
                <div className="mt-4 flex items-center justify-between border-t border-stone-100 pt-3 text-xs text-stone-500">
                  <span className="flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    {r.open_hours}
                  </span>
                  <span className="font-semibold text-emerald-700">Open · {r.id}</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
