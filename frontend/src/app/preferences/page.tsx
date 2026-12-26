"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckCircle2, SlidersHorizontal } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthContext";
import type { Preferences } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const CUISINES = [
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "North Indian",
  "Seafood",
  "South Indian",
  "Street Food",
];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];

export default function PreferencesPage() {
  const { user, loading: authLoading } = useAuth();
  const [prefs, setPrefs] = useState<Preferences>({
    diet_type: "any",
    allergies: [],
    jain_only: false,
    max_spice_level: 5,
    preferred_city: null,
    default_budget: null,
    preferred_cuisine: null,
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }
    apiFetch<Preferences>("/users/preferences")
      .then((res) => setPrefs(res))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load preferences"))
      .finally(() => setLoading(false));
  }, [user]);

  const toggleAllergen = (a: string) => {
    setPrefs((p) => ({
      ...p,
      allergies: p.allergies.includes(a)
        ? p.allergies.filter((x) => x !== a)
        : [...p.allergies, a].sort(),
    }));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaved(false);
    setError(null);
    try {
      const updated = await apiFetch<Preferences>("/users/preferences", {
        method: "PUT",
        body: JSON.stringify({
          diet_type: prefs.diet_type,
          allergies: prefs.allergies,
          jain_only: prefs.jain_only,
          max_spice_level: prefs.max_spice_level,
          preferred_city: prefs.preferred_city || null,
          default_budget: prefs.default_budget || null,
          preferred_cuisine: prefs.preferred_cuisine || null,
        }),
      });
      setPrefs(updated);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save preferences");
    } finally {
      setSaving(false);
    }
  };

  if (!authLoading && !user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <SlidersHorizontal className="mx-auto h-10 w-10 text-stone-400" />
          <h1 className="mt-3 text-xl font-bold">Sign in to configure safety preferences</h1>
          <Link href="/auth" className="btn-primary mt-5">Sign in / Register</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-8 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-bold text-stone-900">Safety & Dining Preferences</h1>
      <p className="mt-1 text-sm text-stone-500">
        These restrictions are enforced deterministically across Cart, Checkout, MCP tools, and Genie AI.
      </p>

      {error && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm text-red-700">{error}</div>
      )}
      {saved && (
        <div className="mt-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-800">
          <CheckCircle2 className="h-4 w-4" />
          Preferences saved securely (row-locked transaction).
        </div>
      )}

      {loading ? (
        <div className="card mt-6 h-72 animate-pulse bg-stone-100" />
      ) : (
        <form onSubmit={handleSave} className="card mt-6 space-y-5 p-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">Diet Type</label>
              <select
                value={prefs.diet_type}
                onChange={(e) => setPrefs((p) => ({ ...p, diet_type: e.target.value as Preferences["diet_type"] }))}
                className="input"
              >
                <option value="any">Any (Veg / Egg / Non-Veg)</option>
                <option value="veg">Vegetarian Only</option>
                <option value="non_veg">Non-Vegetarian</option>
                <option value="vegan">Vegan (Refuses unverified catalog items)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">Preferred City</label>
              <select
                value={prefs.preferred_city || ""}
                onChange={(e) => setPrefs((p) => ({ ...p, preferred_city: e.target.value || null }))}
                className="input"
              >
                <option value="">No preference</option>
                {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">Default Budget (₹ incl. delivery)</label>
              <input
                type="number"
                min={1}
                value={prefs.default_budget ?? ""}
                onChange={(e) =>
                  setPrefs((p) => ({ ...p, default_budget: e.target.value ? Number(e.target.value) : null }))
                }
                placeholder="No limit"
                className="input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-stone-700">Preferred Cuisine</label>
              <select
                value={prefs.preferred_cuisine || ""}
                onChange={(e) => setPrefs((p) => ({ ...p, preferred_cuisine: e.target.value || null }))}
                className="input"
              >
                <option value="">Any cuisine</option>
                {CUISINES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
          </div>

          <label className="flex items-center gap-2.5 rounded-lg border border-stone-200 p-3 text-sm font-medium text-stone-800 cursor-pointer">
            <input
              type="checkbox"
              checked={prefs.jain_only}
              onChange={(e) => setPrefs((p) => ({ ...p, jain_only: e.target.checked }))}
            />
            Jain-friendly dishes only (strictly enforces `jain_friendly = true` & `veg`)
          </label>

          <div>
            <label className="mb-1 flex justify-between text-xs font-semibold text-stone-700">
              <span>Maximum Spice Level</span>
              <span className="text-brand-700">{prefs.max_spice_level} / 5</span>
            </label>
            <input
              type="range"
              min={0}
              max={5}
              value={prefs.max_spice_level}
              onChange={(e) => setPrefs((p) => ({ ...p, max_spice_level: Number(e.target.value) }))}
              className="w-full accent-brand-600"
            />
          </div>

          <div>
            <label className="mb-2 block text-xs font-semibold text-stone-700">
              Allergies (dishes containing these allergens are blocked)
            </label>
            <div className="flex flex-wrap gap-2">
              {ALLERGENS.map((a) => {
                const active = prefs.allergies.includes(a);
                return (
                  <button
                    key={a}
                    type="button"
                    onClick={() => toggleAllergen(a)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                      active
                        ? "border-red-300 bg-red-50 text-red-700"
                        : "border-stone-200 bg-white text-stone-600 hover:bg-stone-50"
                    }`}
                  >
                    {active ? `✕ ${a}` : a}
                  </button>
                );
              })}
            </div>
          </div>

          <button type="submit" disabled={saving} className="btn-primary w-full py-3">
            {saving ? "Saving..." : "Save Safety Preferences"}
          </button>
        </form>
      )}
    </div>
  );
}
