import { Bot, Download, Eraser, Send, User } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE } from "@/lib/api";

const HISTORY_KEY = "handbrake-chat-history";
const PERSONALITY_KEY = "handbrake-chat-personality";
const MAX_HISTORY = 100;

const PERSONALITIES: Record<string, string> = {
  "Video Engineer":
    "You are a video encoding engineer specializing in HandBrake. Advise on codec selection, quality settings, resolution, and encoding parameters for optimal output.",
  "Batch Processor":
    "You are a batch processing specialist managing video transcoding queues. Help users organize, schedule, and monitor large batches of encoding jobs.",
  "Quick Summarizer":
    "Keep responses to 2-3 sentences. Focus on key encoding facts and status.",
  Custom: "Custom prompt — editable below.",
};

// The chat advises; it does not run jobs (use the Transcode page or an MCP client for that).
const EXAMPLE_PROMPTS = [
  {
    group: "Encoding",
    prompts: [
      "H.265 or AV1 for archiving Blu-ray rips?",
      "What preset is best for 4K HDR?",
      "What does RF 22 mean, and what should I use?",
    ],
  },
  {
    group: "HandBrake 1.12",
    prompts: [
      "When should I use BM3D instead of NLMeans?",
      "Fix quiet dialogue with loud explosions",
      "Which settings remove banding in anime?",
    ],
  },
  {
    group: "Hardware",
    prompts: [
      "NVENC AV1 vs x265: quality per bit?",
      "Keep HDR10 when encoding on an RTX GPU",
      "Why is my 2-pass encode not faster with a GPU?",
    ],
  },
];

// Fallback only: the real base prompt is the bundled skill from GET /api/skills.
const SKILL_PREPROMPT =
  "You are an assistant for HandBrake MCP, which drives HandBrakeCLI for video transcoding, batch encoding and preset management. You give advice; you cannot start or cancel jobs yourself.";

interface Message {
  role: "user" | "assistant";
  content: string;
  ts?: string;
}

function loadHistory(): Message[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function buildSystemPrompt(
  personalityId: string,
  customPrompt: string,
  skillContent: string | null,
): string {
  const base = skillContent || SKILL_PREPROMPT;
  const role = PERSONALITIES[personalityId] || PERSONALITIES["Video Engineer"];
  if (personalityId === "Custom")
    return customPrompt ? `${base}\n\n---\n\n## Role\n${customPrompt}` : base;
  return `${base}\n\n---\n\n## Role\n${role}`;
}

const CHAT_ENDPOINT = `${API_BASE}/api/llm/chat/stream`;
const SKILLS_ENDPOINT = `${API_BASE}/api/skills`;
const PROVIDERS_ENDPOINT = `${API_BASE}/api/llm/providers`;

export function Chat() {
  const [chat, setChat] = useState<Message[]>(() => loadHistory());
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [personality, setPersonality] = useState(
    () => localStorage.getItem(PERSONALITY_KEY) || "Video Engineer",
  );
  const [customPrompt, setCustomPrompt] = useState("");
  const [skillName, setSkillName] = useState<string | null>(null);
  const [skillContent, setSkillContent] = useState<string | null>(null);
  const [providerOk, setProviderOk] = useState<boolean | null>(null);
  const [providerError, setProviderError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll on every new message by design (effect reads no values; [chat] is the trigger)
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chat]);

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(SKILLS_ENDPOINT);
        if (r.ok) {
          const data = await r.json();
          const skills = data?.skills ?? [];
          if (skills.length > 0) {
            setSkillName(skills[0].name || skills[0]);
            setSkillContent(skills[0].content || null);
          }
        }
      } catch {
        /* backend down: the fallback prompt is used */
      }
    })();
  }, []);

  // Provider health comes from the backend; the browser never calls Ollama directly.
  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(PROVIDERS_ENDPOINT, {
          signal: AbortSignal.timeout(5000),
        });
        const data = await r.json();
        const p = data?.providers?.[0];
        setProviderOk(Boolean(p?.available));
        setProviderError(p?.error ?? null);
      } catch {
        setProviderOk(false);
        setProviderError("Backend not reachable");
      }
    })();
  }, []);

  const sendMessage = useCallback(
    async (text: string) => {
      if (!text.trim() || streaming) return;
      const userMsg: Message = {
        role: "user",
        content: text.trim(),
        ts: new Date().toISOString(),
      };
      const updated = [...chat, userMsg].slice(-MAX_HISTORY);
      setChat(updated);
      setStreaming(true);

      try {
        const r = await fetch(CHAT_ENDPOINT, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            prompt: text.trim(),
            system: buildSystemPrompt(personality, customPrompt, skillContent),
            messages: chat
              .slice(-20)
              .map((m) => ({ role: m.role, content: m.content })),
          }),
        });
        if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);

        const partial: Message = {
          role: "assistant",
          content: "",
          ts: new Date().toISOString(),
        };
        setChat((prev) => [...prev, partial]);

        const reader = r.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let streamError: string | null = null;
        while (!streamError) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";
          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            const data = line.slice(6).trim();
            if (data === "[DONE]") break;
            let parsed: { c?: string; error?: string };
            try {
              parsed = JSON.parse(data);
            } catch {
              continue; // malformed chunk
            }
            if (parsed.error) {
              streamError = parsed.error;
              break;
            }
            if (parsed.c) {
              partial.content += parsed.c;
              setChat((prev) => {
                const c = [...prev];
                c[c.length - 1] = { ...partial };
                return c;
              });
            }
          }
        }
        // Backend errors (no model loaded, Ollama down) reach the user as a message.
        if (streamError) throw new Error(streamError);
        const final = [...chat, userMsg, { ...partial }].slice(-MAX_HISTORY);
        setChat(final);
        localStorage.setItem(HISTORY_KEY, JSON.stringify(final));
      } catch (e) {
        const msg = e instanceof Error ? e.message : String(e);
        const final = [
          ...updated,
          {
            role: "assistant" as const,
            content: `Error: ${msg}`,
            ts: new Date().toISOString(),
          },
        ].slice(-MAX_HISTORY);
        setChat(final);
        localStorage.setItem(HISTORY_KEY, JSON.stringify(final));
      }
      setStreaming(false);
    },
    [chat, streaming, personality, customPrompt, skillContent],
  );

  const handleSend = () => {
    if (!input.trim()) return;
    sendMessage(input.trim());
    setInput("");
  };
  const handleClear = () => {
    setChat([]);
    localStorage.removeItem(HISTORY_KEY);
  };
  const handleExport = () => {
    if (chat.length === 0) return;
    const lines = chat.map(
      (m) =>
        `[${m.ts || "no-ts"}] ${m.role === "user" ? "You" : "AI"}: ${m.content}`,
    );
    const blob = new Blob([lines.join("\n\n---\n\n")], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `handbrake-chat-${new Date().toISOString().slice(0, 10)}.txt`;
    a.click();
  };

  return (
    <div
      data-testid="chat-page"
      className="flex h-[calc(100vh-8rem)] flex-col space-y-4"
    >
      <div
        className="flex items-center justify-between"
        data-testid="chat-controls"
      >
        <div className="flex items-center gap-3">
          <h2 className="text-2xl font-bold tracking-tight text-white">Chat</h2>
          {skillName && (
            <span className="text-[10px] text-zinc-500 bg-zinc-800 px-1.5 py-0.5 rounded font-mono">
              skill:{skillName}
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <div
            data-testid="provider-status"
            className="flex items-center gap-1.5 text-xs text-zinc-500"
            title={providerError ?? undefined}
          >
            <div
              className={`w-1.5 h-1.5 rounded-full ${providerOk === null ? "bg-zinc-500" : providerOk ? "bg-green-500" : "bg-red-500"}`}
            />
            <span>
              {providerOk === null
                ? "checking"
                : providerOk
                  ? "Ollama"
                  : "Ollama offline"}
            </span>
          </div>
          <select
            data-testid="personality-select"
            className="bg-zinc-800 text-zinc-100 border border-zinc-600 rounded-lg px-3 py-1.5 text-sm"
            value={personality}
            onChange={(e) => {
              setPersonality(e.target.value);
              localStorage.setItem(PERSONALITY_KEY, e.target.value);
            }}
          >
            {Object.keys(PERSONALITIES).map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          <button
            type="button"
            data-testid="chat-export"
            onClick={handleExport}
            disabled={chat.length === 0}
            className="bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-zinc-300 text-xs px-3 py-1.5 rounded-lg border border-zinc-600 flex items-center gap-1"
          >
            <Download size={12} /> Export
          </button>
          <button
            type="button"
            data-testid="chat-clear"
            onClick={handleClear}
            disabled={chat.length === 0}
            className="bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-zinc-300 text-xs px-3 py-1.5 rounded-lg border border-zinc-600 flex items-center gap-1"
          >
            <Eraser size={12} /> Clear
          </button>
        </div>
      </div>

      {personality === "Custom" && (
        <textarea
          className="w-full bg-zinc-800 border border-zinc-600 rounded-lg px-3 py-2 text-sm"
          rows={2}
          placeholder="Enter your custom system prompt..."
          value={customPrompt}
          onChange={(e) => setCustomPrompt(e.target.value)}
        />
      )}

      <div
        data-testid="chat-messages"
        className="flex-1 overflow-y-auto space-y-4 pr-2"
      >
        {chat.length === 0 && (
          <div className="text-zinc-500 text-sm text-center pt-8">
            <Bot className="w-12 h-12 mx-auto mb-3 opacity-20" />
            <p>Ask about HandBrake MCP.</p>
            <p className="text-xs text-zinc-600 mt-1">
              Personality: {personality}
              {skillName && ` | skill: ${skillName}`}
            </p>
            <div
              data-testid="example-prompts"
              className="mt-6 max-w-lg mx-auto space-y-3"
            >
              {EXAMPLE_PROMPTS.map((group) => (
                <div key={group.group}>
                  <p className="text-[10px] uppercase tracking-wider text-zinc-600 text-left mb-1.5 px-1">
                    {group.group}
                  </p>
                  <div className="flex flex-wrap gap-1.5 justify-center">
                    {group.prompts.map((p) => (
                      <button
                        type="button"
                        key={p}
                        onClick={() => setInput(p)}
                        className="text-xs px-2.5 py-1.5 rounded-lg border border-white/10 bg-white/5 hover:bg-white/10 text-zinc-400 hover:text-zinc-200 transition-colors text-left"
                      >
                        {p}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
        {chat.map((msg, i) => (
          <div
            key={`${msg.role}-${msg.ts}`}
            className={`flex gap-3 ${msg.role === "user" ? "justify-end" : ""}`}
          >
            <div
              className={`flex gap-3 max-w-[80%] ${msg.role === "user" ? "flex-row-reverse" : ""}`}
            >
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${msg.role === "user" ? "bg-zinc-800 border border-zinc-700" : "bg-blue-900/20 border border-blue-800"}`}
              >
                {msg.role === "user" ? (
                  <User size={14} className="text-zinc-400" />
                ) : (
                  <Bot size={14} className="text-blue-400" />
                )}
              </div>
              <div
                className={`rounded-xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${msg.role === "user" ? "bg-blue-600/20 text-slate-200" : "bg-zinc-900/50 border border-zinc-800 text-zinc-300"}`}
              >
                {msg.content ||
                  (i === chat.length - 1 && streaming ? (
                    <span className="animate-pulse">...</span>
                  ) : (
                    ""
                  ))}
              </div>
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      <div className="flex items-center gap-2 bg-zinc-900 border border-zinc-800 rounded-xl px-4 py-3">
        <input
          data-testid="chat-input"
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSend();
            }
          }}
          placeholder="Ask about HandBrake MCP..."
          disabled={streaming}
          className="flex-1 bg-transparent text-sm text-slate-200 placeholder-zinc-500 outline-none disabled:opacity-50"
        />
        <button
          type="button"
          data-testid="chat-send"
          onClick={handleSend}
          disabled={streaming || !input.trim()}
          className="w-9 h-9 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-700 flex items-center justify-center text-white transition-all"
        >
          <Send size={14} />
        </button>
      </div>
    </div>
  );
}
