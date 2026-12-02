// lib/types.ts
export interface Project {
  project_id: string;
  id?: string;
  title: string;
  created_at?: string;
}

export interface ClarificationSuggestion {
  title: string;
  description: string;
  payload?: Record<string, any>;
}

export interface ClarificationData {
  question: string;
  category: 'product_concept' | 'design_aesthetic' | 'features_and_pages' | 'general' | 'brand_identity' | 'design_fork';
  suggestions: ClarificationSuggestion[];
  round?: number;
  total_estimated_rounds?: number;
  can_skip?: boolean;
}

export interface RouteOption {
  path: string;
  label?: string;
  hasInspect?: boolean;
}

export interface GraphUpdateEvent {
  node: string;
  status: string | null;
  message: string;
  suggestions?: string[];
  clarification?: ClarificationData | null;
  routes?: RouteOption[];
}

export interface ProjectVersion {
  version: number;
  turn_id: string;
  user_prompt?: string;
  created_at?: string;
  screenshot_url?: string | null;
  files_count?: number;
  summary_message?: string | null;
}

export interface ProjectHistory {
  project_id: string;
  title?: string | null;
  user_request?: string | null;
  status: string;
  events: GraphUpdateEvent[];
  react_code?: string | null;
  generated_files?: Record<string, string> | null;
  generated_dependencies?: Record<string, string> | null;
  routes?: RouteOption[];
  screenshot_url?: string | null;
  summary_message?: string | null;
  suggestions?: string[];
  files?: string[];
  chat_turns?: ChatTurn[];
  versions?: ProjectVersion[];
  active_version?: number | null;
  active_version_turn_id?: string | null;
  error?: string | null;
}

export interface ChatTurn {
  id: string;
  userPrompt: string;
  attachedFiles?: string[];
  assistantMessage?: string | null;
  steps: GraphUpdateEvent[];
  suggestions?: string[];
  status: 'working' | 'awaiting_input' | 'completed' | 'error' | 'stopped';
  clarification?: ClarificationData | null;
  answeredClarification?: string | null;
  isClarificationResponse?: boolean;
  error?: string | null;
  react_code?: string | null;
  generated_files?: Record<string, string> | null;
  generated_dependencies?: Record<string, string> | null;
  routes?: RouteOption[];
  screenshot_url?: string | null;
  created_at?: string;
  userCreatedAt?: string | null;
  assistantCreatedAt?: string | null;
  version?: number;
  isRestore?: boolean;
  isReverted?: boolean;
  restoredFromVersion?: number;
  restoredFromTurnId?: string;
  previousVersion?: number;
  previousTurnId?: string;
}

export interface RestoreVersionResponse {
  project_id: string;
  turn_id: string;
  version: number;
  restored_from_version: number;
  restored_from_turn_id: string;
  previous_version: number;
  previous_turn_id: string;
  generated_files: Record<string, string>;
  react_code?: string | null;
  generated_dependencies?: Record<string, string>;
  routes?: RouteOption[];
  screenshot_url?: string | null;
}

export interface PrepareEditResponse {
  project_id: string;
  mode: 'restored_before' | 'reset_fresh';
  restored_from_version: number | null;
  restored_from_turn_id: string | null;
  generated_files?: Record<string, string> | null;
  react_code?: string | null;
  generated_dependencies?: Record<string, string>;
  routes?: RouteOption[];
  screenshot_url?: string | null;
}

export interface ProjectFileDetail {
  name: string;
  category: 'document' | 'image' | 'video';
  extension: string;
  size: number;
  created_at: string;
  url: string | null;
  collection_ids?: string[];
}

export interface ProjectCollection {
  id: string;
  name: string;
  project_id: string;
  created_at?: string;
  file_count: number;
  filenames: string[];
}