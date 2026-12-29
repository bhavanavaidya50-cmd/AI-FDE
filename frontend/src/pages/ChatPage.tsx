import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpen,
  Check,
  Coins,
  Copy,
  ExternalLink,
  FileUp,
  Frown,
  Meh,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Smile,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '@/services/api';
import type { ChatMessage, TokenSummary } from '@/types';
import { Badge, Button } from '@/components/ui/primitives';
import { cn } from '@/utils/cn';
import { formatCost, formatNumber, formatTime } from '@/utils/format';

const SUGGESTED_QUESTIONS = [
  'What is the AI FDE Accelerator fee and what is included in each plan?',
  'Who is Vijender Pochampally and what is his background?',
  'What does the week-by-week curriculum cover in the 6-week cohort?',
  'What is the difference between an AI Engineer and a Forward Deployed Engineer (FDE)?',
  'What is the Personalised AI Mentorship program for senior professionals?',
  'How can I contact Alumnx AI Labs?',
];

export function ChatPage() {
  const { conversationId: paramConvId } = useParams<{ conversationId?: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [activeConvId, setActiveConvId] = useState<string | undefined>(paramConvId);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [convTitle, setConvTitle] = useState<string>('New Conversation');
  const [convTokens, setConvTokens] = useState<TokenSummary | null>(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedSources, setExpandedSources] = useState<Record<string, boolean>>({});
  const [feedbackModal, setFeedbackModal] = useState<{
    messageId: string;
    category: 'happy' | 'neutral' | 'not_happy';
  } | null>(null);
  const [feedbackComment, setFeedbackComment] = useState('');

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    setActiveConvId(paramConvId);
    if (!paramConvId) {
      setMessages([]);
      setConvTitle('New Conversation');
      setConvTokens(null);
      setError(null);
    }
  }, [paramConvId]);

  const { data: loadedConv, isFetching: loadingConv } = useQuery({
    queryKey: ['conversation', paramConvId],
    queryFn: () => api.getConversation(paramConvId!),
    enabled: Boolean(paramConvId),
  });

  useEffect(() => {
    if (loadedConv) {
      setMessages(loadedConv.messages);
      setConvTitle(loadedConv.title);
      setConvTokens(loadedConv.token_summary);
    }
  }, [loadedConv]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const sendText = async (textToSend: string, regenerate = false) => {
    const trimmed = textToSend.trim();
    if (!trimmed || sending) return;
    setError(null);
    setSending(true);

    const tempUserMsg: ChatMessage | null = regenerate
      ? null
      : {
          id: `temp-${Date.now()}`,
          conversation_id: activeConvId || 'new',
          role: 'user',
          content: trimmed,
          sources: [],
          created_at: new Date().toISOString(),
        };

    if (tempUserMsg) {
      setMessages((prev) => [...prev, tempUserMsg]);
      setInput('');
    }

    try {
      const res = await api.sendMessage({
        message: trimmed,
        conversation_id: activeConvId,
        regenerate,
      });
      setActiveConvId(res.conversation_id);
      setConvTitle(res.conversation_title);
      setMessages((prev) => {
        const cleaned = tempUserMsg ? prev.filter((m) => m.id !== tempUserMsg.id) : prev;
        if (regenerate) {
          return [...cleaned, res.assistant_message];
        }
        return [...cleaned, res.user_message, res.assistant_message];
      });
      setConvTokens((prev) => {
        if (!prev) return res.token_summary;
        const totIn = prev.total_input_tokens + res.token_summary.total_input_tokens;
        const totOut = prev.total_output_tokens + res.token_summary.total_output_tokens;
        const configured = prev.cost_configured && res.token_summary.cost_configured;
        return {
          total_input_tokens: totIn,
          total_output_tokens: totOut,
          total_tokens: totIn + totOut,
          total_estimated_cost_usd:
            configured && prev.total_estimated_cost_usd !== null && res.token_summary.total_estimated_cost_usd !== null
              ? prev.total_estimated_cost_usd + res.token_summary.total_estimated_cost_usd
              : null,
          cost_configured: configured,
          breakdown: res.token_summary.breakdown,
        };
      });
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
      if (!paramConvId) {
        navigate(`/chat/${res.conversation_id}`, { replace: true });
      }
    } catch (err) {
      if (tempUserMsg) {
        setMessages((prev) => prev.filter((m) => m.id !== tempUserMsg.id));
        setInput(trimmed);
      }
      setError(err instanceof Error ? err.message : 'Failed to send message.');
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendText(input);
    }
  };

  const handleCopy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1800);
    } catch {
      // ignore clipboard restrictions
    }
  };

  const handleRegenerate = () => {
    const lastUser = [...messages].reverse().find((m) => m.role === 'user');
    if (lastUser) {
      sendText(lastUser.content, true);
    }
  };

  const handleStartNew = () => {
    setActiveConvId(undefined);
    setMessages([]);
    setConvTitle('New Conversation');
    setConvTokens(null);
    setError(null);
    navigate('/chat');
  };

  const submitFeedback = async () => {
    if (!feedbackModal || !activeConvId) return;
    try {
      await api.submitFeedback({
        conversation_id: activeConvId,
        message_id: feedbackModal.messageId,
        feedback_category: feedbackModal.category,
        comment: feedbackComment.trim() || undefined,
      });
      setMessages((prev) =>
        prev.map((m) =>
          m.id === feedbackModal.messageId ? { ...m, feedback: feedbackModal.category } : m
        )
      );
      setFeedbackModal(null);
      setFeedbackComment('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit feedback.');
    }
  };

  const lastAssistantId = [...messages].reverse().find((m) => m.role === 'assistant')?.id;

  return (
    <div className="flex h-full flex-col">
      {/* Chat Header */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-white px-4 py-3 lg:px-6">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="truncate text-sm font-bold text-navy-900">{convTitle}</h2>
            <Badge tone="teal" className="hidden sm:inline-flex">
              Grounded RAG
            </Badge>
          </div>
          <p className="text-[11px] text-slate-500">
            Answers strictly sourced from the Alumnx AI Labs Knowledge Base
          </p>
        </div>

        <div className="flex items-center gap-2">
          {convTokens && convTokens.total_tokens > 0 && (
            <div className="hidden items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-[11px] font-medium text-slate-700 md:flex">
              <Coins className="h-3.5 w-3.5 text-teal-600" />
              <span>{formatNumber(convTokens.total_tokens)} tokens</span>
              <span className="text-slate-400">·</span>
              <span>
                Est. {formatCost(convTokens.total_estimated_cost_usd, convTokens.cost_configured)}
              </span>
            </div>
          )}
          <Button variant="outline" size="sm" onClick={() => navigate('/resume-jobs')}>
            <FileUp className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Analyze Resume</span>
          </Button>
          <Button variant="primary" size="sm" onClick={handleStartNew}>
            <MessageSquarePlus className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">New Chat</span>
          </Button>
        </div>
      </div>

      {/* Messages Area */}
      <div className="chat-wallpaper flex-1 overflow-y-auto px-4 py-6 scrollbar-thin lg:px-8">
        <div className="mx-auto max-w-4xl space-y-5">
          {loadingConv && messages.length === 0 ? (
            <div className="py-16 text-center text-sm text-slate-500">Loading conversation...</div>
          ) : messages.length === 0 ? (
            <div className="py-6 sm:py-10">
              <div className="mx-auto max-w-2xl rounded-3xl border border-slate-200/80 bg-white/95 p-6 text-center shadow-soft backdrop-blur sm:p-8">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-navy-900 to-teal-600 text-white shadow-sm">
                  <Sparkles className="h-6 w-6" />
                </div>
                <h3 className="mt-4 text-xl font-bold text-navy-900">
                  Welcome to Alumnx AI
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  Ask anything about Alumnx AI Labs programs, fees, cohorts, founder background,
                  AI/FDE career advice, projects, or upload your resume to find matched jobs.
                </p>

                <div className="mt-6 grid gap-2.5 text-left sm:grid-cols-2">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => sendText(q)}
                      className="rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-xs font-medium text-navy-800 transition hover:border-teal-400 hover:bg-teal-50/70 hover:text-teal-900"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.role === 'user';
              const showSources = Boolean(expandedSources[msg.id]);

              return (
                <div
                  key={msg.id}
                  className={cn('flex', isUser ? 'justify-end' : 'justify-start')}
                >
                  <div
                    className={cn(
                      'max-w-[92%] rounded-2xl px-4 py-3 shadow-sm sm:max-w-[78%]',
                      isUser
                        ? 'rounded-br-sm bg-teal-600 text-white'
                        : 'rounded-bl-sm border border-slate-200/80 bg-white text-navy-900'
                    )}
                  >
                    <div className="whitespace-pre-wrap text-sm leading-relaxed">
                      {msg.content}
                    </div>

                    {/* Source Citations */}
                    {!isUser && msg.sources && msg.sources.length > 0 && (
                      <div className="mt-3 border-t border-slate-100 pt-2.5">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedSources((prev) => ({
                              ...prev,
                              [msg.id]: !prev[msg.id],
                            }))
                          }
                          className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:text-teal-800"
                        >
                          <BookOpen className="h-3.5 w-3.5" />
                          <span>
                            {showSources ? 'Hide' : 'Show'} {msg.sources.length} Knowledge Base
                            source{msg.sources.length > 1 ? 's' : ''}
                          </span>
                        </button>
                        {showSources && (
                          <div className="mt-2 space-y-2">
                            {msg.sources.map((src) => (
                              <div
                                key={src.chunk_id}
                                className="rounded-xl bg-slate-50 p-2.5 text-xs ring-1 ring-slate-200/70"
                              >
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-semibold text-navy-900">
                                    {src.section}
                                  </span>
                                  <div className="flex items-center gap-2">
                                    <span className="text-[10px] text-slate-500">
                                      score {src.score.toFixed(2)}
                                    </span>
                                    <a
                                      href={src.source_url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="inline-flex items-center gap-0.5 text-teal-700 hover:underline"
                                    >
                                      Doc <ExternalLink className="h-3 w-3" />
                                    </a>
                                  </div>
                                </div>
                                <p className="mt-1 text-[11px] leading-relaxed text-slate-600">
                                  {src.excerpt}
                                </p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Meta + Actions */}
                    <div
                      className={cn(
                        'mt-2 flex flex-wrap items-center justify-between gap-2 text-[10px]',
                        isUser ? 'text-teal-100' : 'text-slate-500'
                      )}
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span>{formatTime(msg.created_at)}</span>
                        {!isUser && msg.latency_ms != null && <span>· {msg.latency_ms} ms</span>}
                        {!isUser && msg.token_summary && msg.token_summary.total_tokens > 0 && (
                          <span>
                            · {formatNumber(msg.token_summary.total_tokens)} tok (
                            {formatCost(
                              msg.token_summary.total_estimated_cost_usd,
                              msg.token_summary.cost_configured
                            )}
                            )
                          </span>
                        )}
                      </div>

                      {!isUser && (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => handleCopy(msg.id, msg.content)}
                            title="Copy response"
                            className="rounded-md p-1 hover:bg-slate-100 hover:text-navy-900"
                          >
                            {copiedId === msg.id ? (
                              <Check className="h-3.5 w-3.5 text-emerald-600" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" />
                            )}
                          </button>

                          {msg.id === lastAssistantId && (
                            <button
                              type="button"
                              onClick={handleRegenerate}
                              disabled={sending}
                              title="Regenerate response"
                              className="rounded-md p-1 hover:bg-slate-100 hover:text-navy-900 disabled:opacity-40"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                          )}

                          <span className="mx-1 text-slate-300">|</span>

                          {(
                            [
                              { key: 'happy', icon: Smile, label: 'Happy', active: 'text-emerald-600 bg-emerald-50' },
                              { key: 'neutral', icon: Meh, label: 'Neutral', active: 'text-amber-600 bg-amber-50' },
                              { key: 'not_happy', icon: Frown, label: 'Not Happy', active: 'text-rose-600 bg-rose-50' },
                            ] as const
                          ).map(({ key, icon: Icon, label, active }) => (
                            <button
                              key={key}
                              type="button"
                              onClick={() => setFeedbackModal({ messageId: msg.id, category: key })}
                              title={`Feedback: ${label}`}
                              className={cn(
                                'rounded-md p-1 transition hover:bg-slate-100',
                                msg.feedback === key ? active : ''
                              )}
                            >
                              <Icon className="h-3.5 w-3.5" />
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })
          )}

          {sending && (
            <div className="flex justify-start">
              <div className="flex items-center gap-2 rounded-2xl rounded-bl-sm border border-slate-200/80 bg-white px-4 py-3 shadow-sm">
                <span className="typing-dot h-2 w-2 rounded-full bg-teal-500" />
                <span className="typing-dot h-2 w-2 rounded-full bg-teal-500" />
                <span className="typing-dot h-2 w-2 rounded-full bg-teal-500" />
                <span className="ml-1 text-xs text-slate-500">Searching Knowledge Base...</span>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      {/* Error banner */}
      {error && (
        <div className="mx-4 mb-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2 text-xs font-medium text-rose-700 lg:mx-8">
          {error}
        </div>
      )}

      {/* Composer */}
      <div className="shrink-0 border-t border-slate-200/80 bg-white px-4 py-3 lg:px-8">
        <div className="mx-auto flex max-w-4xl items-end gap-2.5">
          <button
            type="button"
            onClick={() => navigate('/resume-jobs')}
            title="Upload resume for analysis & job matching"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-slate-200 text-slate-600 transition hover:border-teal-400 hover:bg-teal-50 hover:text-teal-700"
          >
            <FileUp className="h-5 w-5" />
          </button>

          <div className="relative flex-1">
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about Alumnx programs, cohorts, career guidance... (Enter to send, Shift+Enter for new line)"
              className="max-h-36 min-h-[44px] w-full resize-none rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm text-navy-900 placeholder:text-slate-400 focus:border-teal-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          <Button
            onClick={() => sendText(input)}
            disabled={!input.trim() || sending}
            className="h-11 w-11 shrink-0 rounded-xl p-0"
            aria-label="Send message"
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Feedback Comment Modal */}
      {feedbackModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/40 p-4 backdrop-blur-[1px]">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-navy-900">
                Submit Feedback (Human Provided)
              </h3>
              <button
                onClick={() => setFeedbackModal(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Rating:{' '}
              <strong className="capitalize text-navy-800">
                {feedbackModal.category.replace('_', ' ')}
              </strong>
              . Optional comments help improve Alumnx AI.
            </p>
            <textarea
              rows={3}
              value={feedbackComment}
              onChange={(e) => setFeedbackComment(e.target.value)}
              placeholder="Share optional details about this answer..."
              className="mt-4 w-full rounded-xl border border-slate-200 p-3 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setFeedbackModal(null)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" onClick={submitFeedback}>
                Save Feedback
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
