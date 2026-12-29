import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Check,
  Edit3,
  MessageSquare,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '@/services/api';
import { Badge, Button, Card, Input } from '@/components/ui/primitives';
import { formatCost, formatDate, formatNumber } from '@/utils/format';

export function HistoryPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState('');

  const { data: conversations = [], isLoading } = useQuery({
    queryKey: ['conversations'],
    queryFn: api.listConversations,
  });

  const renameMutation = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => api.renameConversation(id, title),
    onSuccess: () => {
      setEditingId(null);
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteConversation(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
    },
  });

  const filtered = conversations.filter(
    (c) =>
      c.title.toLowerCase().includes(search.toLowerCase()) ||
      (c.category || '').toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Chat History</h1>
          <p className="mt-1 text-sm text-slate-500">
            Persistent conversations saved in the database across sessions.
          </p>
        </div>
        <Button onClick={() => navigate('/chat')}>New Conversation</Button>
      </div>

      <div className="relative mt-6 max-w-md">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <Input
          placeholder="Search conversations or categories..."
          className="pl-10"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      <div className="mt-6 space-y-3">
        {isLoading ? (
          <Card className="p-10 text-center text-sm text-slate-500">
            Loading saved conversations...
          </Card>
        ) : filtered.length === 0 ? (
          <Card className="p-12 text-center">
            <MessageSquare className="mx-auto h-10 w-10 text-slate-300" />
            <h3 className="mt-3 text-base font-semibold text-navy-900">No conversations yet</h3>
            <p className="mt-1 text-sm text-slate-500">
              Start a chat with Alumnx AI to see your saved history here.
            </p>
            <Button className="mt-5" onClick={() => navigate('/chat')}>
              Start Your First Chat
            </Button>
          </Card>
        ) : (
          filtered.map((c) => (
            <Card
              key={c.id}
              className="flex flex-col justify-between gap-4 p-4 transition hover:border-teal-300 sm:flex-row sm:items-center sm:p-5"
            >
              <div className="min-w-0 flex-1">
                {editingId === c.id ? (
                  <div className="flex items-center gap-2">
                    <Input
                      value={draftTitle}
                      onChange={(e) => setDraftTitle(e.target.value)}
                      className="h-9 max-w-sm"
                    />
                    <Button
                      size="sm"
                      onClick={() => renameMutation.mutate({ id: c.id, title: draftTitle })}
                    >
                      <Check className="h-3.5 w-3.5" />
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => setEditingId(null)}>
                      <X className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => navigate(`/chat/${c.id}`)}
                    className="block truncate text-left text-base font-semibold text-navy-900 hover:text-teal-700"
                  >
                    {c.title}
                  </button>
                )}
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  <span>{formatDate(c.updated_at)}</span>
                  <span>·</span>
                  <span>{c.message_count} messages</span>
                  <span>·</span>
                  <span>{formatNumber(c.total_tokens)} tokens</span>
                  <span>·</span>
                  <span>Est. {formatCost(c.estimated_cost_usd, c.estimated_cost_usd !== null)}</span>
                  {c.category && <Badge tone="teal">{c.category}</Badge>}
                  {c.sentiment && (
                    <Badge tone={c.feedback_source === 'Human Provided' ? 'emerald' : 'slate'}>
                      {c.sentiment} ({c.feedback_source || 'AI'})
                    </Badge>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" onClick={() => navigate(`/chat/${c.id}`)}>
                  Open
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  title="Rename"
                  onClick={() => {
                    setEditingId(c.id);
                    setDraftTitle(c.title);
                  }}
                >
                  <Edit3 className="h-4 w-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  title="Delete"
                  className="hover:bg-rose-50 hover:text-rose-600"
                  onClick={() => deleteMutation.mutate(c.id)}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
