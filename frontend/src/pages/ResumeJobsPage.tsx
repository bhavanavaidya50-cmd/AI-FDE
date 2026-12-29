import React, { useCallback, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  BriefcaseBusiness,
  CheckCircle2,
  ExternalLink,
  FileText,
  MapPin,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { api } from '@/services/api';
import type { JobCard, JobsResult, ResumeUpload } from '@/types';
import { Badge, Button, Card, Input } from '@/components/ui/primitives';
import { formatBytes, formatDate } from '@/utils/format';

export function ResumeJobsPage() {
  const queryClient = useQueryClient();
  const [dragActive, setDragActive] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [selectedResumeId, setSelectedResumeId] = useState<string | null>(null);
  const [keyword, setKeyword] = useState('');
  const [location, setLocation] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [sortOrder, setSortOrder] = useState<'desc' | 'asc'>('desc');
  const [jobsResult, setJobsResult] = useState<JobsResult | null>(null);

  const { data: resumes = [], isLoading: loadingResumes } = useQuery({
    queryKey: ['resumes'],
    queryFn: api.listResumes,
  });

  const activeResume: ResumeUpload | undefined =
    resumes.find((r) => r.id === selectedResumeId) || resumes[0];

  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.uploadResume(file),
    onSuccess: (created) => {
      setUploadError(null);
      setSelectedResumeId(created.id);
      queryClient.invalidateQueries({ queryKey: ['resumes'] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : 'Upload failed.');
    },
  });

  const analyzeMutation = useMutation({
    mutationFn: (id: string) => api.analyzeResume(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['resumes'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteResume(id),
    onSuccess: () => {
      setSelectedResumeId(null);
      queryClient.invalidateQueries({ queryKey: ['resumes'] });
    },
  });

  const searchJobsMutation = useMutation({
    mutationFn: () =>
      api.searchJobs({
        keyword: keyword.trim(),
        location: location.trim() || undefined,
        resume_id: activeResume?.id,
        limit: 20,
      }),
    onSuccess: (data) => setJobsResult(data),
  });

  const recommendJobsMutation = useMutation({
    mutationFn: (resumeId: string) =>
      api.recommendJobs({
        resume_id: resumeId,
        role_filter: roleFilter.trim() || undefined,
        limit: 20,
      }),
    onSuccess: (data) => setJobsResult(data),
  });

  const validateAndUpload = useCallback(
    (file: File | undefined) => {
      if (!file) return;
      const lower = file.name.toLowerCase();
      if (!lower.endsWith('.pdf') && !lower.endsWith('.docx')) {
        setUploadError('Only .pdf and .docx resume files are supported.');
        return;
      }
      if (file.size > 5 * 1024 * 1024) {
        setUploadError('Resume file must be 5 MB or smaller.');
        return;
      }
      setUploadError(null);
      uploadMutation.mutate(file);
    },
    [uploadMutation]
  );

  const displayedJobs: JobCard[] = (jobsResult?.jobs || [])
    .filter((j) =>
      roleFilter.trim()
        ? j.job_title.toLowerCase().includes(roleFilter.trim().toLowerCase()) ||
          (j.description_summary || '').toLowerCase().includes(roleFilter.trim().toLowerCase())
        : true
    )
    .sort((a, b) => (sortOrder === 'desc' ? b.match_score - a.match_score : a.match_score - b.match_score));

  return (
    <div className="mx-auto max-w-6xl space-y-8 px-4 py-8 lg:px-8">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Resume Analysis & Job Recommendations</h1>
        <p className="mt-1 text-sm text-slate-500">
          Securely parse PDF/DOCX resumes, run grounded Gemini skill analysis, and rank live jobs
          returned by the Alumnx Jobs MCP server.
        </p>
      </div>

      {/* Upload Dropzone */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="p-6 lg:col-span-5">
          <h2 className="text-base font-bold text-navy-900">Upload Resume</h2>
          <p className="mt-1 text-xs text-slate-500">
            Files are processed in memory and never exposed publicly (max 5 MB, PDF or DOCX).
          </p>

          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              validateAndUpload(e.dataTransfer.files?.[0]);
            }}
            className={`mt-4 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition ${
              dragActive
                ? 'border-teal-500 bg-teal-50/70'
                : 'border-slate-200 bg-slate-50 hover:border-teal-400 hover:bg-teal-50/30'
            }`}
          >
            <UploadCloud className="h-9 w-9 text-teal-600" />
            <span className="mt-3 text-sm font-semibold text-navy-900">
              {uploadMutation.isPending ? 'Parsing resume...' : 'Drop PDF or DOCX here'}
            </span>
            <span className="mt-1 text-xs text-slate-500">or click to browse from your device</span>
            <input
              type="file"
              accept=".pdf,.docx"
              className="hidden"
              onChange={(e) => validateAndUpload(e.target.files?.[0])}
            />
          </label>

          {uploadError && (
            <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
              {uploadError}
            </div>
          )}

          {/* Saved resumes list */}
          <div className="mt-5 space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Your Uploaded Resumes
            </div>
            {loadingResumes ? (
              <div className="text-xs text-slate-500">Loading...</div>
            ) : resumes.length === 0 ? (
              <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-500">
                No resumes uploaded yet.
              </div>
            ) : (
              resumes.map((r) => (
                <div
                  key={r.id}
                  onClick={() => setSelectedResumeId(r.id)}
                  className={`flex cursor-pointer items-center justify-between rounded-xl border p-3 transition ${
                    activeResume?.id === r.id
                      ? 'border-teal-400 bg-teal-50/60'
                      : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <FileText className="h-4 w-4 shrink-0 text-teal-600" />
                    <div className="min-w-0">
                      <div className="truncate text-xs font-semibold text-navy-900">
                        {r.original_filename}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {r.file_type.toUpperCase()} · {formatBytes(r.file_size_bytes)} ·{' '}
                        {formatDate(r.created_at)}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      deleteMutation.mutate(r.id);
                    }}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    title="Delete resume"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </Card>

        {/* Extracted Profile & AI Analysis */}
        <Card className="p-6 lg:col-span-7">
          {!activeResume?.profile ? (
            <div className="flex h-full min-h-[260px] flex-col items-center justify-center text-center">
              <Sparkles className="h-10 w-10 text-slate-300" />
              <h3 className="mt-3 text-base font-semibold text-navy-900">
                Upload a resume to inspect extracted skills
              </h3>
              <p className="mt-1 max-w-sm text-xs text-slate-500">
                PyMuPDF & python-docx extract your programming languages, frameworks, education,
                experience, projects, and certifications cleanly.
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-navy-900">
                    {activeResume.original_filename}
                  </h2>
                  <div className="mt-1 flex items-center gap-2">
                    <Badge tone="navy">Level: {activeResume.profile.experience_level}</Badge>
                    <Badge tone="teal">{activeResume.profile.skills.length} skills extracted</Badge>
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    onClick={() => analyzeMutation.mutate(activeResume.id)}
                    disabled={analyzeMutation.isPending}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    {analyzeMutation.isPending ? 'Analyzing...' : 'Run AI Analysis'}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => recommendJobsMutation.mutate(activeResume.id)}
                    disabled={recommendJobsMutation.isPending}
                  >
                    <BriefcaseBusiness className="h-3.5 w-3.5" />
                    Match Jobs
                  </Button>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl bg-slate-50 p-3">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Languages & Frameworks
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {[
                      ...activeResume.profile.programming_languages,
                      ...activeResume.profile.frameworks,
                    ].map((s) => (
                      <Badge key={s} tone="teal">
                        {s}
                      </Badge>
                    ))}
                    {activeResume.profile.programming_languages.length === 0 &&
                      activeResume.profile.frameworks.length === 0 && (
                        <span className="text-xs text-slate-400">None detected</span>
                      )}
                  </div>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Technical & AI Skills
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {activeResume.profile.technical_skills.slice(0, 14).map((s) => (
                      <Badge key={s} tone="navy">
                        {s}
                      </Badge>
                    ))}
                    {activeResume.profile.technical_skills.length === 0 && (
                      <span className="text-xs text-slate-400">None detected</span>
                    )}
                  </div>
                </div>
              </div>

              {activeResume.profile.qualifications.length > 0 && (
                <div className="rounded-xl bg-slate-50 p-3">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Education & Qualifications
                  </div>
                  <ul className="mt-1.5 space-y-1 text-xs text-navy-800">
                    {activeResume.profile.qualifications.map((q) => (
                      <li key={q}>• {q}</li>
                    ))}
                  </ul>
                </div>
              )}

              {activeResume.profile.ai_analysis && (
                <div className="rounded-2xl border border-teal-200/80 bg-teal-50/40 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-bold text-navy-900">AI Resume Analysis</span>
                    <Badge
                      tone={
                        activeResume.profile.ai_analysis.analysis_source === 'gemini_ai'
                          ? 'emerald'
                          : 'amber'
                      }
                    >
                      {activeResume.profile.ai_analysis.analysis_source === 'gemini_ai'
                        ? 'Gemini AI'
                        : 'Parser Summary (Gemini unconfigured)'}
                    </Badge>
                  </div>
                  {activeResume.profile.ai_analysis.notice && (
                    <p className="text-xs text-amber-800">{activeResume.profile.ai_analysis.notice}</p>
                  )}
                  <p className="text-xs leading-relaxed text-navy-800">
                    {activeResume.profile.ai_analysis.profile_summary}
                  </p>
                  <div className="grid gap-3 sm:grid-cols-2 text-xs">
                    <div>
                      <div className="font-semibold text-navy-900">Potential Roles</div>
                      <ul className="mt-1 space-y-0.5 text-slate-700">
                        {activeResume.profile.ai_analysis.potential_job_roles.map((r) => (
                          <li key={r}>• {r}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="font-semibold text-navy-900">Missing / Growth Skills</div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {activeResume.profile.ai_analysis.missing_or_weak_skills.map((s) => (
                          <Badge key={s} tone="amber">
                            {s}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  </div>
                  <div className="text-xs">
                    <div className="font-semibold text-navy-900">Career Recommendations</div>
                    <ul className="mt-1 space-y-1 text-slate-700">
                      {activeResume.profile.ai_analysis.career_recommendations.map((rec) => (
                        <li key={rec}>• {rec}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      {/* Alumnx Jobs MCP Search & Ranked Results */}
      <Card className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-navy-900">Alumnx Jobs MCP Search & Ranking</h2>
            <p className="text-xs text-slate-500">
              Read-only integration calling only <code>search_jobs_by_keyword</code> and{' '}
              <code>search_jobs_by_resume</code>. Zero fabricated jobs.
            </p>
          </div>
          {jobsResult?.tool_used && <Badge tone="teal">Tool used: {jobsResult.tool_used}</Badge>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (keyword.trim()) searchJobsMutation.mutate();
          }}
          className="mt-4 grid gap-3 sm:grid-cols-12"
        >
          <div className="relative sm:col-span-5">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              className="pl-10"
              placeholder="Search keyword (e.g., AI Engineer, RAG, Python)"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
            />
          </div>
          <div className="sm:col-span-3">
            <Input
              placeholder="Location (optional)"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
            />
          </div>
          <Button
            type="submit"
            className="sm:col-span-2"
            disabled={!keyword.trim() || searchJobsMutation.isPending}
          >
            {searchJobsMutation.isPending ? 'Searching...' : 'Search Jobs'}
          </Button>
          <Button
            type="button"
            variant="outline"
            className="sm:col-span-2"
            disabled={!activeResume || recommendJobsMutation.isPending}
            onClick={() => activeResume && recommendJobsMutation.mutate(activeResume.id)}
          >
            By Resume
          </Button>
        </form>

        {/* Role filter & sort */}
        {jobsResult && jobsResult.jobs.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
            <Input
              placeholder="Filter returned jobs by role or keyword..."
              className="max-w-xs"
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
            />
            <button
              type="button"
              onClick={() => setSortOrder((prev) => (prev === 'desc' ? 'asc' : 'desc'))}
              className="text-xs font-semibold text-teal-700 hover:underline"
            >
              Sort by Match % ({sortOrder === 'desc' ? 'Highest First' : 'Lowest First'})
            </button>
          </div>
        )}

        {/* MCP Unconfigured / Error State */}
        {jobsResult && jobsResult.status !== 'ok' && (
          <div className="mt-5 flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
            <div>
              <div className="font-semibold">
                {jobsResult.status === 'mcp_unconfigured'
                  ? 'Alumnx Jobs MCP Not Configured'
                  : 'Alumnx Jobs MCP Connection Error'}
              </div>
              <p className="mt-1 text-xs leading-relaxed text-amber-800">
                {jobsResult.message}
              </p>
            </div>
          </div>
        )}

        {/* Job Cards */}
        {displayedJobs.length > 0 && (
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {displayedJobs.map((job) => (
              <div
                key={job.id}
                className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-teal-300"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-base font-bold text-navy-900">{job.job_title}</h3>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        {job.company && <span className="font-medium">{job.company}</span>}
                        {job.location && (
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3 w-3" /> {job.location}
                          </span>
                        )}
                        {job.employment_type && <Badge tone="slate">{job.employment_type}</Badge>}
                      </div>
                    </div>
                    <div className="shrink-0 rounded-xl bg-teal-50 px-3 py-1.5 text-center ring-1 ring-inset ring-teal-600/20">
                      <div className="text-lg font-bold text-teal-800">{job.match_score}%</div>
                      <div className="text-[10px] font-medium text-teal-700">match</div>
                    </div>
                  </div>

                  {job.description_summary && (
                    <p className="mt-3 text-xs leading-relaxed text-slate-600">
                      {job.description_summary}
                    </p>
                  )}

                  {job.match_explanation && (
                    <p className="mt-2.5 rounded-lg bg-slate-50 p-2.5 text-[11px] text-navy-800">
                      {job.match_explanation}
                    </p>
                  )}

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {job.matching_skills.map((s) => (
                      <Badge key={`m-${s}`} tone="emerald">
                        <CheckCircle2 className="h-3 w-3" /> {s}
                      </Badge>
                    ))}
                    {job.missing_skills.slice(0, 6).map((s) => (
                      <Badge key={`x-${s}`} tone="amber">
                        Missing: {s}
                      </Badge>
                    ))}
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                  <span className="text-[11px] text-slate-500">Mode: {job.search_mode}</span>
                  {job.job_url ? (
                    <a
                      href={job.job_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:underline"
                    >
                      View Original Listing <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  ) : (
                    <span className="text-[11px] text-slate-400">No external URL returned</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
