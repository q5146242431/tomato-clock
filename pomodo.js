#!/usr/bin/env node
/**
 * 🍅 番茄时钟 - Node.js 终端版
 *
 * 简洁的番茄工作法计时器，纯 Node.js 无外部依赖。
 *
 * 用法: node pomodo.js
 * 按键: Space = 开始/暂停  r = 重置  n = 跳过  q = 退出
 */

const readline = require('readline');

// ============================================================
//  配置常量
// ============================================================

/** 专注时长（秒） */
const FOCUS_SEC = 25 * 60;
/** 短休息时长（秒） */
const SHORT_BREAK_SEC = 5 * 60;
/** 长休息时长（秒） */
const LONG_BREAK_SEC = 15 * 60;
/** 连续完成几个专注后进入长休息 */
const CYCLE_LIMIT = 4;

// ============================================================
//  ANSI 转义码
// ============================================================

const ANSI = {
  reset: '\x1b[0m',
  bold: '\x1b[1m',
  dim: '\x1b[2m',
  red: '\x1b[38;2;230;57;70m',
  green: '\x1b[38;2;46;196;182m',
  blue: '\x1b[38;2;69;123;157m',
  yellow: '\x1b[38;2;255;200;50m',
  white: '\x1b[38;2;224;224;224m',
  home: '\x1b[H',       // 光标移至左上角 (1,1)
  hide: '\x1b[?25l',    // 隐藏光标
  show: '\x1b[?25h',    // 显示光标
  clearScr: '\x1b[2J',  // 清屏
};

// ============================================================
//  模式定义
// ============================================================

const MODE = {
  WORK: Symbol('work'),
  SHORT_BREAK: Symbol('shortBreak'),
  LONG_BREAK: Symbol('longBreak'),
};

const MODE_META = {
  [MODE.WORK]:       { label: '专注时间', color: ANSI.red },
  [MODE.SHORT_BREAK]: { label: '短休息',  color: ANSI.green },
  [MODE.LONG_BREAK]:  { label: '长休息',  color: ANSI.blue },
};

const MODE_SECS = {
  [MODE.WORK]: FOCUS_SEC,
  [MODE.SHORT_BREAK]: SHORT_BREAK_SEC,
  [MODE.LONG_BREAK]: LONG_BREAK_SEC,
};

// ============================================================
//  全局状态
// ============================================================

let mode = MODE.WORK;         // 当前模式
let remaining = FOCUS_SEC;    // 当前阶段剩余秒数
let total = FOCUS_SEC;        // 当前阶段总秒数（用于计算进度）
let running = false;          // 是否正在倒计时
let paused = false;           // 是否已暂停
let cycle = 0;                // 已完成专注数（距上次长休息）
let sessions = 0;             // 今日完成番茄总数
let lastTick = 0;             // 上次 tick 的时间戳
let timerId = null;           // setInterval 句柄

// ============================================================
//  工具函数
// ============================================================

/**
 * 将秒数格式化为 MM:SS。
 * @param {number} s 秒数
 * @returns {string} 格式化后的时间字符串
 */
function fmt(s) {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
}

function progressBar(r, w = 22) {
  const n = Math.floor(r * w);
  return '█'.repeat(n) + '░'.repeat(w - n);
}

// ============================================================
//  计时器逻辑
// ============================================================

/** 重置当前阶段：停止计时，回到完整时长。 */
function reset() {
  running = false;
  paused = false;
  total = MODE_SECS[mode];
  remaining = total;
}

/**
 * 当前阶段完成，自动切换到下一阶段。
 *
 * 规则：
 *   专注完成 → session+1, cycle+1
 *     cycle 达到 CYCLE_LIMIT → 长休息, cycle 归零
 *     否则 → 短休息
 *   休息完成 → 回到专注
 */
function advance() {
  running = false;
  paused = false;
  process.stdout.write('\x07');

  if (mode === MODE.WORK) {
    sessions++;
    cycle++;
    if (cycle >= CYCLE_LIMIT) {
      mode = MODE.LONG_BREAK;
      cycle = 0;
    } else {
      mode = MODE.SHORT_BREAK;
    }
  } else {
    mode = MODE.WORK;
  }

  total = MODE_SECS[mode];
  remaining = total;
}

/**
 * 计时器 tick：计算经过时间，更新剩余秒数。
 * 到达 0 时自动 advance。
 */
function tick() {
  if (!running) return;

  const now = Date.now();
  remaining = Math.max(0, remaining - (now - lastTick) / 1000);
  lastTick = now;

  if (remaining <= 0) {
    stopTimer();
    advance();
  }

  draw();
}

/** 停止计时器。 */
function stopTimer() {
  if (timerId) {
    clearInterval(timerId);
    timerId = null;
  }
}

/** 启动/恢复计时器。 */
function startTimer() {
  stopTimer();
  lastTick = Date.now();
  timerId = setInterval(tick, 200);
}

// ============================================================
//  UI 渲染
// ============================================================

/**
 * 构建当前状态的完整画面。
 * 使用 ANSI 转义码控制颜色和光标位置。
 *
 * 布局：
 *   🍅 番茄时钟          ← 标题
 *     专注时间            ← 当前模式（带颜色）
 *       15:23            ← 倒计时（大号）
 *     ████░░░░ 36%       ← 进度条 + 百分比
 *   [Space]...controls   ← 操作提示
 *   今日完成 3 个番茄     ← 统计
 *   ● ● ● ○             ← 圆点指示器
 */
function render() {
  const meta = MODE_META[mode];
  const ratio = total > 0 ? 1 - remaining / total : 0;
  const pct = Math.round(ratio * 100);

  let timerStyle = `${ANSI.bold}${ANSI.white}`;
  if (running) timerStyle = `${ANSI.bold}${meta.color}`;
  else if (paused) timerStyle = `${ANSI.dim}${ANSI.white}`;

  // ● 已完成 ◉ 当前专注 ○ 未开始
  const dots = Array.from({ length: CYCLE_LIMIT }, (_, i) => {
    if (i < cycle) return `${ANSI.red}●${ANSI.reset}`;
    if (i === cycle && mode === MODE.WORK) return `${ANSI.yellow}◉${ANSI.reset}`;
    return `${ANSI.dim}○${ANSI.reset}`;
  }).join('  ');

  // ANSI.home 将光标移回 (1,1)，覆盖上一帧实现原地刷新
  return (
    `${ANSI.home}` +
    `\n` +
    `  ${ANSI.bold}🍅  番 茄 时 钟${ANSI.reset}\n` +
    `\n` +
    `    ${ANSI.bold}${meta.color}${meta.label}${ANSI.reset}\n` +
    `\n` +
    `      ${timerStyle}${ANSI.bold}${fmt(remaining)}${ANSI.reset}\n` +
    `\n` +
    `    ${progressBar(ratio)}  ${pct}%\n` +
    `\n` +
    `  ${ANSI.dim}[Space] 开始/暂停    [r] 重置    [n] 跳过    [q] 退出${ANSI.reset}\n` +
    `\n` +
    `  ${ANSI.dim}今日完成 ${sessions} 个番茄${ANSI.reset}\n` +
    `  ${dots}\n`
  );
}

/** 将当前画面写入终端。 */
function draw() {
  process.stdout.write(render());
}

// ============================================================
//  键盘输入
// ============================================================

/**
 * 使用 readline.emitKeypressEvents + raw mode 进行
 * 非阻塞键盘事件监听。每个按键触发回调，无需轮询。
 */
function setupKeys() {
  readline.emitKeypressEvents(process.stdin);
  if (process.stdin.isTTY) process.stdin.setRawMode(true);

  process.stdin.on('keypress', (_, key) => {
    if (!key) return;

    switch (key.name) {
      case 'space':
        if (!running && !paused) {
          running = true;
          startTimer();
        } else if (running) {
          running = false;
          paused = true;
          stopTimer();
        } else if (paused) {
          running = true;
          paused = false;
          startTimer();
        }
        break;

      case 'r':
        stopTimer();
        reset();
        break;

      case 'n':
        stopTimer();
        advance();
        break;

      case 'q':
        cleanup();
        process.exit(0);
    }

    draw();
  });
}

// ============================================================
//  启动 / 清理
// ============================================================

/** 退出时恢复终端设置。 */
function cleanup() {
  stopTimer();
  process.stdout.write(ANSI.show);
  if (process.stdin.isTTY) process.stdin.setRawMode(false);
  process.stdin.removeAllListeners('keypress');
  process.stdin.pause();
  console.log(`${ANSI.dim}🍅 番茄时钟已退出${ANSI.reset}`);
}

function main() {
  reset();
  process.stdout.write(ANSI.hide + ANSI.clearScr + ANSI.home);
  draw();
  setupKeys();
  process.on('SIGINT', () => { cleanup(); process.exit(0); });
}

main();
