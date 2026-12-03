import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { Activity, DollarSign, Search, ShieldCheck, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api";

interface AdminOverview {
  total_users: number;
  active_users: number;
  requests_over_time: { date: string; count: number }[];
  stage_funnel: Record<string, number>;
  avg_latency_ms: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_est_cost_usd: number;
  lint_pass_rate: number;
  pio_verified_rate: number;
}

interface AdminUserSummary {
  id: string;
  email_masked: string | null;
  phone_masked: string | null;
  role: string;
  preferred_language: string;
  created_at: string | null;
  rti_count: number;
  eval_run_count: number;
  avg_latency_ms: number;
  total_est_cost_usd: number;
}

interface AdminUsersResponse {
  total: number;
  page: number;
  page_size: number;
  items: AdminUserSummary[];
}

export function AdminDashboardPage() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const overviewQuery = useQuery({
    queryKey: ["admin", "overview"],
    queryFn: () => apiFetch<AdminOverview>("/api/admin/overview"),
  });

  const usersQuery = useQuery({
    queryKey: ["admin", "users", page],
    queryFn: () => apiFetch<AdminUsersResponse>(`/api/admin/users?page=${page}&page_size=20`),
  });

  const filteredUsers = useMemo(() => {
    const items = usersQuery.data?.items ?? [];
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (u) =>
        u.id.toLowerCase().includes(q) ||
        (u.email_masked ?? "").toLowerCase().includes(q) ||
        (u.phone_masked ?? "").toLowerCase().includes(q) ||
        u.role.toLowerCase().includes(q)
    );
  }, [usersQuery.data, search]);

  const overview = overviewQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Admin Observability</h1>
        <p className="text-sm text-muted-foreground">
          Monitor citizen RTI filings, stage drop-offs, and per-agent evaluation metrics.
        </p>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Total / Active Users</CardTitle>
            <Users className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview ? `${overview.total_users} / ${overview.active_users}` : "—"}
            </div>
            <p className="text-xs text-muted-foreground">Registered vs. active filers</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Avg Agent Latency</CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview ? `${overview.avg_latency_ms.toFixed(0)} ms` : "—"}
            </div>
            <p className="text-xs text-muted-foreground">Across all agent eval runs</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Est. AI Cost</CardTitle>
            <DollarSign className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview ? `$${overview.total_est_cost_usd.toFixed(4)}` : "—"}
            </div>
            <p className="text-xs text-muted-foreground">
              {overview
                ? `${(overview.total_input_tokens + overview.total_output_tokens).toLocaleString()} tokens`
                : "Token usage"}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Lint & PIO Quality</CardTitle>
            <ShieldCheck className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview
                ? `${(overview.lint_pass_rate * 100).toFixed(0)}% / ${(overview.pio_verified_rate * 100).toFixed(0)}%`
                : "—"}
            </div>
            <p className="text-xs text-muted-foreground">Lint pass / PIO verified</p>
          </CardContent>
        </Card>
      </div>

      {/* Stage Drop-off Funnel */}
      <Card>
        <CardHeader>
          <CardTitle>Stage Drop-off Funnel</CardTitle>
          <CardDescription>Distribution of RTI applications across lifecycle stages.</CardDescription>
        </CardHeader>
        <CardContent>
          {overview && Object.keys(overview.stage_funnel).length > 0 ? (
            <div className="flex flex-wrap gap-3">
              {Object.entries(overview.stage_funnel).map(([stage, count]) => (
                <div
                  key={stage}
                  className="flex items-center gap-2 rounded-lg border bg-muted/40 px-3 py-2 text-sm"
                >
                  <span className="font-medium capitalize">{stage.replace(/_/g, " ")}</span>
                  <Badge variant="secondary">{count}</Badge>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No RTI applications recorded yet.</p>
          )}
        </CardContent>
      </Card>

      {/* Searchable Users Table */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Users & Agent Usage</CardTitle>
            <CardDescription>PII is masked by default. Click a user to inspect details.</CardDescription>
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search user ID, email, role..."
              aria-label="Search users"
              className="w-full rounded-md border border-input bg-background pl-8 pr-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-muted-foreground">
                  <th className="py-2 pr-4 font-medium">User</th>
                  <th className="py-2 pr-4 font-medium">Role</th>
                  <th className="py-2 pr-4 font-medium">Lang</th>
                  <th className="py-2 pr-4 font-medium">RTIs</th>
                  <th className="py-2 pr-4 font-medium">Eval Runs</th>
                  <th className="py-2 pr-4 font-medium">Avg Latency</th>
                  <th className="py-2 pr-4 font-medium">Est. Cost</th>
                  <th className="py-2 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((u) => (
                  <tr key={u.id} className="border-b last:border-0">
                    <td className="py-2.5 pr-4">
                      <div className="font-medium">{u.email_masked ?? u.phone_masked ?? u.id.slice(0, 8)}</div>
                      <div className="font-mono text-xs text-muted-foreground">{u.id}</div>
                    </td>
                    <td className="py-2.5 pr-4">
                      <Badge variant={u.role === "admin" ? "default" : "outline"}>{u.role}</Badge>
                    </td>
                    <td className="py-2.5 pr-4 uppercase">{u.preferred_language}</td>
                    <td className="py-2.5 pr-4">{u.rti_count}</td>
                    <td className="py-2.5 pr-4">{u.eval_run_count}</td>
                    <td className="py-2.5 pr-4">{u.avg_latency_ms.toFixed(0)} ms</td>
                    <td className="py-2.5 pr-4">${u.total_est_cost_usd.toFixed(4)}</td>
                    <td className="py-2.5 text-right">
                      <Button asChild size="sm" variant="outline">
                        <Link to={`/admin/users/${u.id}`}>Inspect</Link>
                      </Button>
                    </td>
                  </tr>
                ))}
                {filteredUsers.length === 0 && (
                  <tr>
                    <td colSpan={8} className="py-6 text-center text-muted-foreground">
                      {usersQuery.isLoading ? "Loading users..." : "No matching users found."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {usersQuery.data && usersQuery.data.total > usersQuery.data.page_size && (
            <div className="mt-4 flex items-center justify-between">
              <span className="text-xs text-muted-foreground">
                Page {page} of {Math.ceil(usersQuery.data.total / usersQuery.data.page_size)}
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page * usersQuery.data.page_size >= usersQuery.data.total}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
