import { apiClient, getAuthToken } from './apiClient';
import { API_BASE } from './apiConfig';
import { Project, ProjectHistory, ProjectFileDetail, ProjectCollection, RestoreVersionResponse, PrepareEditResponse } from './types';



export async function createProject(): Promise<Project> {
  try {
    const data = await apiClient<Project & { id?: string }>('/projects', { method: 'POST' });
    return {
      ...data,
      project_id: data.project_id || data.id || '',
      title: data.title || 'New Project',
    };
  } catch (error) {
    console.error('[API Error] createProject failed:', error);
    throw error;
  }
}

export async function getProjects(): Promise<Project[]> {
  try {
    const data = await apiClient<Array<Project & { id?: string }>>('/projects');
    return (data || []).map((p) => ({
      ...p,
      project_id: p.project_id || p.id || '',
    }));
  } catch (error) {
    console.error('[API Error] getProjects failed:', error);
    return [];
  }
}

export async function deleteProject(projectId: string): Promise<boolean> {
  try {
    await apiClient(`/projects/${projectId}`, { method: 'DELETE' });
    return true;
  } catch (error) {
    console.error(`[API Error] deleteProject failed for ${projectId}:`, error);
    throw error;
  }
}

export async function renameProject(projectId: string, title: string): Promise<Project> {
  try {
    const data = await apiClient<Project & { id?: string }>(`/projects/${projectId}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    });
    return {
      ...data,
      project_id: data.project_id || data.id || projectId,
      title: data.title || title,
    };
  } catch (error) {
    console.error(`[API Error] renameProject failed for ${projectId}:`, error);
    throw error;
  }
}

export async function getUploadUrl(projectId: string, filename: string) {
  try {
    return await apiClient<{ signed_url: string; file_path: string }>(
      `/projects/${projectId}/upload-url?filename=${encodeURIComponent(filename)}`,
      { method: 'POST' }
    );
  } catch (error) {
    console.error(`[API Error] getUploadUrl failed for ${filename}:`, error);
    throw error;
  }
}

export async function getFileUrl(projectId: string, filename: string): Promise<string> {
  try {
    const res = await apiClient<{ url: string }>(
      `/projects/${projectId}/files/${encodeURIComponent(filename)}/url`
    );
    return res.url || '';
  } catch (error) {
    console.error(`[API Error] getFileUrl failed for ${filename}:`, error);
    return '';
  }
}

export async function triggerIngestion(projectId: string, filename: string) {
  try {
    return await apiClient<{ message: string }>(
      `/projects/${projectId}/ingest?filename=${filename}`,
      { method: 'POST' }
    );
  } catch (error) {
    console.error(`[API Error] triggerIngestion failed for ${filename}:`, error);
    throw error;
  }
}

export async function getProjectHistory(projectId: string): Promise<ProjectHistory> {
  try {
    return await apiClient<ProjectHistory>(`/projects/${projectId}/history`);
  } catch (error) {
    console.error(`[API Error] getProjectHistory failed for ${projectId}:`, error);
    return {
      project_id: projectId,
      user_request: null,
      status: 'idle',
      events: [],
      react_code: null,
      screenshot_url: null,
    };
  }
}

export async function getGenerationStatus(projectId: string): Promise<{ project_id: string; is_running: boolean; status: string; events_count: number }> {
  try {
    return await apiClient<{ project_id: string; is_running: boolean; status: string; events_count: number }>(`/projects/${projectId}/status`);
  } catch (error) {
    return {
      project_id: projectId,
      is_running: false,
      status: 'idle',
      events_count: 0,
    };
  }
}

export async function stopGeneration(projectId: string): Promise<{ project_id: string; stopped: boolean }> {
  try {
    return await apiClient<{ project_id: string; stopped: boolean }>(`/projects/${projectId}/stop`, {
      method: 'POST',
    });
  } catch (error) {
    console.error(`[API Error] stopGeneration failed for ${projectId}:`, error);
    return {
      project_id: projectId,
      stopped: false,
    };
  }
}

export async function transcribeAudio(audioBlob: Blob): Promise<string> {
  try {
    const formData = new FormData();
    const ext = audioBlob.type.includes('mp4') ? 'mp4' : audioBlob.type.includes('wav') ? 'wav' : 'webm';
    formData.append('file', audioBlob, `voice-input.${ext}`);

    const res = await apiClient<{ text: string }>('/transcribe', {
      method: 'POST',
      body: formData,
    });

    return res?.text || '';
  } catch (error) {
    console.error('[API Error] transcribeAudio failed:', error);
    throw error;
  }
}

export async function getProjectFilesDetailed(projectId: string): Promise<{ files: string[]; file_details: ProjectFileDetail[] }> {
  try {
    return await apiClient<{ files: string[]; file_details: ProjectFileDetail[] }>(`/projects/${projectId}/files`);
  } catch (error) {
    console.error(`[API Error] getProjectFilesDetailed failed for ${projectId}:`, error);
    return { files: [], file_details: [] };
  }
}

export async function deleteProjectFile(projectId: string, filename: string): Promise<boolean> {
  try {
    await apiClient(`/projects/${projectId}/files/${encodeURIComponent(filename)}`, { method: 'DELETE' });
    return true;
  } catch (error) {
    console.error(`[API Error] deleteProjectFile failed for ${filename}:`, error);
    return false;
  }
}

export async function getProjectCollections(projectId: string): Promise<ProjectCollection[]> {
  try {
    const res = await apiClient<{ collections: ProjectCollection[] }>(`/projects/${projectId}/collections`);
    return res.collections || [];
  } catch (error) {
    console.error(`[API Error] getProjectCollections failed for ${projectId}:`, error);
    return [];
  }
}

export async function createProjectCollection(projectId: string, name: string): Promise<ProjectCollection | null> {
  try {
    const res = await apiClient<{ collection: ProjectCollection }>(`/projects/${projectId}/collections`, {
      method: 'POST',
      body: JSON.stringify({ name }),
      headers: { 'Content-Type': 'application/json' },
    });
    return res.collection || null;
  } catch (error) {
    console.error(`[API Error] createProjectCollection failed:`, error);
    return null;
  }
}

export async function deleteProjectCollection(projectId: string, collectionId: string): Promise<boolean> {
  try {
    await apiClient(`/projects/${projectId}/collections/${collectionId}`, { method: 'DELETE' });
    return true;
  } catch (error) {
    console.error(`[API Error] deleteProjectCollection failed:`, error);
    return false;
  }
}

export async function addFilesToCollection(projectId: string, collectionId: string, filenames: string[]): Promise<boolean> {
  try {
    await apiClient(`/projects/${projectId}/collections/${collectionId}/files`, {
      method: 'POST',
      body: JSON.stringify({ filenames }),
      headers: { 'Content-Type': 'application/json' },
    });
    return true;
  } catch (error) {
    console.error(`[API Error] addFilesToCollection failed:`, error);
    return false;
  }
}

export async function removeFileFromCollection(projectId: string, collectionId: string, filename: string): Promise<boolean> {
  try {
    await apiClient(`/projects/${projectId}/collections/${collectionId}/files/${encodeURIComponent(filename)}`, {
      method: 'DELETE',
    });
    return true;
  } catch (error) {
    console.error(`[API Error] removeFileFromCollection failed:`, error);
    return false;
  }
}

export async function restoreProjectVersion(
  projectId: string,
  turnId?: string
): Promise<RestoreVersionResponse> {
  return await apiClient<RestoreVersionResponse>(`/projects/${projectId}/restore`, {
    method: 'POST',
    body: JSON.stringify(turnId ? { turn_id: turnId } : {}),
  });
}

export async function prepareEditTurn(
  projectId: string,
  turnId: string
): Promise<PrepareEditResponse> {
  return await apiClient<PrepareEditResponse>(`/projects/${projectId}/prepare-edit`, {
    method: 'POST',
    body: JSON.stringify({ turn_id: turnId }),
  });
}

export interface AuthProfileResponse {
  id: string;
  email: string;
  full_name?: string | null;
  role: 'admin' | 'user';
  is_admin: boolean;
  pro_access: boolean;
  is_unlimited: boolean;
  builds_used: number;
  build_limit: number;
  builds_remaining: number | null;
  access_request_status: 'none' | 'pending' | 'approved' | 'rejected';
}

export interface AdminProAccessRequest {
  id: string;
  user_id?: string | null;
  email: string;
  full_name?: string | null;
  company_name?: string | null;
  note?: string | null;
  status: 'pending' | 'approved' | 'rejected';
  reviewed_at?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export async function getAuthProfile(): Promise<AuthProfileResponse> {
  return await apiClient<AuthProfileResponse>('/auth/me');
}

export async function requestProAccess(
  companyName: string,
  note?: string
): Promise<{
  status: 'pending' | 'approved';
  pro_access: boolean;
  message: string;
}> {
  return await apiClient('/auth/request-pro-access', {
    method: 'POST',
    body: JSON.stringify({
      company_name: companyName.trim(),
      note: note?.trim() || undefined,
    }),
  });
}

export async function listAdminProRequests(): Promise<AdminProAccessRequest[]> {
  const res = await apiClient<{ requests: AdminProAccessRequest[] }>('/auth/admin/pro-requests');
  return res.requests || [];
}

export async function decideAdminProRequest(
  requestId: string,
  action: 'approve' | 'reject' | 'revoke'
): Promise<{ id: string; status: string; pro_access: boolean }> {
  return await apiClient(`/auth/admin/pro-requests/${requestId}/decision`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  });
}

export async function grantAdminProAccess(
  email: string,
  companyName?: string,
  note?: string
): Promise<{ email: string; status: string; pro_access: boolean }> {
  return await apiClient('/auth/admin/pro-grant', {
    method: 'POST',
    body: JSON.stringify({
      email: email.trim(),
      company_name: companyName?.trim() || undefined,
      note: note?.trim() || undefined,
    }),
  });
}

// ── Project Sharing & Public Viewer APIs ─────────────────────────────

export type CollaboratorRole = 'editor' | 'viewer';

export interface ProjectCollaborator {
  id: string;
  user_id?: string | null;
  email: string;
  name: string;
  avatar_url?: string | null;
  role: CollaboratorRole;
  pending: boolean;
  created_at?: string | null;
  email_sent?: boolean;
  email_provider?: string | null;
  email_error?: string | null;
  invite_url?: string | null;
}

export interface ProjectShareSettings {
  project_id: string;
  title: string;
  access_role: 'owner' | 'editor' | 'viewer';
  owner: {
    id: string;
    name: string;
    email: string;
    avatar_url?: string | null;
  };
  public_share_enabled: boolean;
  public_share_token: string | null;
  collaborators: ProjectCollaborator[];
}

export interface PublicSharedProject {
  project_id: string;
  title: string;
  owner_name: string;
  routes: Array<{ path: string; label?: string }>;
  has_preview: boolean;
  bundle_id: string | null;
  preview_path: string | null;
  updated_at?: string | null;
}

export async function getProjectShareSettings(projectId: string): Promise<ProjectShareSettings> {
  return await apiClient<ProjectShareSettings>(`/projects/${projectId}/share`);
}

export async function updatePublicShareSettings(
  projectId: string,
  enabled: boolean,
  regenerateToken = false
): Promise<ProjectShareSettings> {
  return await apiClient<ProjectShareSettings>(`/projects/${projectId}/share/public`, {
    method: 'PATCH',
    body: JSON.stringify({ enabled, regenerate_token: regenerateToken }),
  });
}

export async function inviteProjectCollaborator(
  projectId: string,
  email: string,
  role: CollaboratorRole
): Promise<ProjectCollaborator> {
  return await apiClient<ProjectCollaborator>(`/projects/${projectId}/share/collaborators`, {
    method: 'POST',
    body: JSON.stringify({ email: email.trim(), role }),
  });
}

export async function updateProjectCollaboratorRole(
  projectId: string,
  collaboratorId: string,
  role: CollaboratorRole
): Promise<{ id: string; role: CollaboratorRole }> {
  return await apiClient(`/projects/${projectId}/share/collaborators/${collaboratorId}`, {
    method: 'PATCH',
    body: JSON.stringify({ role }),
  });
}

export async function removeProjectCollaborator(
  projectId: string,
  collaboratorId: string
): Promise<{ removed: boolean; id: string }> {
  return await apiClient(`/projects/${projectId}/share/collaborators/${collaboratorId}`, {
    method: 'DELETE',
  });
}

export async function getPublicSharedProject(shareToken: string): Promise<PublicSharedProject> {
  const res = await fetch(`${API_BASE}/share/${encodeURIComponent(shareToken)}`, {
    cache: 'no-store',
  });
  if (!res.ok) {
    let detail = 'This shared link is unavailable or has been disabled.';
    try {
      const err = await res.json();
      if (err?.detail) detail = String(err.detail);
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return (await res.json()) as PublicSharedProject;
}

export async function downloadProjectExport(
  projectId: string,
  format: 'zip' | 'html',
  options?: { turnId?: string | null; fallbackTitle?: string }
): Promise<string> {
  const token = await getAuthToken();
  const headers = new Headers();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const query = options?.turnId
    ? `?turn_id=${encodeURIComponent(options.turnId)}`
    : '';
  const response = await fetch(
    `${API_BASE}/projects/${encodeURIComponent(projectId)}/export/${format}${query}`,
    {
      method: 'GET',
      headers,
    }
  );

  if (!response.ok) {
    if (response.status === 401 && typeof window !== 'undefined') {
      localStorage.removeItem('auth_token');
      window.location.href = '/login';
      throw new Error('Session expired. Please log in again.');
    }
    const errData = await response.json().catch(() => ({}));
    throw new Error(
      errData.detail || `Export failed (${response.status} ${response.statusText})`
    );
  }

  const disposition = response.headers.get('Content-Disposition') || '';
  const filenameMatch =
    /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition);
  const rawFallback =
    (options?.fallbackTitle || 'forgeui-app')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 48) || 'forgeui-app';
  const filename = decodeURIComponent(
    (filenameMatch?.[1] || filenameMatch?.[2] || `${rawFallback}.${format}`).trim()
  );

  const blob = await response.blob();
  const blobUrl = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement('a');
    anchor.href = blobUrl;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1500);
  }

  return filename;
}

export interface GitHubConnection {
  id: string;
  github_user_id: string;
  github_login: string;
  github_name?: string | null;
  avatar_url?: string | null;
}

export interface GitHubRepoSummary {
  id: number;
  name: string;
  full_name: string;
  owner: string;
  description: string;
  private: boolean;
  default_branch: string;
  html_url: string;
}

export interface GitHubRepoDiffItem {
  path: string;
  status: 'added' | 'modified' | 'deleted';
}

export interface GitHubProjectSync {
  id: string;
  connection_id: string;
  repo_owner: string;
  repo_name: string;
  repo_full_name: string;
  repo_url: string;
  is_private: boolean;
  branch: string;
  last_synced_commit_sha?: string | null;
  last_synced_at?: string | null;
}

export interface GitHubProjectStatus {
  oauth_configured: boolean;
  connections: GitHubConnection[];
  sync: GitHubProjectSync | null;
  diff: {
    status: 'in_sync' | 'ahead' | 'empty';
    changed_count: number;
    changed_files: GitHubRepoDiffItem[];
    remote_commit_sha?: string | null;
  } | null;
  error?: string | null;
}

export async function getProjectGitHubStatus(
  projectId: string,
  options?: { turnId?: string | null; connectionId?: string | null }
): Promise<GitHubProjectStatus> {
  const params = new URLSearchParams();
  if (options?.turnId) params.set('turn_id', options.turnId);
  if (options?.connectionId) params.set('connection_id', options.connectionId);
  const qs = params.toString();
  return await apiClient<GitHubProjectStatus>(
    `/projects/${encodeURIComponent(projectId)}/github/status${qs ? `?${qs}` : ''}`
  );
}

export async function startGitHubOAuthPopup(
  projectId?: string
): Promise<{ authorize_url: string }> {
  const params = new URLSearchParams();
  if (projectId) params.set('project_id', projectId);
  if (typeof window !== 'undefined') params.set('origin', window.location.origin);
  return await apiClient<{ authorize_url: string }>(
    `/github/oauth/start?${params.toString()}`
  );
}

export async function listGitHubRepos(
  connectionId: string
): Promise<GitHubRepoSummary[]> {
  const res = await apiClient<{ repos: GitHubRepoSummary[] }>(
    `/github/connections/${encodeURIComponent(connectionId)}/repos`
  );
  return res.repos || [];
}

export async function disconnectGitHubAccount(
  connectionId: string
): Promise<{ disconnected: boolean; id: string }> {
  return await apiClient<{ disconnected: boolean; id: string }>(
    `/github/connections/${encodeURIComponent(connectionId)}`,
    { method: 'DELETE' }
  );
}

export async function createAndPushGitHubRepo(
  projectId: string,
  payload: {
    connection_id?: string | null;
    name: string;
    description?: string;
    private: boolean;
    commit_message?: string;
    turn_id?: string | null;
  }
): Promise<{
  sync: GitHubProjectSync;
  commit_sha?: string | null;
  commit_url?: string | null;
}> {
  return await apiClient(`/projects/${encodeURIComponent(projectId)}/github/repos`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function linkExistingGitHubRepo(
  projectId: string,
  payload: { connection_id: string; repo_full_name: string }
): Promise<{ sync: GitHubProjectSync }> {
  return await apiClient(`/projects/${encodeURIComponent(projectId)}/github/link`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function unlinkGitHubRepo(
  projectId: string
): Promise<{ unlinked: boolean }> {
  return await apiClient(`/projects/${encodeURIComponent(projectId)}/github/link`, {
    method: 'DELETE',
  });
}

export async function pushProjectToGitHub(
  projectId: string,
  payload: {
    connection_id?: string | null;
    commit_message: string;
    turn_id?: string | null;
  }
): Promise<{
  pushed: boolean;
  commit_sha?: string | null;
  commit_url?: string | null;
  files_uploaded: number;
  last_synced_at: string;
}> {
  return await apiClient(`/projects/${encodeURIComponent(projectId)}/github/push`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export interface ProjectMcpConfig {
  project_id: string;
  title: string;
  server_name: string;
  endpoint_url: string;
  token_url: string;
  token: string;
  token_masked: string;
  cursor_config: { mcpServers: Record<string, { url: string; headers?: Record<string, string> }> };
  antigravity_config: { mcpServers: Record<string, { url: string }> };
  tools: { name: string; description: string }[];
}

export async function getProjectMcpConfig(projectId: string): Promise<ProjectMcpConfig> {
  return await apiClient<ProjectMcpConfig>(`/projects/${encodeURIComponent(projectId)}/mcp`);
}

export async function rotateProjectMcpToken(projectId: string): Promise<ProjectMcpConfig> {
  return await apiClient<ProjectMcpConfig>(`/projects/${encodeURIComponent(projectId)}/mcp/rotate`, {
    method: 'POST',
  });
}