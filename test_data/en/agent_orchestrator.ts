/**
 * Agent Orchestrator for Multi-Agent AI Systems
 *
 * Implements the Orchestrator-Worker pattern for decomposing complex tasks
 * into subtasks and delegating them to specialized worker agents.
 *
 * Features:
 * - Task decomposition via LLM planning
 * - Worker agent registry with capability matching
 * - MCP (Model Context Protocol) tool integration
 * - A2A (Agent-to-Agent) protocol support
 * - Episodic memory for learning from past interactions
 * - Human-in-the-Loop (HITL) escalation
 */

import { EventEmitter } from 'events';

// ─── Types ───────────────────────────────────────────────────────────

interface AgentCard {
  name: string;
  description: string;
  url: string;
  version: string;
  capabilities: {
    streaming: boolean;
    pushNotifications: boolean;
    stateTransitionHistory: boolean;
  };
  skills: AgentSkill[];
  authentication: {
    schemes: string[];
    credentials: 'required' | 'optional' | 'none';
  };
}

interface AgentSkill {
  id: string;
  name: string;
  description: string;
  inputModes: ('text' | 'file' | 'image')[];
  outputModes: ('text' | 'file' | 'image')[];
}

type TaskState =
  | 'submitted'
  | 'working'
  | 'input-required'
  | 'completed'
  | 'failed'
  | 'canceled';

interface Task {
  id: string;
  parentId?: string;
  description: string;
  state: TaskState;
  assignedAgent?: string;
  result?: unknown;
  error?: string;
  createdAt: Date;
  updatedAt: Date;
  metadata: Record<string, unknown>;
}

interface MCPTool {
  name: string;
  description: string;
  inputSchema: {
    type: 'object';
    properties: Record<string, unknown>;
    required?: string[];
  };
}

interface ToolInvocation {
  toolName: string;
  arguments: Record<string, unknown>;
  result?: unknown;
  error?: string;
  durationMs: number;
  retryCount: number;
}

// ─── Memory System ───────────────────────────────────────────────────

interface EpisodicMemory {
  taskId: string;
  query: string;
  plan: string[];
  outcome: 'success' | 'failure' | 'partial';
  lessonsLearned: string[];
  timestamp: Date;
}

class MemoryStore {
  private episodes: EpisodicMemory[] = [];
  private maxEpisodes = 1000;

  addEpisode(episode: EpisodicMemory): void {
    this.episodes.push(episode);
    if (this.episodes.length > this.maxEpisodes) {
      this.episodes.shift(); // Remove oldest
    }
  }

  /** Search episodic memory for relevant past experiences */
  searchRelevant(query: string, limit = 5): EpisodicMemory[] {
    // Simple keyword matching — replace with embedding search in production
    const keywords = query.toLowerCase().split(/\s+/);
    return this.episodes
      .filter(ep =>
        keywords.some(kw =>
          ep.query.toLowerCase().includes(kw) ||
          ep.plan.some(step => step.toLowerCase().includes(kw))
        )
      )
      .slice(-limit);
  }

  /** Compress old memories into summaries when context window fills */
  compressSummary(): string {
    const recent = this.episodes.slice(-20);
    const successRate = recent.filter(e => e.outcome === 'success').length / recent.length;
    const commonFailures = recent
      .filter(e => e.outcome === 'failure')
      .flatMap(e => e.lessonsLearned);
    return `Success rate: ${(successRate * 100).toFixed(1)}%. Common issues: ${commonFailures.join('; ')}`;
  }
}

// ─── Worker Registry ─────────────────────────────────────────────────

class WorkerRegistry {
  private workers = new Map<string, AgentCard>();

  register(agent: AgentCard): void {
    this.workers.set(agent.name, agent);
  }

  /** Find workers whose skills match a task description */
  findCapable(taskDescription: string): AgentCard[] {
    const keywords = taskDescription.toLowerCase().split(/\s+/);
    return Array.from(this.workers.values()).filter(agent =>
      agent.skills.some(skill =>
        keywords.some(kw =>
          skill.description.toLowerCase().includes(kw) ||
          skill.name.toLowerCase().includes(kw)
        )
      )
    );
  }

  get(name: string): AgentCard | undefined {
    return this.workers.get(name);
  }
}

// ─── MCP Client ──────────────────────────────────────────────────────

class MCPClient {
  private tools = new Map<string, MCPTool>();
  private serverUrl: string;

  constructor(serverUrl: string) {
    this.serverUrl = serverUrl;
  }

  /** List available tools from the MCP server */
  async listTools(): Promise<MCPTool[]> {
    const response = await fetch(`${this.serverUrl}/tools/list`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', method: 'tools/list', id: 1 }),
    });
    const data = await response.json();
    const tools = data.result?.tools || [];
    tools.forEach((t: MCPTool) => this.tools.set(t.name, t));
    return tools;
  }

  /** Invoke a tool with retry and exponential backoff */
  async invokeTool(
    name: string,
    args: Record<string, unknown>,
    maxRetries = 3
  ): Promise<ToolInvocation> {
    const start = Date.now();
    let lastError: string | undefined;
    let retryCount = 0;

    for (let attempt = 0; attempt <= maxRetries; attempt++) {
      try {
        const response = await fetch(`${this.serverUrl}/tools/call`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            jsonrpc: '2.0',
            method: 'tools/call',
            params: { name, arguments: args },
            id: Date.now(),
          }),
        });
        const data = await response.json();
        if (data.error) throw new Error(data.error.message);

        return {
          toolName: name,
          arguments: args,
          result: data.result,
          durationMs: Date.now() - start,
          retryCount,
        };
      } catch (err) {
        lastError = err instanceof Error ? err.message : String(err);
        retryCount++;
        if (attempt < maxRetries) {
          // Exponential backoff: 1s, 2s, 4s
          await new Promise(r => setTimeout(r, 1000 * Math.pow(2, attempt)));
        }
      }
    }

    return {
      toolName: name,
      arguments: args,
      error: lastError,
      durationMs: Date.now() - start,
      retryCount,
    };
  }
}

// ─── Orchestrator ────────────────────────────────────────────────────

interface OrchestratorConfig {
  maxConcurrentTasks: number;
  taskTimeoutMs: number;
  hitlEscalationThreshold: number; // Confidence below this triggers HITL
  guardrails: {
    maxToolCallsPerTask: number;
    requireApprovalForDestructiveActions: boolean;
    piiDetectionEnabled: boolean;
  };
}

class AgentOrchestrator extends EventEmitter {
  private registry: WorkerRegistry;
  private memory: MemoryStore;
  private mcpClients: Map<string, MCPClient>;
  private tasks: Map<string, Task>;
  private config: OrchestratorConfig;

  constructor(config: Partial<OrchestratorConfig> = {}) {
    super();
    this.registry = new WorkerRegistry();
    this.memory = new MemoryStore();
    this.mcpClients = new Map();
    this.tasks = new Map();
    this.config = {
      maxConcurrentTasks: 10,
      taskTimeoutMs: 30000,
      hitlEscalationThreshold: 0.6,
      guardrails: {
        maxToolCallsPerTask: 20,
        requireApprovalForDestructiveActions: true,
        piiDetectionEnabled: true,
      },
      ...config,
    };
  }

  /** Register a worker agent */
  registerWorker(agent: AgentCard): void {
    this.registry.register(agent);
    this.emit('worker:registered', agent.name);
  }

  /** Connect to an MCP server */
  async connectMCP(name: string, url: string): Promise<void> {
    const client = new MCPClient(url);
    await client.listTools();
    this.mcpClients.set(name, client);
    this.emit('mcp:connected', name);
  }

  /** Submit a complex task for orchestration */
  async submitTask(description: string): Promise<Task> {
    const task: Task = {
      id: crypto.randomUUID(),
      description,
      state: 'submitted',
      createdAt: new Date(),
      updatedAt: new Date(),
      metadata: {},
    };
    this.tasks.set(task.id, task);

    // Check episodic memory for similar past tasks
    const relevant = this.memory.searchRelevant(description);
    if (relevant.length > 0) {
      task.metadata['pastExperiences'] = relevant.map(e => e.lessonsLearned);
    }

    // Decompose into subtasks
    task.state = 'working';
    task.updatedAt = new Date();
    this.emit('task:working', task.id);

    return task;
  }

  /** Get current task metrics */
  getMetrics(): {
    totalTasks: number;
    completedTasks: number;
    failedTasks: number;
    taskCompletionRate: number;
    averageLatencyMs: number;
  } {
    const all = Array.from(this.tasks.values());
    const completed = all.filter(t => t.state === 'completed');
    const failed = all.filter(t => t.state === 'failed');
    return {
      totalTasks: all.length,
      completedTasks: completed.length,
      failedTasks: failed.length,
      taskCompletionRate: all.length > 0 ? completed.length / all.length : 0,
      averageLatencyMs: 0, // TODO: implement latency tracking
    };
  }
}

export {
  AgentOrchestrator,
  WorkerRegistry,
  MCPClient,
  MemoryStore,
  type AgentCard,
  type Task,
  type MCPTool,
  type OrchestratorConfig,
};
