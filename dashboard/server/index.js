import cors from "cors";
import express from "express";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "..", "..");

const app = express();
const PORT = Number(process.env.PORT || 5000);

app.use(cors());
app.use(express.json());

function readJsonSafe(filePath, fallback = null) {
  try {
    if (!fs.existsSync(filePath)) return fallback;
    return JSON.parse(fs.readFileSync(filePath, "utf-8"));
  } catch {
    return fallback;
  }
}

function readTextSafe(filePath, fallback = "") {
  try {
    if (!fs.existsSync(filePath)) return fallback;
    return fs.readFileSync(filePath, "utf-8");
  } catch {
    return fallback;
  }
}

app.get("/api/overview", (_req, res) => {
  const validation = readJsonSafe(path.join(REPO_ROOT, "validation_report.json"), {
    repo: "pallets/click",
    base_commit: "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    total_tasks: 0,
    valid_tasks: 0,
    failed_tasks: 0,
    results: [],
  });

  const mutation = readJsonSafe(path.join(REPO_ROOT, "mutation_report.json"), {
    total_tasks: 0,
    killed_mutants: 0,
    survived_mutants: 0,
    mutation_kill_rate: 0,
    results: [],
  });

  const mutationById = new Map(
    (mutation.results || []).map((item) => [item.task_id, item])
  );

  const tasks = (validation.results || []).map((valItem) => {
    const mutItem = mutationById.get(valItem.task_id) || null;
    return {
      ...valItem,
      mutation: mutItem
        ? {
            killed: mutItem.killed,
            mutation_reward: mutItem.mutation_reward,
            errors: mutItem.errors || [],
            original_line: mutItem.original_line || "",
            mutated_line: mutItem.mutated_line || "",
            harbor_log_dir: mutItem.harbor_log_dir || null,
          }
        : null,
    };
  });

  const totalTasks = validation.total_tasks || tasks.length;
  const validTasks = validation.valid_tasks ?? tasks.filter((t) => t.valid).length;
  const killedMutants =
    mutation.killed_mutants ?? tasks.filter((t) => t.mutation?.killed).length;

  const subsystemMap = new Map();
  for (const t of tasks) {
    const key = t.subsystem || "Unknown";
    if (!subsystemMap.has(key)) {
      subsystemMap.set(key, {
        subsystem: key,
        primary_file: t.primary_file,
        total: 0,
        valid: 0,
        killed: 0,
      });
    }
    const entry = subsystemMap.get(key);
    entry.total += 1;
    if (t.valid) entry.valid += 1;
    if (t.mutation?.killed) entry.killed += 1;
  }

  const baseCommit = validation.base_commit || "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1";

  res.json({
    repo: validation.repo || "pallets/click",
    release: "8.5.1",
    base_commit: baseCommit,
    base_commit_short: baseCommit.slice(0, 8),
    total_tasks: totalTasks,
    valid_tasks: validTasks,
    failed_tasks: validation.failed_tasks ?? totalTasks - validTasks,
    oracle_pass_rate: totalTasks > 0 ? validTasks / totalTasks : 0,
    killed_mutants: killedMutants,
    mutation_kill_rate:
      mutation.mutation_kill_rate ?? (totalTasks > 0 ? killedMutants / totalTasks : 0),
    subsystem_breakdown: Array.from(subsystemMap.values()),
    tasks,
  });
});

app.get("/api/tasks/:id", (req, res) => {
  const taskId = req.params.id;
  if (!/^[a-zA-Z0-9._-]+$/.test(taskId)) {
    return res.status(400).json({ error: "Invalid task ID format" });
  }

  const taskDir = path.join(REPO_ROOT, "tasks", taskId);
  if (!fs.existsSync(taskDir) || !fs.statSync(taskDir).isDirectory()) {
    return res.status(404).json({ error: `Task '${taskId}' not found` });
  }

  const testsDir = path.join(taskDir, "tests");
  let testFileName = null;
  let testFileContent = "";

  if (fs.existsSync(testsDir)) {
    const entries = fs.readdirSync(testsDir);
    testFileName = entries.find((f) => /^test_[a-zA-Z0-9_]+\.py$/.test(f)) || null;
    if (testFileName) {
      testFileContent = readTextSafe(path.join(testsDir, testFileName));
    }
  }

  const validation = readJsonSafe(path.join(REPO_ROOT, "validation_report.json"), { results: [] });
  const mutation = readJsonSafe(path.join(REPO_ROOT, "mutation_report.json"), { results: [] });

  const valMeta = (validation.results || []).find((r) => r.task_id === taskId) || null;
  const mutMeta = (mutation.results || []).find((r) => r.task_id === taskId) || null;

  res.json({
    task_id: taskId,
    instruction_md: readTextSafe(path.join(taskDir, "instruction.md")),
    solve_sh: readTextSafe(path.join(taskDir, "solution", "solve.sh")),
    fail_to_pass: readJsonSafe(path.join(testsDir, "fail_to_pass.json"), []),
    pass_to_pass: readJsonSafe(path.join(testsDir, "pass_to_pass.json"), []),
    test_file_name: testFileName,
    test_file_content: testFileContent,
    validation: valMeta,
    mutation: mutMeta,
  });
});

const clientDist = path.join(REPO_ROOT, "dashboard", "client", "dist");
if (fs.existsSync(clientDist)) {
  app.use(express.static(clientDist));
}

app.listen(PORT, () => {
  console.log(`Task Factory Dashboard API listening on http://localhost:${PORT}`);
});
