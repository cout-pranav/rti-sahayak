import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { ArrowLeft, Bug } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api";

interface AdminUserDetailResponse {
  user: {
    id: string;
    email_masked: string | null;
    phone_masked: string | null;
    role: string;
    preferred_language: string;
    created_at: string | null;
    debug_unmasked: boolean;
    email?: string | null;
    phone?: string | null;
    full_name?: string | null;
  };
  rtis: {
    id: string;
    status: string;
    spoken_language: string;
    output_language: string;
    pio_confidence: string | null;
    created_at: string | null;
    facts_json?: Record<string, unknown> | null;
    draft_json?: Record<string, unknown> | null;
  }[];
  agent_breakdown: {
    agent_name: string;
    run_count: number;
    success_rate: number;
    avg_latency_ms: number;
    total_est_cost_usd: number;
  }[];
  agent_eval_runs: {
    id: string;
    rti_id: string | null;
    agent_name: string;
    stage: string;
    language: string;
    latency_ms: number | null;
    input_tokens: number | null;
    output_tokens: number | null;
    est_cost_usd: number | null;
    lint_passed: boolean | null;
    pio_confidence: string | null;
    status: string;
    error_code: string | null;
    created_at: string | null;
  }[];
}

export function AdminUserDetailPage() {
  const { userId = "" } = useParams<{ userId: string }>();
  const [debugMode, setDebugMode] = useState(false);

  const isDev = import.meta.env.DEV;
  const queryDebug = isDev && debugMode;

  const detailQuery = useQuery({
    queryKey: ["admin", "user", userId, queryDebug],
    queryFn: () =>
      apiFetch<AdminUserDetailResponse>(
        `/api/admin/users/${encodeURIComponent(userId)}${queryDebug ? "?debug=true" : ""}`
      ),
    enabled: Boolean(userId),
  });

  const data = detailQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button asChild size="sm" variant="outline">
            <Link to="/admin">
              <ArrowLeft className="mr-1 h-4 w-4" />
              Back
            </Link>
          </Button>
          <div>
            <h1 className="text-2xl font-bold tracking-tight">User Detail</h1>
            <p className="font-mono text-xs text-muted-foreground">{userId}</p>
          </div>
        </div>

        {isDev && (
          <Button
            type="button"
            size="sm"
            variant={debugMode ? "destructive" : "outline"}
            onClick={() => setDebugMode((v) => !v)}
          >
            <Bug className="mr-1.5 h-4 w-4" />
            {debugMode ? "Hide Debug PII" : "Show Debug PII (Dev)"}
          </Button>
        )}
      </div>

      {detailQuery.isLoading && (
        <p className="text-sm text-muted-foreground">Loading user details...</p>
      )}

      {data && (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Account Summary</CardTitle>
              <CardDescription>
                {data.user.debug_unmasked
                  ? "Unmasked debug view active (dev only)."
                  : "PII is masked by default."}
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 text-sm sm:grid-cols-3">
              <div>
                <span className="text-muted-foreground">Email: </span>
                <span className="font-medium">
                  {data.user.debug_unmasked ? data.user.email ?? "—" : data.user.email_masked ?? "—"}
                </span>
              </div>
              <div>
                <span className="text-muted-foreground">Phone: </span>
                <span className="font-medium">
                  {data.user.debug_unmasked ? data.user.phone ?? "—" : data.user.phone_masked ?? "—"}
                </span>
              </div>
              <div>
                <span className="text-muted-foreground">Role: </span>
                <Badge variant={data.user.role === "admin" ? "default" : "outline"}>
                  {data.user.role}
                </Badge>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Per-Agent Eval Performance</CardTitle>
              <CardDescription>Aggregated latency, success rate, and cost by agent.</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-muted-foreground">
                      <th className="py-2 pr-4 font-medium">Agent</th>
                      <th className="py-2 pr-4 font-medium">Runs</th>
                      <th className="py-2 pr-4 font-medium">Success Rate</th>
                      <th className="py-2 pr-4 font-medium">Avg Latency</th>
                      <th className="py-2 font-medium">Est. Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.agent_breakdown.map((b) => (
                      <tr key={b.agent_name} className="border-b last:border-0">
                        <td className="py-2 pr-4 font-mono text-xs">{b.agent_name}</td>
                        <td className="py-2 pr-4">{b.run_count}</td>
                        <td className="py-2 pr-4">{(b.success_rate * 100).toFixed(0)}%</td>
                        <td className="py-2 pr-4">{b.avg_latency_ms.toFixed(0)} ms</td>
                        <td className="py-2">${b.total_est_cost_usd.toFixed(4)}</td>
                      </tr>
                    ))}
                    {data.agent_breakdown.length === 0 && (
                      <tr>
                        <td colSpan={5} className="py-4 text-center text-muted-foreground">
                          No agent eval runs recorded for this user.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>RTI Applications ({data.rtis.length})</CardTitle>
              <CardDescription>Citizen RTI sessions associated with this account.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {data.rtis.map((rti) => (
                <div key={rti.id} className="rounded-lg border p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs">{rti.id}</span>
                    <div className="flex items-center gap-2">
                      <Badge variant="secondary">{rti.status}</Badge>
                      {rti.pio_confidence && <Badge variant="outline">{rti.pio_confidence}</Badge>}
                    </div>
                  </div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    Spoken: {rti.spoken_language.toUpperCase()} → Draft: {rti.output_language.toUpperCase()}
                  </div>
                  {data.user.debug_unmasked && (rti.facts_json || rti.draft_json) && (
                    <pre className="mt-2 max-h-40 overflow-auto rounded bg-muted p-2 text-xs">
                      {JSON.stringify({ facts: rti.facts_json, draft: rti.draft_json }, null, 2)}
                    </pre>
                  )}
                </div>
              ))}
              {data.rtis.length === 0 && (
                <p className="text-sm text-muted-foreground">No RTI applications found.</p>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
