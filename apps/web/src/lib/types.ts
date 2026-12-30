export interface User {
  has_password?: boolean;
  id: string;
  email: string;
  plan: 'free' | 'plus' | string;
  default_mode: 'cloud' | 'private' | string;
  profile_text: string;
  audio_retention_days: number;
  transcript_retention_days: number | null;
  email_verified: boolean;
  created_at?: string;
}

export type MeetingStatus =
  | 'created'
  | 'uploading'
  | 'queued'
  | 'processing'
  | 'done'
  | 'failed'
  | string;

export interface Meeting {
  id: string;
  title: string;
  source: 'upload' | 'live' | string;
  language: string;
  mode?: 'cloud' | 'private' | string;
  use_kb?: boolean;
  status: MeetingStatus;
  error_code?: string | null;
  duration_sec?: number | null;
  audio_url?: string | null;
  created_at: string;
  stage?: string | null;
  progress?: number | null;
}

export interface Segment {
  idx: number;
  start_ms: number;
  end_ms: number;
  speaker: string | null;
  language?: 'id' | 'en' | null;
  text: string;
  edited?: boolean;
}

export interface ActionItem {
  task: string;
  owner?: string | null;
  due?: string | null;
  ref_start_ms?: number | null;
  done?: boolean;
}

export interface Summary {
  model?: string;
  summary_md: string;
  action_items: ActionItem[];
}

export interface Citation {
  speaker?: string;
  quote?: string;
  ref: string;
  type: 'transcript' | 'document' | 'live' | string;
  start_ms?: number | null;
  end_ms?: number | null;
  document_id?: string | null;
  filename?: string | null;
  page?: number | null;
}

export interface KbDocument {
  id: string;
  filename: string;
  status: 'queued' | 'processing' | 'indexed' | 'failed' | string;
  bytes?: number | null;
  size_bytes?: number | null;
  error_code?: string | null;
  created_at: string;
}

export interface Usage {
  introductory?: boolean;
  verification_required?: boolean;
  plan: string;
  minutes_used: number;
  minutes_limit: number;
  asks_today: number;
  asks_limit: number;
  input_tokens_used?: number;
  output_tokens_used?: number;
  docs_count: number;
  docs_limit: number;
  kb_bytes: number;
  kb_bytes_limit: number;
}

export interface ApiToken {
  id: string;
  name: string;
  created_at?: string;
  revoked_at?: string | null;
  last_used_at?: string | null;
  expires_at?: string;
  token?: string;
}
