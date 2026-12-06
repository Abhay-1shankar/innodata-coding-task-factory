import React, { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_URL || "";

function renderInlineMarkdown(text) {
  const parts = [];
  const tokenRegex = /(`[^`]+`|\*\*[^*]+\*\*)/g;
  let lastIndex = 0;
  let match;
  let key = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(
        <code
          key={key++}
          className="rounded border border-[#E5E7EB] bg-[#F8FAFC] px-1.5 py-0.5 font-mono text-[12px] text-[#5B21B6]"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(
        <strong key={key++} className="font-semibold text-[#111827]">
          {token.slice(2, -2)}
        </strong>
      );
    }
    lastIndex = tokenRegex.lastIndex;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

function MarkdownBlock({ text }) {
  const lines = text.split("\n");
  const elements = [];
  let listItems = [];
  let paraLines = [];
  let key = 0;

  const flushPara = () => {
    if (!paraLines.length) return;
    elements.push(
      <p key={key++} className="text-sm leading-6 text-[#374151]">
        {renderInlineMarkdown(paraLines.join(" "))}
      </p>
    );
    paraLines = [];
  };

  const flushList = () => {
    if (!listItems.length) return;
    elements.push(
      <ul key={key++} className="space-y-1.5 text-sm leading-6 text-[#374151]">
        {listItems.map((item, idx) => (
          <li
            key={idx}
            className="flex items-start gap-2.5"
            style={{ paddingLeft: `${item.depth * 18}px` }}
          >
            <span className="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#6D28D9]/70" />
            <span className="min-w-0 flex-1">{renderInlineMarkdown(item.content)}</span>
          </li>
        ))}
      </ul>
    );
    listItems = [];
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      flushPara();
      flushList();
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      flushPara();
      flushList();
      const level = headingMatch[1].length;
      const content = headingMatch[2];
      const headingClasses =
        level === 1
          ? "mt-1 text-base font-semibold text-[#111827]"
          : level === 2
          ? "mt-4 border-b border-[#E5E7EB] pb-1 text-sm font-semibold text-[#111827]"
          : "mt-3 text-sm font-semibold text-[#111827]";
      elements.push(
        <div key={key++} className={headingClasses}>
          {renderInlineMarkdown(content)}
        </div>
      );
      continue;
    }

    const listMatch = rawLine.match(/^(\s*)(?:[-*]|\d+\.)\s+(.+)$/);
    if (listMatch) {
      flushPara();
      const indentSpaces = listMatch[1].length;
      const depth = Math.min(3, Math.floor(indentSpaces / 2));
      listItems.push({ depth, content: listMatch[2] });
      continue;
    }

    flushList();
    paraLines.push(trimmed);
  }

  flushPara();
  flushList();
  return <div className="space-y-3">{elements}</div>;
}

function MarkdownRenderer({ content }) {
  const source = (content || "").replace(/\r\n/g, "\n");
  const segments = [];
  const fenceRegex = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match;
  let key = 0;

  while ((match = fenceRegex.exec(source)) !== null) {
    if (match.index > lastIndex) {
      segments.push(
        <MarkdownBlock key={key++} text={source.slice(lastIndex, match.index)} />
      );
    }
    const lang = match[1];
    const code = match[2].replace(/\n$/, "");
    segments.push(
      <div
        key={key++}
        className="overflow-x-auto rounded-lg border border-[#E5E7EB] bg-[#F8FAFC]"
      >
        {lang && (
          <div className="border-b border-[#E5E7EB] px-4 py-1.5 font-mono text-[11px] text-[#6B7280]">
            {lang}
          </div>
        )}
        <pre className="p-4 font-mono text-[12px] leading-5 text-[#111827]">
          <code>{code}</code>
        </pre>
      </div>
    );
    lastIndex = fenceRegex.lastIndex;
  }

  if (lastIndex < source.length) {
    segments.push(<MarkdownBlock key={key++} text={source.slice(lastIndex)} />);
  }

  return <div className="space-y-4">{segments}</div>;
}

function DiffCodeBlock({ code }) {
  const lines = (code || "").split("\n");
  return (
    <div className="overflow-x-auto rounded-lg border border-[#E5E7EB] bg-[#F8FAFC] font-mono text-[12px] leading-5">
      <table className="w-full border-collapse">
        <tbody>
          {lines.map((line, idx) => {
            let rowClass = "text-[#111827]";
            if (line.startsWith("+") && !line.startsWith("+++")) {
              rowClass = "bg-[#ECFDF5] text-[#065F46]";
            } else if (line.startsWith("-") && !line.startsWith("---")) {
              rowClass = "bg-[#FFF1F2] text-[#9F1239]";
            } else if (line.startsWith("@@")) {
              rowClass = "bg-[#F5F3FF] text-[#5B21B6]";
            } else if (
              line.startsWith("diff --git") ||
              line.startsWith("index ") ||
              line.startsWith("---") ||
              line.startsWith("+++")
            ) {
              rowClass = "bg-[#F1F5F9] text-[#4B5563] font-medium";
            } else if (
              line.startsWith("#!") ||
              line.startsWith("git apply") ||
              line.startsWith("set ")
            ) {
              rowClass = "text-[#6D28D9]";
            }
            return (
              <tr key={idx} className={rowClass}>
                <td className="w-11 select-none border-r border-[#E5E7EB] px-3 py-0.5 text-right text-[#9CA3AF]">
                  {idx + 1}
                </td>
                <td className="whitespace-pre px-4 py-0.5">{line || " "}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function PythonCodeBlock({ code }) {
  const lines = (code || "").split("\n");
  return (
    <div className="overflow-x-auto rounded-lg border border-[#E5E7EB] bg-[#F8FAFC] font-mono text-[12px] leading-5">
      <table className="w-full border-collapse">
        <tbody>
          {lines.map((line, idx) => {
            const trimmed = line.trim();
            let lineClass = "text-[#111827]";
            if (trimmed.startsWith("#")) {
              lineClass = "text-[#6B7280] italic";
            } else if (trimmed.startsWith("def ") || trimmed.startsWith("class ")) {
              lineClass = "text-[#5B21B6] font-semibold";
            } else if (trimmed.startsWith("import ") || trimmed.startsWith("from ")) {
              lineClass = "text-[#6D28D9]";
            } else if (trimmed.startsWith("assert ") || trimmed.startsWith("with pytest.raises")) {
              lineClass = "text-[#065F46]";
            }
            return (
              <tr key={idx} className="hover:bg-[#F1F5F9]/70">
                <td className="w-11 select-none border-r border-[#E5E7EB] px-3 py-0.5 text-right text-[#9CA3AF]">
                  {idx + 1}
                </td>
                <td className={`whitespace-pre px-4 py-0.5 ${lineClass}`}>{line || " "}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function App() {
  const [overview, setOverview] = useState(null);
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [taskDetail, setTaskDetail] = useState(null);
  const [activeTab, setActiveTab] = useState("instruction");
  const [loadingOverview, setLoadingOverview] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setLoadingOverview(true);
    fetch(`${API_BASE}/api/overview`)
      .then((r) => {
        if (!r.ok) throw new Error(`API error (${r.status})`);
        return r.json();
      })
      .then((data) => {
        if (!active) return;
        setOverview(data);
        if (data.tasks?.length && !selectedTaskId) {
          setSelectedTaskId(data.tasks[0].task_id);
        }
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err.message);
      })
      .finally(() => {
        if (active) setLoadingOverview(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedTaskId) return;
    let active = true;
    setLoadingDetail(true);
    fetch(`${API_BASE}/api/tasks/${encodeURIComponent(selectedTaskId)}`)
      .then((r) => {
        if (!r.ok) throw new Error(`Failed loading ${selectedTaskId} (${r.status})`);
        return r.json();
      })
      .then((data) => {
        if (!active) return;
        setTaskDetail(data);
      })
      .catch((err) => {
        if (!active) return;
        setError(err.message);
      })
      .finally(() => {
        if (active) setLoadingDetail(false);
      });
    return () => {
      active = false;
    };
  }, [selectedTaskId]);

  const totalTasks = overview?.total_tasks ?? 0;
  const validTasks = overview?.valid_tasks ?? 0;
  const oraclePassPct = Math.round((overview?.oracle_pass_rate ?? 0) * 100);
  const mutationKillPct = Math.round((overview?.mutation_kill_rate ?? 0) * 100);
  const selectedSummary = overview?.tasks?.find((t) => t.task_id === selectedTaskId);

  return (
    <div className="min-h-screen bg-[#F8F9FB] text-[#111827]">
      {/* Top Bar */}
      <header className="border-b border-[#E5E7EB] bg-[#FFFFFF]">
        <div className="mx-auto flex max-w-7xl items-baseline justify-between px-6 py-4">
          <div className="flex items-baseline gap-3">
            <span className="text-sm font-semibold tracking-tight text-[#111827]">
              Innodata Coding Task Factory
            </span>
            <span className="text-xs text-[#4B5563]">
              Harbor Benchmark Validation &amp; Mutation Suite
            </span>
          </div>
          <span className="font-mono text-xs text-[#5B21B6]">
            pallets/click@{overview?.base_commit_short || "cf19179e"}
          </span>
        </div>

        {/* Flat Horizontal Summary Bar */}
        <div className="border-t border-[#E5E7EB] bg-[#FFFFFF]">
          <div className="mx-auto grid max-w-7xl grid-cols-2 divide-x divide-[#E5E7EB] sm:grid-cols-4">
            <div className="px-6 py-3">
              <span className="text-xs text-[#4B5563]">Tasks Valid</span>
              <div className="mt-0.5 font-mono text-xl font-semibold text-[#111827]">
                {loadingOverview ? "—" : `${validTasks}/${totalTasks}`}
              </div>
            </div>
            <div className="px-6 py-3">
              <span className="text-xs text-[#4B5563]">Oracle Pass</span>
              <div className="mt-0.5 font-mono text-xl font-semibold text-[#5B21B6]">
                {loadingOverview ? "—" : `${oraclePassPct}%`}
              </div>
            </div>
            <div className="px-6 py-3">
              <span className="text-xs text-[#4B5563]">Mutation Kill</span>
              <div className="mt-0.5 font-mono text-xl font-semibold text-[#EA580C]">
                {loadingOverview ? "—" : `${mutationKillPct}%`}
              </div>
            </div>
            <div className="px-6 py-3">
              <span className="text-xs text-[#4B5563]">Target</span>
              <div className="mt-0.5 font-mono text-xl font-semibold text-[#111827]">
                Click {overview?.release || "8.5.1"}
              </div>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-6">
        {error && (
          <div className="mb-6 rounded-xl border border-[#FDBA74] bg-[#FFF7ED] px-4 py-3 text-sm text-[#9A3412]">
            Could not reach Express backend ({error}). Start the API server on port 5000.
          </div>
        )}

        {/* Two-Column Split: Fixed Left Sidebar + Spacious White Detail Pane */}
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
          {/* Left Sidebar List */}
          <aside className="w-full shrink-0 overflow-hidden rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(16,24,40,0.04)] lg:w-80">
            <div className="border-b border-[#E5E7EB] px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-[#4B5563]">
              Tasks ({overview?.tasks?.length || 0})
            </div>

            <div className="divide-y divide-[#E5E7EB]">
              {(overview?.tasks || []).map((task) => {
                const isSelected = task.task_id === selectedTaskId;
                const isHealthy = task.valid && task.mutation?.killed;
                const scoreText =
                  task.oracle_reward !== undefined && task.oracle_reward !== null
                    ? Number(task.oracle_reward).toFixed(1)
                    : "—";

                return (
                  <button
                    key={task.task_id}
                    onClick={() => setSelectedTaskId(task.task_id)}
                    className={`block w-full border-l-[3px] px-4 py-3.5 text-left transition ${
                      isSelected
                        ? "border-l-[#6D28D9] bg-[#F5F3FF]"
                        : "border-l-transparent bg-[#FFFFFF] hover:bg-[#FAFAFC]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`font-mono text-xs font-semibold ${
                          isSelected ? "text-[#5B21B6]" : "text-[#111827]"
                        }`}
                      >
                        {task.task_id}
                      </span>
                      <span className="inline-flex items-center gap-1.5 font-mono text-xs text-[#4B5563]">
                        <span
                          className={`h-2 w-2 rounded-full ${
                            isHealthy ? "bg-[#6D28D9]" : "bg-[#EA580C]"
                          }`}
                        />
                        {scoreText}
                      </span>
                    </div>

                    <div className="mt-1 line-clamp-2 text-sm font-medium text-[#111827]">
                      {task.title}
                    </div>

                    <div className="mt-1.5 font-mono text-[11px] text-[#4B5563]">
                      {task.primary_file}
                    </div>
                  </button>
                );
              })}
            </div>
          </aside>

          {/* Right Detail Pane */}
          <section className="min-w-0 flex-1 rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
            {!selectedTaskId || loadingDetail ? (
              <div className="flex h-80 items-center justify-center text-sm text-[#4B5563]">
                Loading task details...
              </div>
            ) : taskDetail ? (
              <div>
                {/* Detail Header */}
                <div className="border-b border-[#E5E7EB] px-6 py-5">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="flex items-center gap-2 text-xs text-[#4B5563]">
                        <span className="font-mono font-semibold text-[#5B21B6]">
                          {taskDetail.task_id}
                        </span>
                        <span>/</span>
                        <span>{selectedSummary?.subsystem}</span>
                        <span>/</span>
                        <span className="font-mono">{selectedSummary?.primary_file}</span>
                      </div>
                      <h1 className="mt-1.5 text-lg font-semibold text-[#111827]">
                        {selectedSummary?.title || taskDetail.task_id}
                      </h1>
                    </div>

                    {/* Full NOP / ORACLE / MUTATION numbers in detail header */}
                    <div className="flex items-center gap-4 font-mono text-xs">
                      <span className="text-[#4B5563]">
                        NOP{" "}
                        <strong className="text-[#111827]">
                          {Number(selectedSummary?.nop_reward ?? 0).toFixed(1)}
                        </strong>
                      </span>
                      <span className="text-[#4B5563]">
                        ORACLE{" "}
                        <strong className="text-[#5B21B6]">
                          {Number(selectedSummary?.oracle_reward ?? 0).toFixed(1)}
                        </strong>
                      </span>
                      <span className="text-[#4B5563]">
                        MUTATION{" "}
                        <strong className="text-[#EA580C]">
                          {taskDetail.mutation?.mutation_reward !== undefined
                            ? taskDetail.mutation.mutation_reward
                            : "N/A"}
                        </strong>
                      </span>
                    </div>
                  </div>

                  {/* Subtle flat orange-tinted Mutation Probe callout */}
                  {taskDetail.mutation?.original_line && (
                    <div className="mt-4 rounded-lg border border-[#FDBA74] bg-[#FFF7ED] px-4 py-2.5 font-mono text-xs text-[#7C2D12]">
                      <span className="font-semibold text-[#EA580C]">Mutation Probe: </span>
                      <span className="line-through opacity-80">
                        {taskDetail.mutation.original_line.trim()}
                      </span>
                      <span className="mx-2 text-[#EA580C]">→</span>
                      <span className="font-medium text-[#111827]">
                        {taskDetail.mutation.mutated_line.trim()}
                      </span>
                    </div>
                  )}
                </div>

                {/* Crisp Underlined Tabs */}
                <div className="flex gap-6 border-b border-[#E5E7EB] px-6">
                  <button
                    onClick={() => setActiveTab("instruction")}
                    className={`border-b-2 py-3 text-sm font-medium transition ${
                      activeTab === "instruction"
                        ? "border-[#6D28D9] text-[#5B21B6]"
                        : "border-transparent text-[#4B5563] hover:text-[#111827]"
                    }`}
                  >
                    Instruction
                  </button>
                  <button
                    onClick={() => setActiveTab("patch")}
                    className={`border-b-2 py-3 text-sm font-medium transition ${
                      activeTab === "patch"
                        ? "border-[#6D28D9] text-[#5B21B6]"
                        : "border-transparent text-[#4B5563] hover:text-[#111827]"
                    }`}
                  >
                    Oracle Patch
                  </button>
                  <button
                    onClick={() => setActiveTab("tests")}
                    className={`border-b-2 py-3 text-sm font-medium transition ${
                      activeTab === "tests"
                        ? "border-[#6D28D9] text-[#5B21B6]"
                        : "border-transparent text-[#4B5563] hover:text-[#111827]"
                    }`}
                  >
                    Test Suite
                  </button>
                </div>

                {/* Tab Body */}
                <div className="p-6">
                  {activeTab === "instruction" && (
                    <MarkdownRenderer content={taskDetail.instruction_md} />
                  )}

                  {activeTab === "patch" && (
                    <div className="space-y-3">
                      <div className="font-mono text-xs text-[#4B5563]">
                        solution/solve.sh
                      </div>
                      <DiffCodeBlock code={taskDetail.solve_sh} />
                    </div>
                  )}

                  {activeTab === "tests" && (
                    <div className="space-y-6">
                      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                        <div className="rounded-lg border border-[#E5E7EB] bg-[#FAFAFC] p-4">
                          <div className="mb-2 text-xs font-semibold text-[#5B21B6]">
                            fail_to_pass ({taskDetail.fail_to_pass?.length || 0})
                          </div>
                          <ul className="space-y-1 font-mono text-[11px] text-[#111827]">
                            {(taskDetail.fail_to_pass || []).map((nid) => (
                              <li key={nid} className="truncate py-0.5">
                                {nid}
                              </li>
                            ))}
                          </ul>
                        </div>

                        <div className="rounded-lg border border-[#E5E7EB] bg-[#FAFAFC] p-4">
                          <div className="mb-2 text-xs font-semibold text-[#4B5563]">
                            pass_to_pass ({taskDetail.pass_to_pass?.length || 0})
                          </div>
                          <ul className="max-h-44 space-y-1 overflow-y-auto pr-1 font-mono text-[11px] text-[#4B5563]">
                            {(taskDetail.pass_to_pass || []).map((nid) => (
                              <li key={nid} className="truncate py-0.5">
                                {nid}
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>

                      <div className="space-y-2">
                        <div className="font-mono text-xs text-[#4B5563]">
                          tests/{taskDetail.test_file_name || "test_feature.py"}
                        </div>
                        <PythonCodeBlock code={taskDetail.test_file_content} />
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ) : null}
          </section>
        </div>
      </main>
    </div>
  );
}
