/**
 * dsh-pet-lcd — host companion for the desktop-pet LCD streamer.
 *
 * It listens to the DSH `session/event` stream and mirrors the same six work
 * states that dsh-pet uses (thinking / working / result / waiting / success /
 * error) into a tiny JSON file.  The elevated Python helper (run via
 * tools/lcd_on.cmd) reads that file and streams the matching 480x480 animation
 * to the Lian Li HydroShift LCD over HID.
 *
 * This host plugin never touches the HID device itself.  Keeping file I/O and
 * the elevated HID helper separate means the plugin stays lightweight and the
 * cooling-critical L-Connect service is only paused by the explicit launcher.
 */
import { mkdirSync, writeFileSync, renameSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const STATES = new Set(['idle', 'thinking', 'working', 'result', 'waiting', 'success', 'error']);

function dataDir() {
  const home = process.env.DSH_HOME || join(process.env.USERPROFILE || process.env.HOME || homedir(), '.dsh');
  return join(home, 'dsh-pet-lcd');
}

function turnEndKind(event) {
  return String(event?.data?.reason?.kind ?? '');
}

export function apply(ctx, config = {}) {
  const dir = dataDir();
  let stateFile = join(dir, 'state.json');
  try {
    mkdirSync(dir, { recursive: true });
    writeFileSync(stateFile, JSON.stringify({ state: 'idle', updatedAt: Date.now() }));
  } catch (e) {
    console.warn('[dsh-pet-lcd] cannot write state file:', e?.message || e);
  }

  let current = 'idle';
  let timer = null;

  function write(next, extra = {}) {
    current = next;
    const payload = JSON.stringify({ state: next, updatedAt: Date.now(), ...extra });
    try {
      const tmp = stateFile + '.tmp';
      writeFileSync(tmp, payload);
      renameSync(tmp, stateFile);
    } catch (e) {
      console.warn('[dsh-pet-lcd] state write failed:', e?.message || e);
    }
  }

  function clearTimer() {
    if (timer) {
      clearTimeout(timer);
      timer = null;
    }
  }

  function scheduleIdle(ms) {
    clearTimer();
    timer = setTimeout(() => {
      timer = null;
      if (current === 'success' || current === 'error') write('idle');
    }, ms);
    if (timer.unref) timer.unref();
  }

  function setState(next) {
    if (!STATES.has(next)) next = 'idle';
    if (next === current) {
      // A repeated terminal state event should restart its display window.
      if (next === 'success') scheduleIdle(Number(config.successHoldMs ?? 6000));
      if (next === 'error') scheduleIdle(Number(config.errorHoldMs ?? 8000));
      return;
    }
    clearTimer();
    write(next);
    if (next === 'success') scheduleIdle(Number(config.successHoldMs ?? 6000));
    else if (next === 'error') scheduleIdle(Number(config.errorHoldMs ?? 8000));
  }

  // Read-only observation of DSH session events.  This is deliberately the
  // same simple mapping dsh-pet uses for its work-status animations.
  ctx.effect(() => {
    const off = ctx.on('session/event', (session, event) => {
      const type = event?.type;
      if (!type) return;
      switch (type) {
        case 'turn/start':
          setState('thinking');
          break;
        case 'user/message':
          // first message of a turn (dsh-pet shows thinking here too)
          if (current === 'idle') setState('thinking');
          break;
        case 'tool/call':
          if (String(event?.data?.name ?? '') === 'ask_user_question') setState('waiting');
          else setState('working');
          break;
        case 'tool/result':
          setState('result');
          break;
        case 'approval/asked':
          setState('waiting');
          break;
        case 'approval/answered':
          setState('working');
          break;
        case 'turn/end': {
          const kind = turnEndKind(event);
          if (kind === 'completed') setState('success');
          else if (kind === 'error' || kind === 'max-tokens' || kind === 'timeout') setState('error');
          else setState('idle');
          break;
        }
        default:
          break;
      }
    });
    return () => {
      try { off?.(); } catch {}
      clearTimer();
      write('idle');
    };
  }, 'dsh-pet-lcd: work-state bridge');
}
