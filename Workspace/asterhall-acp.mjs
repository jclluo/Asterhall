// Single-turn ACP client. Only the local launcher can answer an approval.
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { createInterface } from 'node:readline';
import { parseArgs } from 'node:util';

const [binary, ...args] = process.argv.slice(2);
const { values } = parseArgs({ args, options: {
  mode: { type: 'string' }, model: { type: 'string' }, effort: { type: 'string' }, resume: { type: 'string' }
}});
if (!['plan', 'accept-edits'].includes(values.mode)) throw Error('Invalid mode');
const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
const calls = new Map(), approvals = new Map();
let child, sessionId, seq = 0, finished = false, blocked = false, text = '';
const emit = msg => process.stdout.write(JSON.stringify(msg) + '\n');
const send = msg => child.stdin.write(JSON.stringify({ jsonrpc: '2.0', ...msg }) + '\n');

function finish(code) {
  if (finished) return;
  finished = true;
  for (const call of calls.values()) clearTimeout(call.timeout);
  if (child) {
    child.stdin.end();
    child.kill();
  }
  emit(code ? { kind: 'error', code } : { kind: 'result', text: text.trim(), blocked });
  input.close();
  process.stdin.pause();
}

function request(method, params) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    const timeout = setTimeout(() => finish('timeout'), method === 'session/prompt' ? 3600000 : 30000);
    calls.set(id, { resolve, reject, timeout });
    send({ id, method, params });
  });
}

function permission(id, params) {
  const choices = params.options ?? [];
  const once = choices.find(o => o.kind === 'allow_once');
  const decline = choices.find(o => o.kind === 'reject_once');
  const call = params.toolCall ?? {};
  const tool = call.name || call.title;
  const reply = allow => {
    const option = allow ? once : decline;
    const outcome = option ? { outcome: 'selected', optionId: option.optionId } : { outcome: 'cancelled' };
    send({ id, result: { outcome } });
  };
  if (!once || !tool || tool === 'AskUserQuestion' || !call.rawInput ||
      (values.mode === 'plan' && !/^(Read|Glob|Grep|view_file|list_dir|find_by_name|grep_search)$/i.test(tool))) {
    blocked = true;
    return reply(false);
  }
  const key = randomUUID();
  approvals.set(key, reply);
  emit({ kind: 'permission', id: key, tool, details: JSON.stringify(call.rawInput, null, 2) });
}

function receive(line) {
  const { id, method, result, params, error } = JSON.parse(line);
  if (!method) {
    const call = calls.get(id);
    if (!call) return;
    clearTimeout(call.timeout);
    calls.delete(id);
    if (error) call.reject(Error(error.message));
    else call.resolve(result);
    return;
  }
  if (sessionId && params?.sessionId === sessionId) {
    if (method === 'session/request_permission' && id != null) return permission(id, params);
    const update = params.update;
    if (method === 'session/update' && update?.sessionUpdate === 'agent_message_chunk' &&
        update.content?.type === 'text') text += update.content.text;
    if (method === 'session/update' && update?.sessionUpdate === 'usage_update')
      emit({ kind: 'usage', used: update.used, size: update.size });
  }
  if (id != null) send({ id, error: { code: -32601, message: 'Unsupported request' } });
}

// Nothing has been sent yet, so an expired session can safely be replaced by a new one.
async function open() {
  const place = { cwd: process.cwd(), mcpServers: [] };
  if (values.resume) {
    try {
      const session = await request('session/resume', { sessionId: values.resume, ...place });
      if (session?.modes) return { ...session, sessionId: values.resume, resumed: true };
    } catch { /* Fall through to a new session. */ }
  }
  return request('session/new', place);
}

async function run(prompt, resumed) {
  const argv = ['acp', '--sandbox', '--add-dir', process.cwd()];
  if (process.env.ASTERHALL_INPUT_ROOT) argv.push('--add-dir', process.env.ASTERHALL_INPUT_ROOT);
  child = spawn(binary, argv, { stdio: ['pipe', 'pipe', 'ignore'], windowsHide: true });
  child.on('error', () => finish('connection'));
  child.stdin.on('error', () => finish('connection'));
  child.on('close', () => finish('connection'));
  createInterface({ input: child.stdout, crlfDelay: Infinity }).on('line', line => {
    if (!finished) {
      try { receive(line); } catch { finish('connection'); }
    }
  });
  await request('initialize', { protocolVersion: 1, clientCapabilities: {} });
  const session = await open();
  sessionId = session.sessionId;
  if (!sessionId) return finish('connection');
  for (const [kind, value] of [['model', values.model], ['thought_level', values.effort]]) {
    if (!value) continue;
    const config = session.configOptions?.find(o => o.category === kind || o.id === kind);
    const options = config?.options?.flatMap(o => o.options ?? [o]) ?? [];
    const base = kind === 'model' ? value.replace(/-(low|medium|high|xhigh|max)$/, '') : value;
    const option = options.find(o => o.value === value) ?? options.find(o => o.value === base);
    if (!option) return finish('settings');
    if (config.currentValue !== option.value) {
      await request('session/set_config_option', { sessionId, configId: config.id, value: option.value });
    }
  }
  if (!session.modes?.availableModes.some(m => m.id === values.mode)) return finish('mode');
  if (session.modes.currentModeId !== values.mode) {
    await request('session/set_mode', { sessionId, modeId: values.mode });
  }
  const instructions = values.mode === 'plan'
    ? 'Read only. Do not run shell commands, change files or switch modes.'
    : 'Stay in the assigned working directory. Ask before external actions.';
  emit({ kind: 'session', id: sessionId, resumed: session.resumed === true });
  const body = session.resumed && resumed ? resumed : prompt;
  const reply = await request('session/prompt', {
    sessionId, prompt: [{ type: 'text', text: instructions + '\n\n' + body }]
  });
  if (reply.stopReason !== 'end_turn' || !text.trim()) return finish(blocked ? 'permission' : 'incomplete');
  finish();
}

input.on('line', line => {
  let data;
  try { data = JSON.parse(line); } catch { return finish('connection'); }
  if (data.kind === 'cancel') return finish('stopped');
  if (data.kind === 'decision') {
    approvals.get(data.id)?.(data.allow === true);
    approvals.delete(data.id);
  }
  if (data.kind === 'start' && !child && typeof data.prompt === 'string') {
    run(data.prompt, data.resumed).catch(error => {
      const message = error.message;
      finish(/quota|429|rate limit/i.test(message) ? 'quota' :
        /unauthenticated|sign in|login required|401/i.test(message) ? 'signin' : 'connection');
    });
  }
});
input.on('close', () => finish('stopped'));
