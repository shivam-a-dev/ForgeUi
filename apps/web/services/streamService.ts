import { useGenerationStore } from '../store/generationStore';
import { useProjectStore } from '../store/projectStore';
import { useModelTierStore } from '../store/modelTierStore';
import { getAuthToken } from '../lib/apiClient';
import { API_BASE } from '../lib/apiConfig';
import { stopGeneration } from '../lib/api';
import { ChatTurn } from '../lib/types';

class StreamService {
  private activeStreams: Map<string, AbortController> = new Map();

  public isStreaming(projectId: string): boolean {
    return this.activeStreams.has(projectId);
  }

  public abortStream(projectId: string) {
    const controller = this.activeStreams.get(projectId);
    if (controller) {
      controller.abort();
      this.activeStreams.delete(projectId);
    }
  }

  public async stopGeneration(projectId: string): Promise<void> {
    // 1. Abort local SSE stream listener
    this.abortStream(projectId);

    // 2. Notify backend to cancel the LangGraph run
    try {
      await stopGeneration(projectId);
    } catch (err) {
      console.warn(`[StreamService] Backend stop call failed for ${projectId}:`, err);
    }

    // 3. Update Zustand store to stop state
    useGenerationStore.getState().stopRun(projectId);
  }

  public async startGeneration(
    projectId: string,
    userRequest: string,
    attachedFiles: string[] = [],
    mode: "plan" | "build" = "plan",
    existingTurnId?: string,
    forceRestart = false
  ): Promise<void> {
    if (forceRestart) {
      this.abortStream(projectId);
    } else if (this.isStreaming(projectId)) {
      console.warn(`[StreamService] Stream already active for project ${projectId}`);
      return;
    }

    const currentTurnId = existingTurnId || `turn-${Date.now()}`;
    const nowIso = new Date().toISOString();
    const initialTurn: ChatTurn = {
      id: currentTurnId,
      userPrompt: userRequest,
      attachedFiles,
      assistantMessage: null,
      steps: [],
      suggestions: [],
      status: 'working',
      userCreatedAt: nowIso,
      created_at: nowIso,
    };

    // Atomically initialize/replace turn in global Zustand store (prevents empty-screen flash on Retry)
    useGenerationStore.getState().startRun(projectId, initialTurn);

    const controller = new AbortController();
    this.activeStreams.set(projectId, controller);

    try {
      const token = await getAuthToken();
      const headers = new Headers({ 'Content-Type': 'application/json' });
      if (token) headers.set('Authorization', `Bearer ${token}`);

      const response = await fetch(`${API_BASE}/generate`, {
        method: 'POST',
        headers,
        signal: controller.signal,
        body: JSON.stringify({
          project_id: projectId,
          user_request: userRequest,
          attached_files: attachedFiles,
          mode,
          model_tier: useModelTierStore.getState().modelTier,
          turn_id: currentTurnId,
        }),
      });

      if (response.status === 401) {
        window.location.href = "/login";
        return;
      }

      if (response.status === 403) {
        let errorMessage = "You do not have permission to access this project.";
        try {
          const errBody = await response.json();
          const detail = typeof errBody?.detail === 'string' ? errBody.detail : '';
          if (detail.includes('BETA_QUOTA_REACHED')) {
            errorMessage = detail.replace(/^BETA_QUOTA_REACHED:\s*/i, '').trim();
            useModelTierStore.getState().setRequestModalOpen(true);
          } else if (detail) {
            errorMessage = detail;
          }
        } catch {
          // Keep default permission message
        }
        useGenerationStore.getState().failRun(projectId, errorMessage);
        return;
      }

      if (response.status === 429) {
        useGenerationStore.getState().failRun(
          projectId,
          "Model rate limit reached: upstream requests are temporarily throttled. Please wait 30–60 seconds before retrying."
        );
        return;
      }

      if (!response.body) {
        throw new Error("No response body received from generation endpoint.");
      }

      await this._consumeStream(projectId, response.body);
    } catch (err: any) {
      if (err.name === 'AbortError') {
        console.log(`[StreamService] Stream aborted for ${projectId}`);
      } else {
        const latestRun = useGenerationStore.getState().runs[projectId];
        const alreadySettled =
          latestRun?.liveTurn?.status === 'completed' ||
          latestRun?.liveTurn?.status === 'stopped' ||
          Boolean(latestRun?.clarification);
        if (alreadySettled) {
          console.debug(`[StreamService] Ignoring post-completion stream close for ${projectId}:`, err?.message);
        } else {
          console.error(`[StreamService] Generation failed for ${projectId}:`, err);
          useGenerationStore.getState().failRun(projectId, err.message || "Generation failed.");
        }
      }
    } finally {
      if (this.activeStreams.get(projectId) === controller) {
        this.activeStreams.delete(projectId);
      }
    }
  }

  public async attachToStream(projectId: string): Promise<void> {
    if (this.isStreaming(projectId)) {
      return;
    }

    const controller = new AbortController();
    this.activeStreams.set(projectId, controller);

    // Ensure store indicates active generation during stream attachment and clears stale stream errors
    useGenerationStore.setState((state) => {
      const existing = state.runs[projectId];
      const liveTurn = existing?.liveTurn
        ? {
            ...existing.liveTurn,
            status: 'working' as const,
            error: undefined,
          }
        : null;

      return {
        runs: {
          ...state.runs,
          [projectId]: {
            ...(existing || {
              events: [],
              isGenerating: true,
              projectTitle: null,
              error: null,
              suggestions: [],
              reactCode: null,
              generatedFiles: null,
              generatedDependencies: null,
              screenshotUrl: null,
              completedTurns: [],
              liveTurn: null,
              clarification: null,
            }),
            isGenerating: true,
            error: null,
            liveTurn,
          },
        },
      };
    });

    try {
      const token = await getAuthToken();
      const headers = new Headers();
      if (token) headers.set('Authorization', `Bearer ${token}`);

      const response = await fetch(`${API_BASE}/projects/${projectId}/stream`, {
        method: 'GET',
        headers,
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        // Response failed or empty — reset isGenerating so UI doesn't stay stuck
        useGenerationStore.getState().stopRun(projectId);
        return;
      }

      await this._consumeStream(projectId, response.body);
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        const latestRun = useGenerationStore.getState().runs[projectId];
        const alreadySettled =
          latestRun?.liveTurn?.status === 'completed' ||
          latestRun?.liveTurn?.status === 'stopped' ||
          Boolean(latestRun?.clarification);
        if (!alreadySettled) {
          console.error(`[StreamService] Reconnect failed for ${projectId}:`, err);
          useGenerationStore.getState().failRun(projectId, err.message || 'Reconnect failed.');
        }
      }
    } finally {
      if (this.activeStreams.get(projectId) === controller) {
        this.activeStreams.delete(projectId);
      }
      // Always ensure isGenerating is reset when attachToStream finishes
      const currentRun = useGenerationStore.getState().runs[projectId];
      if (currentRun?.isGenerating) {
        useGenerationStore.getState().stopRun(projectId);
      }
    }
  }

  public async resumeGeneration(
    projectId: string,
    answer: string,
    action: 'answer' | 'skip' = 'answer',
    category?: string,
    payload?: Record<string, any>,
  ): Promise<void> {
    // Abort previous stream if active
    this.activeStreams.get(projectId)?.abort();

    // Update store state
    useGenerationStore.getState().answerClarification(projectId, answer);

    const controller = new AbortController();
    this.activeStreams.set(projectId, controller);

    try {
      const token = await getAuthToken();
      const headers = new Headers({ 'Content-Type': 'application/json' });
      if (token) headers.set('Authorization', `Bearer ${token}`);

      const response = await fetch(`${API_BASE}/resume`, {
        method: 'POST',
        headers,
        signal: controller.signal,
        body: JSON.stringify({
          project_id: projectId,
          action,
          answer,
          category,
          payload,
          model_tier: useModelTierStore.getState().modelTier,
        }),
      });

      if (response.status === 401) {
        window.location.href = '/login';
        return;
      }

      if (response.status === 403) {
        let errorMessage = 'You do not have permission to access this project.';
        try {
          const errBody = await response.json();
          const detail = typeof errBody?.detail === 'string' ? errBody.detail : '';
          if (detail.includes('BETA_QUOTA_REACHED')) {
            errorMessage = detail.replace(/^BETA_QUOTA_REACHED:\s*/i, '').trim();
            useModelTierStore.getState().setRequestModalOpen(true);
          } else if (detail) {
            errorMessage = detail;
          }
        } catch {
          // Keep default permission message
        }
        useGenerationStore.getState().failRun(projectId, errorMessage);
        return;
      }

      if (response.status === 429) {
        useGenerationStore.getState().failRun(
          projectId,
          'Model rate limit reached: upstream requests are temporarily throttled. Please wait 30–60 seconds before retrying.'
        );
        return;
      }

      if (!response.body) {
        throw new Error('No response body received from resume endpoint.');
      }

      await this._consumeStream(projectId, response.body);
    } catch (err: any) {
      if (err.name === 'AbortError') {
        console.log(`[StreamService] Resume stream aborted for ${projectId}`);
      } else {
        const latestRun = useGenerationStore.getState().runs[projectId];
        const alreadySettled =
          latestRun?.liveTurn?.status === 'completed' ||
          latestRun?.liveTurn?.status === 'stopped' ||
          Boolean(latestRun?.clarification);
        if (!alreadySettled) {
          console.error(`[StreamService] Resume failed for ${projectId}:`, err);
          useGenerationStore.getState().failRun(projectId, err.message || 'Resume failed.');
        }
      }
    } finally {
      if (this.activeStreams.get(projectId) === controller) {
        this.activeStreams.delete(projectId);
      }
    }
  }

  private async _consumeStream(projectId: string, streamBody: ReadableStream<Uint8Array>): Promise<void> {
    const reader = streamBody.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let currentEventType = 'message';

    const processLine = (rawLine: string) => {
      const line = rawLine.replace(/\r$/, '');
      if (!line) {
        // Blank line marks end of an SSE event frame — reset event type to default
        currentEventType = 'message';
        return;
      }
      if (line.startsWith(':')) {
        // SSE comment / heartbeat line — ignore
        return;
      }
      if (line.startsWith('event:')) {
        currentEventType = line.slice(6).trim() || 'message';
        if (currentEventType === 'done') {
          useGenerationStore.getState().completeRun(projectId);
        } else if (currentEventType === 'stopped') {
          useGenerationStore.getState().stopRun(projectId);
        }
        return;
      }
      if (!line.startsWith('data:')) {
        return;
      }

      const jsonString = line.slice(5).trim();
      // Skip empty keepalive payloads (e.g. `event: ping` with `data: `)
      if (!jsonString || currentEventType === 'ping') {
        return;
      }

      try {
        const eventData = JSON.parse(jsonString);

        if (currentEventType === 'error') {
          useGenerationStore.getState().failRun(projectId, eventData.message || 'Pipeline failed.');
          return;
        }
        if (currentEventType === 'done' || currentEventType === 'stopped') {
          return;
        }

        if (eventData.title) {
          useProjectStore.getState().updateProjectTitle(projectId, eventData.title);
          useGenerationStore.getState().setProjectTitle(projectId, eventData.title);
          if (typeof window !== 'undefined') {
            window.dispatchEvent(
              new CustomEvent('forge:project_title_updated', {
                detail: { projectId, title: eventData.title },
              })
            );
          }
        } else if (eventData.status === 'awaiting_input' && eventData.clarification) {
          useGenerationStore.getState().pauseForClarification(projectId, eventData.clarification);
        } else if (eventData.node === 'clarify' && eventData.clarification) {
          useGenerationStore.getState().pauseForClarification(projectId, eventData.clarification);
        } else if (eventData.node === 'error' || eventData.status === 'error') {
          const errMsg = eventData.message || 'Generation error';
          useGenerationStore.getState().failRun(projectId, errMsg);
        } else if (eventData.node === 'blocked') {
          const rawMsg = eventData.message || 'I specialize in designing and generating UI prototypes. Tell me what interface you would like to build!';
          const cleanMsg = rawMsg.replace(/^request blocked:?\s*/i, '');
          const suggestions = Array.isArray(eventData.suggestions) && eventData.suggestions.length > 0
            ? eventData.suggestions
            : [
                'Create a web application',
                'Build a modern dashboard',
                'Design a landing page',
              ];
          useGenerationStore.getState().completeRun(projectId, cleanMsg, suggestions);
        } else if (eventData.type === 'browser_frame' || eventData.browser_frame) {
          useGenerationStore.getState().setBrowserFrame(
            projectId,
            eventData.browser_frame,
            eventData.action || null
          );
        } else if (eventData.node === 'guardrail') {
          return;
        } else if (eventData.node === 'user') {
          if (eventData.message) {
            useGenerationStore.getState().answerClarification(projectId, eventData.message);
          }
          return;
        } else if (eventData.node === 'clarify' && !eventData.clarification) {
          // Ignore transient clarify step from polluting the workflow stepper
          return;
        } else if (eventData.node === 'summary') {
          const summaryMsg = eventData.message || "UI prototype generation complete.";
          const chips = Array.isArray(eventData.suggestions) ? eventData.suggestions : [];
          useGenerationStore.getState().completeRun(projectId, summaryMsg, chips);
        } else {
          // Stepper update
          if (eventData.node && eventData.node !== 'status') {
            useGenerationStore.getState().appendStepEvent(projectId, eventData);
          }

          // Artifact updates
          const artifacts: {
            reactCode?: string;
            generatedFiles?: Record<string, string>;
            generatedDependencies?: Record<string, string>;
            routes?: any[];
            screenshotUrl?: string;
            suggestions?: string[];
          } = {};
          if (eventData.screenshot_url) artifacts.screenshotUrl = eventData.screenshot_url;
          if (eventData.react_code) artifacts.reactCode = eventData.react_code;
          if (eventData.generated_files) artifacts.generatedFiles = eventData.generated_files;
          if (eventData.generated_dependencies) artifacts.generatedDependencies = eventData.generated_dependencies;
          if (eventData.routes) artifacts.routes = eventData.routes;
          if (eventData.suggestions) artifacts.suggestions = eventData.suggestions;

          if (Object.keys(artifacts).length > 0) {
            useGenerationStore.getState().setArtifacts(projectId, artifacts);
          }
        }
      } catch (jsonErr) {
        console.warn("[StreamService] Failed to parse SSE data JSON:", jsonErr, jsonString.slice(0, 120));
      }
    };

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) {
          buffer += decoder.decode();
          if (buffer.trim()) {
            for (const line of buffer.split('\n')) {
              processLine(line);
            }
          }
          break;
        }

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          processLine(line);
        }
      }
    } finally {
      reader.releaseLock();
    }
  }
}

export const streamService = new StreamService();
