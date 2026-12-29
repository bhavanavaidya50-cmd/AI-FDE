import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Clock,
  Coins,
  Cpu,
  MessageSquare,
  Smile,
  Sparkles,
  Users,
} from 'lucide-react';
import { api } from '@/services/api';
import { Badge, Card, Input } from '@/components/ui/primitives';
import { formatCost, formatDate, formatNumber } from '@/utils/format';

const CATEGORY_OPTIONS = [
  'All',
  'Programs and Courses',
  'Cohorts',
  'Career Guidance',
  'Job Opportunities',
  'Resume Analysis',
  'Organization Information',
  'Other',
];

const PIE_COLORS = ['#059669', '#64748b', '#e11d48'];

export function AnalyticsPage() {
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [category, setCategory] = useState('All');

  const params = {
    start: startDate || undefined,
    end: endDate || undefined,
  };

  const { data: overview } = useQuery({
    queryKey: ['analytics-overview', params],
    queryFn: () => api.analyticsOverview(params.start, params.end),
  });
  const { data: categories } = useQuery({
    queryKey: ['analytics-categories', params],
    queryFn: () => api.analyticsCategories(params.start, params.end),
  });
  const { data: sentiment } = useQuery({
    queryKey: ['analytics-sentiment', params],
    queryFn: () => api.analyticsSentiment(params.start, params.end),
  });
  const { data: feedback } = useQuery({
    queryKey: ['analytics-feedback', params],
    queryFn: () => api.analyticsFeedback(params.start, params.end),
  });
  const { data: tokens } = useQuery({
    queryKey: ['analytics-tokens', params],
    queryFn: () => api.analyticsTokens(params.start, params.end),
  });
  const { data: convTable } = useQuery({
    queryKey: ['analytics-conversations', params, category],
    queryFn: () => api.analyticsConversations(params.start, params.end, category),
  });

  const aiPieData = sentiment
    ? [
        { name: 'Positive', value: sentiment.ai_evaluated.positive },
        { name: 'Neutral', value: sentiment.ai_evaluated.neutral },
        { name: 'Negative', value: sentiment.ai_evaluated.negative },
      ]
    : [];

  const kpis = [
    {
      label: 'Total Conversations',
      value: formatNumber(overview?.total_conversations),
      icon: MessageSquare,
    },
    { label: 'Total Queries', value: formatNumber(overview?.total_queries), icon: Sparkles },
    { label: 'Total Users', value: formatNumber(overview?.total_users), icon: Users },
    { label: 'Total Tokens', value: formatNumber(overview?.total_tokens), icon: Cpu },
    {
      label: 'Estimated API Cost',
      value: formatCost(overview?.estimated_cost_usd, overview?.cost_configured),
      icon: Coins,
    },
    {
      label: 'Avg Response Time',
      value: overview?.avg_response_time_ms != null ? `${overview.avg_response_time_ms} ms` : '—',
      icon: Clock,
    },
    {
      label: 'User Satisfaction (Human)',
      value: overview?.user_satisfaction_pct != null ? `${overview.user_satisfaction_pct}%` : '—',
      icon: Smile,
    },
  ];

  const hasData = (overview?.total_conversations || 0) > 0;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Analytics Dashboard</h1>
          <p className="mt-1 text-sm text-slate-500">
            Live database metrics ({overview?.scope === 'global_admin' ? 'Admin Global Scope' : 'Personal Scope'}).
            Human feedback and AI-evaluated sentiment are strictly separated.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="h-9 w-36 text-xs"
          />
          <span className="text-xs text-slate-400">to</span>
          <Input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="h-9 w-36 text-xs"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="h-9 rounded-xl border border-slate-200 bg-white px-3 text-xs font-medium text-navy-900 focus:border-teal-500 focus:outline-none"
          >
            {CATEGORY_OPTIONS.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map(({ label, value, icon: Icon }) => (
          <Card key={label} className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">{label}</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
                <Icon className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2 text-2xl font-bold text-navy-900">{value}</div>
          </Card>
        ))}
      </div>

      {!hasData && (
        <Card className="border-dashed bg-slate-50/60 p-8 text-center">
          <p className="text-sm font-semibold text-navy-900">
            No live analytics records yet — zero dummy data shown.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Send a message in New Chat or submit feedback to populate these real-time charts.
          </p>
        </Card>
      )}

      {/* Charts Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* 1. Conversations over time */}
        <Card className="p-5">
          <h3 className="text-sm font-bold text-navy-900">Conversations Over Time</h3>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={overview?.conversations_over_time || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="conversations"
                  stroke="#0d9488"
                  fill="#ccfbf1"
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 2. Query categories */}
        <Card className="p-5">
          <h3 className="text-sm font-bold text-navy-900">Query Categories</h3>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categories?.distribution || []} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="category" width={135} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#102a43" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 3. AI-Evaluated Sentiment */}
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-navy-900">Sentiment Distribution</h3>
            <Badge tone="navy">AI Evaluated</Badge>
          </div>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={aiPieData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={52}
                  outerRadius={84}
                  paddingAngle={3}
                >
                  {aiPieData.map((_, idx) => (
                    <Cell key={idx} fill={PIE_COLORS[idx]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 4. Human Feedback Distribution */}
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-navy-900">Feedback Distribution</h3>
            <Badge tone="emerald">Human Provided</Badge>
          </div>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={feedback?.distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#059669" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 5. Input vs Output tokens */}
        <Card className="p-5">
          <h3 className="text-sm font-bold text-navy-900">Input vs Output Tokens</h3>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={tokens?.over_time || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="input_tokens" name="Input Tokens" fill="#0d9488" radius={[4, 4, 0, 0]} />
                <Bar dataKey="output_tokens" name="Output Tokens" fill="#102a43" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 6. Token usage by conversation */}
        <Card className="p-5">
          <h3 className="text-sm font-bold text-navy-900">Token Usage by Conversation</h3>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={tokens?.by_conversation || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="short_id" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="total_tokens" name="Total Tokens" fill="#0f766e" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 7. Estimated cost over time */}
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-navy-900">Estimated Cost Over Time (USD)</h3>
            {!tokens?.cost_configured && <Badge tone="amber">Pricing not configured</Badge>}
          </div>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={tokens?.over_time || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="estimated_cost_usd"
                  name="Est. Cost ($)"
                  stroke="#059669"
                  strokeWidth={2}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* 8. Human vs AI-Evaluated Comparison */}
        <Card className="p-5">
          <h3 className="text-sm font-bold text-navy-900">
            Human Feedback vs AI-Evaluated Sentiment
          </h3>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sentiment?.comparison || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="human_provided" name="Human Provided" fill="#059669" radius={[4, 4, 0, 0]} />
                <Bar dataKey="ai_evaluated" name="AI Evaluated" fill="#334e68" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Conversation Analytics Table */}
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-bold text-navy-900">
            Conversation Analytics ({convTable?.total || 0})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Conversation ID</th>
                <th className="px-4 py-3">User ID</th>
                <th className="px-4 py-3">Messages</th>
                <th className="px-4 py-3">Tokens</th>
                <th className="px-4 py-3">Est. Cost</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Sentiment</th>
                <th className="px-4 py-3">Feedback Source</th>
                <th className="px-4 py-3">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(convTable?.conversations || []).length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-400">
                    No conversations match the current filters.
                  </td>
                </tr>
              ) : (
                convTable?.conversations.map((row) => (
                  <tr key={row.conversation_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono text-[11px] text-navy-800">
                      {row.conversation_id.slice(0, 8)}...
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                      {row.user_id.slice(0, 8)}...
                    </td>
                    <td className="px-4 py-3">{row.message_count}</td>
                    <td className="px-4 py-3">{formatNumber(row.total_tokens)}</td>
                    <td className="px-4 py-3">
                      {formatCost(row.estimated_cost_usd, row.estimated_cost_usd !== null)}
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone="teal">{row.question_category}</Badge>
                    </td>
                    <td className="px-4 py-3 capitalize">{row.sentiment}</td>
                    <td className="px-4 py-3">
                      <Badge
                        tone={row.feedback_source === 'Human Provided' ? 'emerald' : 'slate'}
                      >
                        {row.feedback_source}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-slate-500">{formatDate(row.date)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
