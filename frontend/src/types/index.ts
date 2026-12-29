export interface User {
  id: string;
  email: string;
  full_name: string;
  role: 'user' | 'admin';
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface SourceReference {
  chunk_id: string;
  section: string;
  source_url: string;
  excerpt: string;
  score: number;
}

export interface TokenUsageItem {
  stage: string;
  model_name: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number | null;
  cost_configured: boolean;
}

export interface TokenSummary {
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  total_estimated_cost_usd: number | null;
  cost_configured: boolean;
  breakdown: TokenUsageItem[];
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  sources: SourceReference[];
  latency_ms?: number | null;
  model_name?: string | null;
  created_at: string;
  feedback?: 'happy' | 'neutral' | 'not_happy' | null;
  token_summary?: TokenSummary | null;
}

export interface ConversationListItem {
  id: string;
  title: string;
  message_count: number;
  total_tokens: number;
  estimated_cost_usd: number | null;
  category?: string | null;
  sentiment?: string | null;
  feedback_source?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
  token_summary: TokenSummary;
}

export interface ChatResponse {
  conversation_id: string;
  conversation_title: string;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  category: string;
  sentiment?: string | null;
  sentiment_source: string;
  token_summary: TokenSummary;
  warning?: string | null;
}

export interface ResumeAIAnalysis {
  analysis_source: 'gemini_ai' | 'parser_summary';
  model_name?: string;
  gemini_configured?: boolean;
  notice?: string;
  profile_summary: string;
  identified_technical_skills: string[];
  missing_or_weak_skills: string[];
  experience_analysis: string;
  strengths: string[];
  potential_job_roles: string[];
  career_recommendations: string[];
}

export interface ResumeProfile {
  resume_id: string;
  skills: string[];
  technical_skills: string[];
  programming_languages: string[];
  frameworks: string[];
  education: string[];
  qualifications: string[];
  work_experience: string[];
  internships: string[];
  projects: string[];
  certifications: string[];
  experience_level: string;
  years_experience_est: number | null;
  ai_analysis: ResumeAIAnalysis | null;
}

export interface ResumeUpload {
  id: string;
  original_filename: string;
  file_type: string;
  file_size_bytes: number;
  status: string;
  created_at: string;
  profile: ResumeProfile | null;
}

export interface ScoreBreakdown {
  technical_skill_overlap: number;
  required_skill_match: number;
  relevant_experience: number;
  educational_qualification: number;
  role_relevance: number;
  seniority_compatibility: number;
}

export interface JobCard {
  id: string;
  job_title: string;
  company: string | null;
  location: string | null;
  employment_type: string | null;
  description_summary: string | null;
  job_url: string | null;
  match_score: number;
  score_breakdown: ScoreBreakdown | null;
  matching_skills: string[];
  missing_skills: string[];
  match_explanation: string | null;
  recommended_preparation: string[];
  search_mode: string;
  created_at: string;
}

export interface JobsResult {
  status: 'ok' | 'mcp_unconfigured' | 'mcp_error';
  message: string | null;
  tools_discovered: string[];
  tool_used: string | null;
  jobs: JobCard[];
}

export interface KBStatus {
  doc_url: string;
  local_file_exists: boolean;
  indexed_chunks: number;
  embedding_model: string;
  vector_backend: string;
  last_indexed_at: string | null;
  content_hash: string | null;
}

export interface SystemStatus {
  gemini_configured: boolean;
  gemini_model: string;
  pricing_configured: boolean;
  input_price_per_1m_tokens: number | null;
  output_price_per_1m_tokens: number | null;
  mcp_configured: boolean;
  database_dialect: string;
  knowledge_base: KBStatus;
}

export interface AnalyticsOverview {
  scope: string;
  total_conversations: number;
  total_queries: number;
  total_users: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number | null;
  cost_configured: boolean;
  avg_response_time_ms: number | null;
  user_satisfaction_pct: number | null;
  feedback_count: number;
  ai_sentiment_count: number;
  conversations_over_time: { date: string; conversations: number }[];
}

export interface AnalyticsCategories {
  total: number;
  distribution: { category: string; count: number; percentage: number }[];
}

export interface AnalyticsSentiment {
  ai_evaluated: {
    source: string;
    total: number;
    positive: number;
    neutral: number;
    negative: number;
  };
  human_provided: {
    source: string;
    total: number;
    happy: number;
    neutral: number;
    not_happy: number;
  };
  comparison: { label: string; human_provided: number; ai_evaluated: number }[];
}

export interface AnalyticsFeedback {
  source: string;
  total: number;
  distribution: { category: string; label: string; count: number }[];
  recent: {
    id: string;
    conversation_id: string;
    message_id: string;
    feedback_category: string;
    comment: string | null;
    created_at: string;
  }[];
}

export interface AnalyticsTokens {
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  cost_configured: boolean;
  by_stage: {
    stage: string;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    estimated_cost_usd: number | null;
  }[];
  over_time: {
    date: string;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    estimated_cost_usd: number | null;
  }[];
  by_conversation: {
    conversation_id: string;
    short_id: string;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    estimated_cost_usd: number | null;
  }[];
}

export interface AnalyticsConversations {
  total: number;
  conversations: {
    conversation_id: string;
    title: string;
    user_id: string;
    message_count: number;
    total_tokens: number;
    estimated_cost_usd: number | null;
    question_category: string;
    sentiment: string;
    feedback_source: string;
    date: string;
  }[];
}
