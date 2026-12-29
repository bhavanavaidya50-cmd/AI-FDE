import React, { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  BriefcaseBusiness,
  CheckCircle2,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { Button, Input } from '@/components/ui/primitives';

export function AuthPage() {
  const { user, login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to="/chat" replace />;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register(fullName, email, password);
      }
      navigate('/chat');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 lg:grid lg:grid-cols-12">
      {/* Brand / Value Column */}
      <div className="relative flex flex-col justify-between overflow-hidden bg-navy-900 px-8 py-10 text-white lg:col-span-6 lg:px-14 lg:py-14">
        <div className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-teal-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 -left-24 h-80 w-80 rounded-full bg-emerald-500/15 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-teal-400 to-emerald-500 text-navy-950 shadow-lg">
            <Sparkles className="h-6 w-6" />
          </div>
          <div>
            <div className="text-lg font-bold tracking-tight">ALUMNX AI</div>
            <div className="text-xs font-medium text-teal-300">
              Your Intelligent Career Assistant
            </div>
          </div>
        </div>

        <div className="relative my-10 max-w-lg lg:my-0">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-500/15 px-3 py-1 text-xs font-medium text-teal-200 ring-1 ring-inset ring-teal-400/25">
            Alumnx AI Labs · AI FDE Talent Hunt
          </span>
          <h1 className="mt-5 text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
            Grounded AI guidance, resume intelligence & live job matching.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300 sm:text-base">
            Ask questions answered strictly from the approved Alumnx Knowledge Base, analyze your
            PDF or DOCX resume, rank live Alumnx Jobs MCP listings transparently, and monitor
            real token usage, sentiment, and analytics.
          </p>

          <div className="mt-8 space-y-3.5 text-sm text-slate-200">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-teal-400" />
              <span>
                <strong className="text-white">Zero-Hallucination RAG:</strong> Hybrid FAISS +
                BM25 retrieval with inline source references.
              </span>
            </div>
            <div className="flex items-start gap-3">
              <BriefcaseBusiness className="mt-0.5 h-5 w-5 shrink-0 text-teal-400" />
              <span>
                <strong className="text-white">Resume & Alumnx MCP Ranking:</strong> Transparent
                6-factor job match scoring with skill gap analysis.
              </span>
            </div>
            <div className="flex items-start gap-3">
              <BarChart3 className="mt-0.5 h-5 w-5 shrink-0 text-teal-400" />
              <span>
                <strong className="text-white">Full Analytics & Cost Telemetry:</strong> Real DB
                persistence separating human feedback from AI-evaluated sentiment.
              </span>
            </div>
          </div>
        </div>

        <div className="relative flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4 text-teal-400" />
          <span>Secure JWT auth · Read-only MCP allowlist · Prompt-injection guarded</span>
        </div>
      </div>

      {/* Auth Form Column */}
      <div className="flex items-center justify-center px-6 py-12 lg:col-span-6 lg:px-14">
        <div className="w-full max-w-md rounded-3xl border border-slate-200/80 bg-white p-8 shadow-soft sm:p-10">
          <div className="flex rounded-xl bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError(null);
              }}
              className={`flex-1 rounded-lg py-2 text-sm font-semibold transition ${
                mode === 'login' ? 'bg-white text-navy-900 shadow-sm' : 'text-slate-500 hover:text-navy-800'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setError(null);
              }}
              className={`flex-1 rounded-lg py-2 text-sm font-semibold transition ${
                mode === 'register' ? 'bg-white text-navy-900 shadow-sm' : 'text-slate-500 hover:text-navy-800'
              }`}
            >
              Create Account
            </button>
          </div>

          <h2 className="mt-6 text-2xl font-bold text-navy-900">
            {mode === 'login' ? 'Welcome back' : 'Get started with Alumnx AI'}
          </h2>
          <p className="mt-1.5 text-sm text-slate-500">
            {mode === 'login'
              ? 'Sign in to access your saved conversations, resumes, and analytics.'
              : 'Create your account to persist conversations and track career progress.'}
          </p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {mode === 'register' && (
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-navy-800">Full Name</label>
                <Input
                  type="text"
                  required
                  minLength={2}
                  placeholder="Enter your full name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-navy-800">Email Address</label>
              <Input
                type="email"
                required
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-navy-800">Password</label>
              <Input
                type="password"
                required
                minLength={mode === 'register' ? 8 : 1}
                placeholder={mode === 'register' ? 'At least 8 characters' : 'Enter your password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            {error && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
                {error}
              </div>
            )}

            <Button type="submit" size="lg" className="w-full" disabled={submitting}>
              {submitting
                ? 'Please wait...'
                : mode === 'login'
                  ? 'Sign In to Workspace'
                  : 'Create Account'}
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}
