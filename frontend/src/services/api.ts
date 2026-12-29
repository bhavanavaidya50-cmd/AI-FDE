import type {
  AnalyticsCategories,
  AnalyticsConversations,
  AnalyticsFeedback,
  AnalyticsOverview,
  AnalyticsSentiment,
  AnalyticsTokens,
  AuthResponse,
  ChatResponse,
  ConversationDetail,
  ConversationListItem,
  JobsResult,
  KBStatus,
  ResumeUpload,
  SystemStatus,
  User,
} from '@/types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';
const TOKEN_KEY = 'alumnx_ai_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail;
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((e: { msg?: string }) => e.msg).filter(Boolean).join(', ');
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

function buildQuery(params: Record<string, string | undefined>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v && v.trim()) sp.set(k, v.trim());
  });
  const str = sp.toString();
  return str ? `?${str}` : '';
}

export const api = {
  // Auth
  register: (payload: { email: string; password: string; full_name: string }) =>
    request<AuthResponse>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  login: (payload: { email: string; password: string }) =>
    request<AuthResponse>('/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  me: () => request<User>('/auth/me'),

  // Chat & Conversations
  sendMessage: (payload: { message: string; conversation_id?: string; regenerate?: boolean }) =>
    request<ChatResponse>('/chat', { method: 'POST', body: JSON.stringify(payload) }),
  listConversations: () => request<ConversationListItem[]>('/conversations'),
  getConversation: (id: string) => request<ConversationDetail>(`/conversations/${id}`),
  renameConversation: (id: string, title: string) =>
    request<ConversationListItem>(`/conversations/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),
  deleteConversation: (id: string) =>
    request<{ status: string; id: string }>(`/conversations/${id}`, { method: 'DELETE' }),

  // Feedback
  submitFeedback: (payload: {
    conversation_id: string;
    message_id: string;
    feedback_category: 'happy' | 'neutral' | 'not_happy';
    comment?: string;
  }) => request('/feedback', { method: 'POST', body: JSON.stringify(payload) }),

  // Resumes
  listResumes: () => request<ResumeUpload[]>('/resume'),
  uploadResume: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<ResumeUpload>('/resume/upload', { method: 'POST', body: fd });
  },
  getResume: (id: string) => request<ResumeUpload>(`/resume/${id}`),
  analyzeResume: (id: string) => request<ResumeUpload>(`/resume/${id}/analyze`, { method: 'POST' }),
  deleteResume: (id: string) =>
    request<{ status: string; id: string }>(`/resume/${id}`, { method: 'DELETE' }),

  // Jobs
  searchJobs: (payload: { keyword: string; location?: string; resume_id?: string; limit?: number }) =>
    request<JobsResult>('/jobs/search', { method: 'POST', body: JSON.stringify(payload) }),
  recommendJobs: (payload: { resume_id: string; role_filter?: string; limit?: number }) =>
    request<JobsResult>('/jobs/recommendations', { method: 'POST', body: JSON.stringify(payload) }),

  // Analytics
  analyticsOverview: (start_date?: string, end_date?: string) =>
    request<AnalyticsOverview>(`/analytics/overview${buildQuery({ start_date, end_date })}`),
  analyticsCategories: (start_date?: string, end_date?: string) =>
    request<AnalyticsCategories>(`/analytics/categories${buildQuery({ start_date, end_date })}`),
  analyticsSentiment: (start_date?: string, end_date?: string) =>
    request<AnalyticsSentiment>(`/analytics/sentiment${buildQuery({ start_date, end_date })}`),
  analyticsFeedback: (start_date?: string, end_date?: string) =>
    request<AnalyticsFeedback>(`/analytics/feedback${buildQuery({ start_date, end_date })}`),
  analyticsTokens: (start_date?: string, end_date?: string) =>
    request<AnalyticsTokens>(`/analytics/tokens${buildQuery({ start_date, end_date })}`),
  analyticsConversations: (start_date?: string, end_date?: string, category?: string) =>
    request<AnalyticsConversations>(
      `/analytics/conversations${buildQuery({ start_date, end_date, category })}`
    ),

  // System
  systemStatus: () => request<SystemStatus>('/system/status'),
  health: () => request<{ status: string; gemini_configured: boolean; mcp_configured: boolean; kb_indexed_chunks: number }>('/health'),
  reindexKB: () => request<KBStatus>('/system/kb/reindex', { method: 'POST' }),
  syncKB: () => request<KBStatus>('/system/kb/sync', { method: 'POST' }),
};
