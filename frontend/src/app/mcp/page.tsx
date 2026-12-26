"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Check, Copy, KeyRound, Plug, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthContext";
import type { ApiMeta, TokenResponse } from "@/lib/types";

export default function MCPPage() {
  const { user } = useAuth();
  const [meta, setMeta] = useState<ApiMeta | null>(null);
  const [mcpToken, setMcpToken] = useState<TokenResponse | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<ApiMeta>("/api/meta", { auth: false })
      .then(setMeta)
      .catch(() => setMeta(null));
  }, []);

  const generateToken = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<TokenResponse>("/auth/mcp-token", { method: "POST" });
      setMcpToken(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate MCP token");
    } finally {
      setBusy(false);
    }
  };

  const copyText = async (label: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(label);
    setTimeout(() => setCopied(null), 2000);
  };

  const mcpUrl = meta?.mcp_url || "http://127.0.0.1:8000/mcp";
  const configSnippet = JSON.stringify(
    {
      mcpServers: {
        "twiggy-genie": {
          url: mcpUrl,
          headers: {
            Authorization: `Bearer ${mcpToken?.access_token || "<YOUR_MCP_BEARER_TOKEN>"}`,
          },
        },
      },
    },
    null,
    2
  );

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex items-center gap-3">
        <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white">
          <Plug className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-3xl font-bold text-stone-900">MCP Server Integration</h1>
          <p className="text-sm text-stone-500">
            Connect compatible remote AI clients (Claude, MCP Inspector, custom evaluators) via Streamable HTTP.
          </p>
        </div>
      </div>

      {/* Endpoint Card */}
      <div className="card mt-6 p-6">
        <h2 className="text-lg font-bold text-stone-900">Server Endpoint</h2>
        <div className="mt-3 flex items-center justify-between gap-2 rounded-lg bg-stone-900 px-4 py-3 font-mono text-sm text-emerald-300">
          <span className="truncate">{mcpUrl}</span>
          <button
            onClick={() => copyText("url", mcpUrl)}
            className="inline-flex items-center gap-1 rounded bg-stone-700 px-2.5 py-1 text-xs text-white hover:bg-stone-600"
          >
            {copied === "url" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copied === "url" ? "Copied" : "Copy"}
          </button>
        </div>
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            <strong>Security Boundary:</strong> Every request requires a verified Bearer JWT. User identity is
            derived strictly from the token — tools never accept a <code>user_id</code> from an LLM.
            MCP tokens are scoped (<code>scope: &quot;mcp&quot;</code>) and <strong>cannot</strong> invoke
            user-only approval endpoints (<code>/orders/confirm</code> or <code>/orders/confirm-extra</code>).
          </span>
        </div>
      </div>

      {/* Token generator */}
      <div className="card mt-5 p-6">
        <h2 className="flex items-center gap-2 text-lg font-bold text-stone-900">
          <KeyRound className="h-5 w-5 text-brand-600" />
          Generate Your Scoped MCP Token
        </h2>
        {!user ? (
          <div className="mt-3 text-sm text-stone-600">
            <Link href="/auth" className="font-semibold text-brand-600 underline">
              Sign in
            </Link>{" "}
            to mint a personal scoped Bearer token for your external MCP client.
          </div>
        ) : (
          <div className="mt-3">
            <button onClick={generateToken} disabled={busy} className="btn-primary">
              {busy ? "Generating..." : mcpToken ? "Rotate MCP Token" : "Generate MCP Token"}
            </button>
            {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
            {mcpToken && (
              <div className="mt-4 rounded-lg border border-stone-200 bg-stone-50 p-3">
                <div className="flex items-center justify-between text-xs text-stone-600">
                  <span>
                    Scope: <code>{mcpToken.scope}</code> · Expires:{" "}
                    {mcpToken.expires_at ? new Date(mcpToken.expires_at).toLocaleString() : "60 min"}
                  </span>
                  <button
                    onClick={() => copyText("tok", mcpToken.access_token)}
                    className="font-semibold text-brand-700 hover:underline"
                  >
                    {copied === "tok" ? "Copied!" : "Copy Token"}
                  </button>
                </div>
                <p className="mt-2 break-all font-mono text-xs text-stone-800">
                  {mcpToken.access_token}
                </p>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Client config snippet */}
      <div className="card mt-5 p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-stone-900">Client Configuration JSON</h2>
          <button
            onClick={() => copyText("cfg", configSnippet)}
            className="btn-secondary py-1.5 text-xs"
          >
            {copied === "cfg" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            Copy JSON
          </button>
        </div>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-stone-900 p-4 font-mono text-xs text-stone-100">
          {configSnippet}
        </pre>
      </div>

      {/* Exposed Tools */}
      <div className="card mt-5 p-6">
        <h2 className="text-lg font-bold text-stone-900">Exposed MCP Tools (8)</h2>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {(meta?.mcp_tools || [
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
          ]).map((tool) => (
            <div key={tool} className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2 font-mono text-xs font-semibold text-stone-800">
              {tool}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
