import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CheckCircle2,
  Database,
  ExternalLink,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAuth } from '@/hooks/useAuth';
import { Badge, Button, Card } from '@/components/ui/primitives';

export function SettingsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const { data: status, isLoading } = useQuery({
    queryKey: ['system-status'],
    queryFn: api.systemStatus,
  });

  const reindexMutation = useMutation({
    mutationFn: api.reindexKB,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['system-status'] });
      queryClient.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const syncMutation = useMutation({
    mutationFn: api.syncKB,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['system-status'] });
      queryClient.invalidateQueries({ queryKey: ['health'] });
    },
  });

  const StatusPill = ({ ok, label }: { ok: boolean; label: string }) => (
    <Badge tone={ok ? 'emerald' : 'amber'}>
      {ok ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
      {label}
    </Badge>
  );

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8 lg:px-8">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Settings & System Health</h1>
        <p className="mt-1 text-sm text-slate-500">
          Inspect live integration status without exposing any secret keys or credentials.
        </p>
      </div>

      <Card className="p-6">
        <div className="flex items-center gap-2 text-base font-bold text-navy-900">
          <ShieldCheck className="h-5 w-5 text-teal-600" />
          Account Profile
        </div>
        <div className="mt-4 grid gap-4 text-sm sm:grid-cols-3">
          <div>
            <div className="text-xs text-slate-500">Name</div>
            <div className="font-semibold text-navy-900">{user?.full_name}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">Email</div>
            <div className="font-semibold text-navy-900">{user?.email}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">Role</div>
            <Badge tone={user?.role === 'admin' ? 'navy' : 'teal'} className="mt-0.5 capitalize">
              {user?.role}
            </Badge>
          </div>
        </div>
      </Card>

      <Card className="p-6">
        <div className="flex items-center gap-2 text-base font-bold text-navy-900">
          <Database className="h-5 w-5 text-teal-600" />
          Integrations & Environment Status
        </div>
        {isLoading || !status ? (
          <p className="mt-4 text-xs text-slate-500">Checking backend configuration...</p>
        ) : (
          <div className="mt-4 divide-y divide-slate-100 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div>
                <div className="font-semibold text-navy-900">Google Gemini API</div>
                <div className="text-xs text-slate-500">Model: {status.gemini_model}</div>
              </div>
              <StatusPill
                ok={status.gemini_configured}
                label={status.gemini_configured ? 'Configured' : 'Set GEMINI_API_KEY'}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div>
                <div className="font-semibold text-navy-900">Token Pricing Configuration</div>
                <div className="text-xs text-slate-500">
                  {status.pricing_configured
                    ? `Input: $${status.input_price_per_1m_tokens}/1M · Output: $${status.output_price_per_1m_tokens}/1M`
                    : 'Rates are never invented; configure GEMINI_INPUT/OUTPUT_PRICE_PER_1M_TOKENS.'}
                </div>
              </div>
              <StatusPill
                ok={status.pricing_configured}
                label={status.pricing_configured ? 'Configured' : 'Unconfigured'}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div>
                <div className="font-semibold text-navy-900">Alumnx Jobs MCP Server</div>
                <div className="text-xs text-slate-500">
                  Read-only allowlist (post_job strictly blocked)
                </div>
              </div>
              <StatusPill
                ok={status.mcp_configured}
                label={status.mcp_configured ? 'Configured' : 'Set ALUMNX_MCP_URL'}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div>
                <div className="font-semibold text-navy-900">Database Backend</div>
                <div className="text-xs text-slate-500">
                  Active SQLAlchemy dialect: {status.database_dialect}
                </div>
              </div>
              <Badge tone="navy">{status.database_dialect.toUpperCase()}</Badge>
            </div>
          </div>
        )}
      </Card>

      {status && (
        <Card className="p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-navy-900">Alumnx Knowledge Base Index</h2>
              <p className="text-xs text-slate-500">
                {status.knowledge_base.indexed_chunks} chunks indexed · Backend:{' '}
                {status.knowledge_base.vector_backend}
              </p>
            </div>
            <a
              href={status.knowledge_base.doc_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:underline"
            >
              Open Google Doc <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>

          <div className="mt-4 flex flex-wrap gap-2 text-xs text-slate-600">
            <span>Embedding model: <strong>{status.knowledge_base.embedding_model}</strong></span>
            <span>·</span>
            <span>
              Hash: <code>{status.knowledge_base.content_hash?.slice(0, 12) || '—'}</code>
            </span>
          </div>

          {user?.role === 'admin' ? (
            <div className="mt-5 flex flex-wrap gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => reindexMutation.mutate()}
                disabled={reindexMutation.isPending}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                {reindexMutation.isPending ? 'Re-indexing...' : 'Re-index Local KB'}
              </Button>
              <Button
                size="sm"
                onClick={() => syncMutation.mutate()}
                disabled={syncMutation.isPending}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                {syncMutation.isPending ? 'Syncing...' : 'Sync from Google Docs'}
              </Button>
            </div>
          ) : (
            <p className="mt-4 text-xs text-slate-500">
              Knowledge base re-indexing and Google Docs sync are restricted to administrator
              accounts.
            </p>
          )}
        </Card>
      )}
    </div>
  );
}
