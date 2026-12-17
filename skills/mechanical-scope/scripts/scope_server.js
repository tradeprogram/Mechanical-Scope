// mechanical-scope 뷰어 서버(node, 설치 없음) — research_runs 폴더를 127.0.0.1에만 띄우고,
// 팝업에서 보낸 질문·되묻기 답을 받아 Claude Code(`claude -p`)를 돌린 뒤 진행 상황을 events.jsonl에 기록한다.
// 사용: node scope_server.js ROOT PORT   (환경 변수 SCOPE_KEY = 요청 비밀 키, SCOPE_CLAUDE = claude 실행 파일)
// 보안: 127.0.0.1에만 묶음 · 쓰기 요청(POST)은 X-Scope-Key 헤더와 같은 출처(Origin)만 받음 · RUN 이름은 ROOT 바로 아래 폴더만.
const http = require("http"), fs = require("fs"), path = require("path"), { spawn, execFile } = require("child_process");
const ROOT = path.resolve(process.argv[2]); const PORT = Number(process.argv[3]);
const KEY = process.env.SCOPE_KEY || ""; const CLAUDE = process.env.SCOPE_CLAUDE || "claude";
const PRE = process.env.SCOPE_CLAUDE_PRE ? [process.env.SCOPE_CLAUDE_PRE] : [];   // 시험용(가짜 응답기 스크립트)
// 속도(2026-12-13): 팝업 작업에는 사용자 훅(한국어 점검·기억 기록·스킬 안내)과 외부 연결(MCP) 26개가 필요 없다 → 끄면 시작 11초→5초, 도구 목록 352→30.
// 추론 강도는 medium(기본 SCOPE_EFFORT), 모델은 사용자 기본값(SCOPE_MODEL로 바꿀 수 있음). 조사원·검증 에이전트는 sonnet(SCOPE_AGENT_MODEL).
const FAST = ["--settings", JSON.stringify({ disableAllHooks: true }), "--strict-mcp-config", "--mcp-config", JSON.stringify({ mcpServers: {} }), "--no-chrome", "--effort", process.env.SCOPE_EFFORT || "medium"].concat(process.env.SCOPE_MODEL ? ["--model", process.env.SCOPE_MODEL] : []);
const AGENT_MODEL = process.env.SCOPE_AGENT_MODEL || "sonnet";
const HERE = __dirname; const LOG = path.join(HERE, "scope_log.py"); const CHECK = path.join(HERE, "scope_check.py"); const PIPE = path.join(HERE, "..", "references", "scope_pipeline.md");
const ORIGIN = `http://127.0.0.1:${PORT}`;
const jobs = new Map();
const MIME = { ".html": "text/html; charset=utf-8", ".jsonl": "text/plain; charset=utf-8", ".json": "application/json; charset=utf-8", ".md": "text/plain; charset=utf-8",
  ".txt": "text/plain; charset=utf-8", ".csv": "text/plain; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".pdf": "application/pdf" };
const sleep = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);

function runDir(name) {
  if (typeof name !== "string" || !name || /[\\/:*?"<>|]/.test(name) || name.startsWith(".") || name.startsWith("_") || name.includes("..")) return null;
  const d = path.join(ROOT, name); return path.dirname(d) === ROOT ? d : null;
}
function append(run, ev) {   // scope_log.py와 같은 잠금 파일(.events.lock)을 써서 동시 기록을 막는다
  const d = runDir(run); if (!d) return; fs.mkdirSync(d, { recursive: true });
  ev.t = Math.round(Date.now()) / 1000; const lock = path.join(d, ".events.lock"); let fd = null;
  for (let i = 0; i < 400 && fd === null; i++) {
    try { fd = fs.openSync(lock, "wx"); } catch (_) {
      try { if (Date.now() - fs.statSync(lock).mtimeMs > 10000) fs.unlinkSync(lock); } catch (_) {}
      sleep(25);
    }
  }
  try { fs.appendFileSync(path.join(d, "events.jsonl"), JSON.stringify(ev) + "\n", "utf8"); }
  finally { if (fd !== null) { fs.closeSync(fd); try { fs.unlinkSync(lock); } catch (_) {} } }
}
function readEvents(d) {
  const out = []; let txt = ""; try { txt = fs.readFileSync(path.join(d, "events.jsonl"), "utf8"); } catch (_) { return out; }
  for (const l of txt.split("\n")) { if (!l.trim()) continue; try { out.push(JSON.parse(l)); } catch (_) {} }
  return out;
}
const sysPrompt = d => [
  "[mechanical-scope 팝업 처리기] 너는 Mechanical Scope 조사 뷰어(팝업 창)에서 들어온 요청을 처리한다. 사용자는 팝업 화면만 보고 있다.",
  `- 작업 폴더(RUN): ${d}. 조사 기록은 events.jsonl, 노트는 notes\\, 보고서는 reports\\에 둔다. 이 폴더 밖의 파일은 만들거나 고치지 않는다.`,
  `- 새 조사는 먼저 ${PIPE}를 읽고 그 절차(전방위 혼합 조사, 논문 갈래만 되묻기, 하위 과제 병렬 조사, 선별, 근거 구절로 작성, 검증)를 따른다. mechanical-scope 스킬의 모듈을 써도 된다.`,
  `- 사건 기록 명령: python -X utf8 "${LOG}" "${d}" 종류 키=값 ... (값이 목록·객체면 JSON 문자열로). 하위 과제(task)·단계(stage)·출처(ref)·구절(chunk)·문장(sent)·판정(verdict)·결과물(output)·후속 질문(suggest)·되묻기(ask)는 이 명령으로 기록한다.`,
  "- 진행 설명, 최종 답, 웹 검색·페이지 읽기 같은 도구 사용 줄은 뷰어가 자동으로 기록한다. say·reply 사건은 직접 기록하지 말고 그냥 글로 쓴다.",
  "- AskUserQuestion 도구는 쓸 수 없다. 논문 갈래 범위를 되물어야 하면 ask 사건(문항마다 id·idx·total·multi·question·options=[{label,desc}])을 기록한 뒤 '되묻기 답을 기다립니다' 한 줄만 쓰고 차례를 끝낸다. 답은 다음 메시지로 온다.",
  "- 후속 질문에는 지금까지의 기록(events.jsonl·notes·reports)을 읽고 이어서 답한다. 새로 찾은 출처는 ref·chunk로 기록한다.",
  "- 화면에 보이는 모든 글(진행 설명 포함)은 한국어로 쓴다. 진행 설명은 사용자가 알아야 할 조사 진행(무엇을 찾는지·무엇을 확인했는지)만 한 줄로 쓰고, 명령 사용법·파일 처리 같은 내부 작업 혼잣말은 쓰지 않는다.",
  "- 사건 여러 개를 한 번에 기록할 때는 RUN\\_tmp\\에 JSONL 파일을 Write로 만든 뒤 python -X utf8 scope_log.py RUN - < 파일 형태로 넣는다.",
  `- 속도 규칙: 조사원·검증 에이전트는 Agent 도구에 model: "${AGENT_MODEL}"를 넣어 띄운다(본 작성·판단은 너). 조사원 예산·선별·검증 횟수는 절차 파일의 '속도 예산'을 지킨다. 사건 기록은 모아서 한 번에 넣는다.`,
  `- 점검 명령: python -X utf8 "${CHECK}" "${d}" check (수집 직후, 중복·DOI·구절 원문 대조) / python -X utf8 "${CHECK}" "${d}" check --dry _tmp/tN.jsonl (조사원이 기록 직전에, 구절 미리 대조 — 조사원 지시문에 넣을 것) / python -X utf8 "${CHECK}" "${d}" kr "영문 검색어" "한글 검색어" [시작 연도] (국내 논문 후보, 국내 갈래 조사원이 먼저) / python -X utf8 "${CHECK}" "${d}" gaps [시작 연도] (check 다음, 빠뜨린 핵심 논문 후보) / python -X utf8 "${CHECK}" "${d}" full 4 (gaps 다음, 공개 전문) / python -X utf8 "${CHECK}" "${d}" lint (문장 기록 뒤 검증 전, 구절에 없는 표현) / python -X utf8 "${CHECK}" "${d}" render _tmp\\answer.md "reports\\<주제>.md" (보고서 생성).`,
  "- 새 조사의 최종 답: 사실 문장은 sent로 기록해 검증받고, 답 틀 RUN\\_tmp\\answer.md에는 사실 자리를 {s1} 같은 문장 id로만 두고, 검증 집계는 손으로 쓰지 않고 {stats} 한 자리로 둔다(화면이 검증 문장·인용 번호·기록에서 계산한 집계로 채움). 검증은 검증 에이전트 2개를 동시에 띄워 판정 파일을 받고 scope_check.py merge로 합친다(절차 파일 6절). 마지막 메시지는 '@file _tmp/answer.md' 한 줄. 수치를 지어내지 않는다.",
  "- 후속 질문(2026-12-14): 새 사실을 더하면 새 조사처럼 sent(이어지는 새 id)로 기록해 검증 에이전트 판정을 받고, 답 틀 RUN\\_tmp\\answer_N.md(N은 차례 번호)에 {sN}로 둔 뒤 마지막 메시지 '@file _tmp/answer_N.md'. 기존 기록만 다시 정리하는 답(표로 바꾸기·요약·비교)은 기존 sent id를 {sN}로 다시 쓰고(종합은 kind=synth from=[...]) 검증을 새로 돌리지 않는다. 사실 주장이 없는 짧은 설명·사용법 안내만 마크다운으로 바로 답한다.",
].join("\n");
const TOOLS = ["Read", "Glob", "Grep", "WebSearch", "WebFetch", "Write", "Edit", "Agent", "Task", "Skill", "TodoWrite", "Bash(python -X utf8 *scope_log.py*)", "Bash(python *scope_log.py*)", "Bash(python -X utf8 *scope_check.py*)", "Bash(python *scope_check.py*)"].join(",");

function actFor(run, c, sub) {
  const n = c.name, i = c.input || {}; const base = s => path.basename(String(s || ""));
  if (n === "WebSearch") return append(run, { type: "act", icon: "search", text: `웹 검색 · ${i.query || ""}`, sub });
  if (n === "WebFetch") return append(run, { type: "read", url: i.url || "", sub });
  if (n === "Agent" || n === "Task") return append(run, { type: "act", icon: "agent", text: `조사원 시작 · ${i.description || ""}` });
  if (n === "Skill") return append(run, { type: "act", icon: "skill", text: `스킬 · ${i.skill || i.name || ""}` });
  if (n === "Read") return sub ? null : append(run, { type: "act", icon: "file", text: `파일 읽기 · ${base(i.file_path)}` });
  if (n === "Write" || n === "Edit") return append(run, { type: "act", icon: "file", text: `파일 저장 · ${base(i.file_path)}`, sub });
  if (n === "Bash" && /scope_log\.py/.test(i.command || "")) return null;
  if (n === "Bash") return append(run, { type: "act", icon: "cmd", text: "명령 실행", sub });
  return null;
}
function startJob(run, prompt) {
  const d = runDir(run); if (!d || jobs.has(run)) return false;
  let sess = null; try { sess = JSON.parse(fs.readFileSync(path.join(d, "session.json"), "utf8")).session_id; } catch (_) {}
  const args = [...PRE, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", ...FAST, "--allowedTools", TOOLS, "--append-system-prompt", sysPrompt(d)];
  if (sess) args.push("--resume", sess);
  append(run, { type: "job", state: "running" });
  let p;
  try { p = spawn(CLAUDE, args, { cwd: d, windowsHide: true, env: Object.assign({}, process.env, { SCOPE_RUN: d }) }); }
  catch (e) { append(run, { type: "job", state: "error", msg: "claude를 실행하지 못했다: " + e.message }); return true; }
  const job = { p, stopped: false, err: "", gotResult: false, said: new Set() }; jobs.set(run, job);
  p.stdin.end(prompt, "utf8");
  let buf = "", pending = null, lastAsk = false, held = null, heldAns = false, killT = null;   // held: 마지막 result만 최종 답으로(조사원 완료 알림마다 result가 여러 번 옴)
  const flush = () => { if (pending && pending.trim() && /[가-힣]/.test(pending) && !job.said.has(pending.trim())) { job.said.add(pending.trim()); append(run, { type: "say", text: pending.trim() }); } pending = null; };   // 한글 없는 내부 혼잣말은 화면에 올리지 않음
  const handle = line => {
    let e; try { e = JSON.parse(line); } catch (_) { return; }
    if (e.type === "system" && e.subtype === "init" && e.session_id) { fs.writeFileSync(path.join(d, "session.json"), JSON.stringify({ session_id: e.session_id })); return; }
    if (e.type === "assistant" && e.message && Array.isArray(e.message.content)) {
      const sub = !!e.parent_tool_use_id;
      for (const c of e.message.content) {
        if (c.type === "text" && !sub) { flush(); pending = c.text; }
        else if (c.type === "tool_use") {
          if (!sub) flush();
          if (c.name === "Bash" && /scope_log\.py/.test((c.input || {}).command || "") && /\bask\b|"type":\s*"ask"/.test(c.input.command)) lastAsk = true;
          actFor(run, c, sub);
        }
      }
      return;
    }
    if (e.type === "result") {
      job.gotResult = true; pending = null;
      let txt = String(e.result || "").trim();
      const mf = txt.match(/^@file\s+(\S[^\n]*)$/);   // 마지막 메시지가 "@file _tmp/answer.md"면 그 답 틀 파일을 답으로(같은 글을 두 번 쓰지 않게)
      if (mf) { const fp = path.resolve(d, mf[1].trim()); if (fp.startsWith(d + path.sep)) try { txt = fs.readFileSync(fp, "utf8").trim(); } catch (_) {} }
      if (held && heldAns && !mf && !e.is_error) {   // 답(@file)이 나온 뒤 늦게 온 상태 메시지는 답을 덮지 않고 진행 안내로(2026-12-14 시험에서 답이 밀려남)
        if (txt && /[가-힣]/.test(txt) && !job.said.has(txt)) { job.said.add(txt); append(run, { type: "say", text: txt }); }
        return;
      }
      if (held && /[가-힣]/.test(held) && !job.said.has(held)) { job.said.add(held); append(run, { type: "say", text: held }); }   // 이미 보인 진행 안내는 다시 올리지 않음   // 앞선 result는 중간 진행 알림으로
      held = null;
      if (e.is_error) append(run, { type: "reply", text: txt || "오류로 멈췄습니다.", error: true });
      else if (txt && !(lastAsk && txt.length < 60)) { held = txt; heldAns = !!mf; }
      if (mf && !killT) killT = setTimeout(() => { try { if (jobs.has(run)) { append(run, { type: "say", text: "답을 낸 뒤에도 남은 작업이 있어 90초 뒤 정리했습니다." }); p.kill(); } } catch (_) {} }, 90000);   // 답 뒤에 늦은 조사원을 기다리지 않음
    }
  };
  p.stdout.setEncoding("utf8");
  p.stdout.on("data", ch => { buf += ch; let k; while ((k = buf.indexOf("\n")) >= 0) { const l = buf.slice(0, k); buf = buf.slice(k + 1); if (l.trim()) handle(l); } });
  p.stderr.setEncoding("utf8"); p.stderr.on("data", ch => { job.err = (job.err + ch).slice(-4000); });
  p.on("error", e => { job.err += String(e.message || e); });
  p.on("close", code => {
    if (buf.trim()) handle(buf); jobs.delete(run); if (killT) clearTimeout(killT);
    if (held) { append(run, { type: "reply", text: held }); held = null; }
    if (job.err) try { fs.appendFileSync(path.join(d, "_claude_stderr.log"), `[${new Date().toISOString()}] ${job.err}\n`, "utf8"); } catch (_) {}
    const nolog = /not logged in|please run \/login/i.test(job.err);
    append(run, { type: "job", state: job.stopped ? "stopped" : (code === 0 || job.gotResult) ? "done" : "error",
      msg: job.stopped ? "사용자가 멈춤" : nolog ? "claude 로그인이 필요합니다(터미널에서 claude 실행 후 /login)" : (code === 0 || job.gotResult) ? "" : ("claude 종료 코드 " + code + (job.err ? " · " + job.err.split("\n").filter(Boolean).slice(-1)[0] : "")) });
  });
  return true;
}
function body(req, cb) {
  let b = ""; req.setEncoding("utf8");
  req.on("data", c => { b += c; if (b.length > 200000) req.destroy(); });
  req.on("end", () => { let j = null; try { j = JSON.parse(b || "{}"); } catch (_) {} cb(j); });
}
const send = (res, code, obj) => { res.writeHead(code, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }); res.end(JSON.stringify(obj)); };

function api(req, res, u) {
  if (req.method === "GET" && u.pathname === "/_api/runs") {
    const out = [];
    for (const n of fs.readdirSync(ROOT)) {
      const d = runDir(n); if (!d) continue; let st; try { st = fs.statSync(d); } catch (_) { continue; } if (!st.isDirectory()) continue;
      const ev = readEvents(d); if (!ev.length && !jobs.has(n)) continue;
      let title = n, last = st.mtimeMs / 1000, done = false;
      for (const e of ev) { if (e.type === "run" && e.title) title = e.title; if (e.t) last = e.t; if (e.type === "stage" && e.stage === "done") done = true; }
      out.push({ name: n, title, last, running: jobs.has(n), done });
    }
    return send(res, 200, out.sort((a, b) => b.last - a.last));
  }
  if (req.method !== "POST") return send(res, 405, { error: "method" });
  if (!KEY || req.headers["x-scope-key"] !== KEY) return send(res, 403, { error: "key" });
  if (req.headers.origin && req.headers.origin !== ORIGIN) return send(res, 403, { error: "origin" });
  body(req, j => {
    if (!j) return send(res, 400, { error: "json" });
    if (u.pathname === "/_api/ask") {
      const text = String(j.text || "").trim(); if (!text) return send(res, 400, { error: "empty" });
      let run = j.run;
      if (!run) {   // 새 조사: 질문 앞부분으로 폴더 이름을 만든다
        const stem = text.replace(/[\\/:*?"<>|\r\n\t.]/g, " ").replace(/\s+/g, " ").trim().slice(0, 28).trim() || "조사";
        run = stem; let k = 2; while (fs.existsSync(path.join(ROOT, run))) run = `${stem} ${k++}`;
      }
      const d = runDir(run); if (!d) return send(res, 400, { error: "run" });
      if (jobs.has(run)) return send(res, 409, { error: "busy" });
      const ev = readEvents(d); const isNew = !ev.some(e => e.type === "run");
      const extra = (j.full ? "\n(논문은 가능한 한 전문을 읽고 답한다.)" : "") + (j.skill ? `\n(mechanical-scope 스킬의 ${j.skill} 모듈을 따른다.)` : "");
      if (isNew) { append(run, { type: "run", title: text.slice(0, 40), question: text, mode: "mixed", lang: "ko" }); }
      else append(run, { type: "user", text });
      startJob(run, (isNew ? "새 조사 질문: " : "후속 질문: ") + text + extra);
      return send(res, 200, { run });
    }
    if (u.pathname === "/_api/answer") {
      const run = j.run, d = runDir(run); if (!d) return send(res, 400, { error: "run" });
      if (jobs.has(run)) return send(res, 409, { error: "busy" });
      const asks = new Map(readEvents(d).filter(e => e.type === "ask").map(e => [e.id, e]));
      const lines = [];
      for (const a of (Array.isArray(j.answers) ? j.answers : [])) {
        const ch = [].concat(a.chosen || []).map(String); append(run, { type: "answer", id: a.id, chosen: ch, other: a.other || undefined, skip: a.skip || undefined });
        const q = asks.get(a.id) || {}; lines.push(`- ${q.question || a.id}: ${a.skip ? "(건너뜀)" : [...ch, a.other].filter(Boolean).join(", ")}`);
      }
      startJob(run, "되묻기 답:\n" + lines.join("\n") + "\n이 조건으로 조사를 이어간다.");
      return send(res, 200, { ok: true });
    }
    if (u.pathname === "/_api/stop") {
      const job = jobs.get(j.run); if (!job) return send(res, 200, { ok: false });
      job.stopped = true; execFile("taskkill", ["/PID", String(job.p.pid), "/T", "/F"], () => {});
      return send(res, 200, { ok: true });
    }
    if (u.pathname === "/_api/rename") {   // 기록 이름 바꾸기: 폴더는 그대로 두고 표시 제목만(run 사건을 덧붙임, 마지막 제목이 쓰임)
      const run = j.run, d = runDir(run); if (!d || !fs.existsSync(d)) return send(res, 400, { error: "run" });
      const title = String(j.title || "").replace(/[\r\n\t]+/g, " ").trim().slice(0, 60);
      if (!title) return send(res, 400, { error: "빈 이름" });
      append(run, { type: "run", title });
      return send(res, 200, { ok: true, title });
    }
    if (u.pathname === "/_api/delete") {   // 최근 기록 지우기: 영구 삭제 대신 research_runs\_trash로 옮김(되살릴 수 있음)
      const run = j.run, d = runDir(run); if (!d) return send(res, 400, { error: "run" });
      if (jobs.has(run)) return send(res, 409, { error: "busy" });
      if (!fs.existsSync(d)) return send(res, 404, { error: "none" });
      const T = path.join(ROOT, "_trash"); fs.mkdirSync(T, { recursive: true });
      const n0 = new Date(), st = new Date(n0 - n0.getTimezoneOffset() * 60000).toISOString().replace(/[-:T]/g, "").slice(0, 14);   // 이 PC 시각
      const dst = path.join(T, `${run}__${st}`);
      if (path.dirname(dst) !== T) return send(res, 400, { error: "run" });
      let tries = 0;   // 탐색기·편집기가 폴더를 잡고 있으면 Windows가 이동을 막음(EPERM/EBUSY) → 잠깐씩 다시 시도
      const go = () => {
        try { fs.renameSync(d, dst); return send(res, 200, { ok: true, moved: path.basename(dst) }); }
        catch (e) {
          const locked = e.code === "EPERM" || e.code === "EBUSY" || e.code === "EACCES";
          if (locked && ++tries < 6) return setTimeout(go, 400);
          return send(res, 500, { error: locked ? "폴더가 다른 프로그램(탐색기·편집기 등)에서 열려 있어 옮기지 못했어요. 닫고 다시 눌러 주세요" : "이동 실패 " + e.code });
        }
      };
      return go();
    }
    send(res, 404, { error: "api" });
  });
}
http.createServer((req, res) => {
  const u = new URL(req.url, ORIGIN);
  if (u.pathname.startsWith("/_api/")) return api(req, res, u);
  if (req.method !== "GET") { res.writeHead(405); return res.end(); }
  let p; try { p = decodeURIComponent(u.pathname); } catch (_) { res.writeHead(400); return res.end(); }
  if (p.endsWith("/")) p += "index.html";
  const f = path.normalize(path.join(ROOT, p));
  if (!f.startsWith(ROOT + path.sep) || path.basename(f) === "session.json") { res.writeHead(404); return res.end(); }
  fs.readFile(f, (err, data) => {
    if (err) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": MIME[path.extname(f).toLowerCase()] || "application/octet-stream", "Cache-Control": "no-store" }); res.end(data);
  });
}).listen(PORT, "127.0.0.1");
