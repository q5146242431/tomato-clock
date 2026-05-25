"""
🍅 番茄时钟 - 终端版
一个简洁的番茄工作法计时器，在终端中运行。
"""

import time       # 用于计时（time.monotonic() 高精度单调时钟）
import msvcrt     # Windows 内置模块，用于非阻塞键盘输入检测
from enum import Enum  # 枚举类型，表示不同状态

from rich.live import Live      # 实时刷新终端显示
from rich.panel import Panel    # 带边框的面板容器
from rich.text import Text      # 带样式的文本
from rich.console import Console, Group  # 控制台输出和文本分组
from rich.align import Align    # 文本对齐（居中）


# ====== 配置常量 ======
# 所有时长都以「秒」为单位，方便计时器直接计算

FOCUS_SEC = 25 * 60      # 专注时长：25 分钟 = 1500 秒
SHORT_BREAK_SEC = 5 * 60 # 短休息时长：5 分钟 = 300 秒
LONG_BREAK_SEC = 15 * 60 # 长休息时长：15 分钟 = 900 秒
CYCLE_LIMIT = 4          # 连续完成 4 个专注后，进入一次长休息


class Mode(Enum):
    """番茄时钟的三种工作模式"""
    WORK = 1         # 专注模式
    SHORT_BREAK = 2  # 短休息模式
    LONG_BREAK = 3   # 长休息模式


# 每种模式对应的：显示名称、计时器文本样式、面板边框颜色
MODE_META = {
    Mode.WORK: ("专注时间", "bold #e63946", "red"),
    Mode.SHORT_BREAK: ("短休息", "bold #2ec4b6", "green"),
    Mode.LONG_BREAK: ("长休息", "bold #457b9d", "blue"),
}

# 每种模式对应的总时长（秒）
MODE_SECS = {
    Mode.WORK: FOCUS_SEC,
    Mode.SHORT_BREAK: SHORT_BREAK_SEC,
    Mode.LONG_BREAK: LONG_BREAK_SEC,
}


# ====== 全局状态 ======
# 所有状态用全局变量管理，在函数中用 global 关键字修改

mode = Mode.WORK          # 当前模式，初始为专注
remaining = FOCUS_SEC     # 当前阶段剩余秒数
total = FOCUS_SEC         # 当前阶段总秒数（用于计算进度百分比）
running = False           # 计时器是否正在运行
paused = False            # 计时器是否已暂停
cycle = 0                 # 已完成专注数（距上次长休息之后）
                          # 每完成一个专注 +1，到 CYCLE_LIMIT 时归零并进入长休息
sessions = 0              # 今日完成的番茄总数（仅统计专注）
last_tick = 0.0           # 上次 tick 的时间戳，用 time.monotonic() 取值

console = Console()       # rich 控制台对象，用于最终的退出提示


# ====== 计时器核心函数 ======

def reset():
    """重置当前阶段：把剩余时间设回完整时长，停止计时。"""
    global remaining, total, running, paused
    running = False
    paused = False
    total = MODE_SECS[mode]   # 根据当前模式拿总时长
    remaining = total          # 剩余时间 = 总时长


def auto_advance():
    """
    当前阶段结束时自动切换到下一阶段。

    切换规则（标准番茄工作法）：
      - 专注完成 → sessions +1，cycle +1
        - 如果 cycle 达到 CYCLE_LIMIT（4），进入长休息，cycle 归零
        - 否则进入短休息
      - 休息完成（不论短/长）→ 回到专注
    """
    global mode, cycle, sessions, running, paused
    running = False
    paused = False
    print("\a", end="", flush=True)  # 输出 ASCII 响铃字符，终端会发出"嘀"声

    if mode == Mode.WORK:
        # 专注结束：统计加一，判断下一个是短休息还是长休息
        sessions += 1
        cycle += 1
        if cycle >= CYCLE_LIMIT:
            mode = Mode.LONG_BREAK   # 已完成足够专注，进长休息
            cycle = 0                # 重置 cycle，开始下一轮计数
        else:
            mode = Mode.SHORT_BREAK  # 进短休息
    else:
        # 休息结束：回到专注
        mode = Mode.WORK

    # 更新为新模式的时长
    total = MODE_SECS[mode]
    remaining = total


def format_time(secs):
    """
    将秒数格式化为 MM:SS 格式。
    例如：1500 → "25:00"，67 → "01:07"
    """
    m = int(secs // 60)
    s = int(secs % 60)
    return f"{m:02d}:{s:02d}"


def progress_bar(ratio, width=22):
    """
    绘制一个纯文本的进度条。

    参数：
      ratio: 进度比例，0.0 ~ 1.0
      width: 进度条占用的字符宽度
    返回：
      例如 "████████░░░░░░░░░░░░░░"（已完成 40%）
      █ = 已完成部分，░ = 未完成部分
    """
    n = int(ratio * width)
    return "█" * n + "░" * (width - n)


# ====== 键盘输入处理 ======

def handle_key(k: str) -> bool:
    """
    处理用户按键。返回 False 表示请求退出。

    按键映射：
      Space → 开始 / 暂停 / 继续（三态切换）
      r     → 重置当前阶段
      n     → 跳过当前阶段，进入下一阶段
      q     → 退出程序
    """
    global running, paused, last_tick

    if k == ' ':
        # 空格键是"开始/暂停/继续"三态切换：
        # 空闲 → 开始运行，记录开始时间
        # 运行中 → 暂停
        # 暂停中 → 继续运行，更新时间戳防止跳秒
        if not running and not paused:
            running = True
            paused = False
            last_tick = time.monotonic()  # 初始化 tick 基准时间
        elif running:
            running = False
            paused = True
        elif paused:
            running = True
            paused = False
            last_tick = time.monotonic()  # 恢复时重新校准，避免把暂停时间算进去
    elif k == 'r':
        reset()
    elif k == 'n':
        auto_advance()
    elif k == 'q':
        return False
    return True


# ====== UI 渲染 ======

def render():
    """
    构建并返回当前状态的 UI 面板。

    每次调用都创建一个全新的 Panel 对象，
    Live 引擎会用新 Panel 替换上一帧的显示。

    面板内容从上到下：
      1. 模式名称（专注时间 / 短休息 / 长休息）
      2. 倒计时 MM:SS
      3. 进度条 + 百分比
      4. 操作提示（按键说明）
      5. 今日完成统计 + 圆点进度指示器
    """
    label, timer_style, border_color = MODE_META[mode]
    ratio = 1 - remaining / total if total > 0 else 0  # 0.0 ~ 1.0

    # 计时器颜色随状态变化：
    #   运行中 → 使用模式色（红/青/蓝）
    #   已暂停 → 灰色
    #   空闲   → 白色
    display_style = "bold white"
    if running:
        display_style = timer_style      # 模式色，例："bold #e63946"
    elif paused:
        display_style = "dim white"      # 灰色调

    # 构建圆点进度指示器（4 个圆点对应 CYCLE_LIMIT）
    #   ● = 已完成的专注（红色）
    #   ◉ = 当前的专注（黄色闪烁感）
    #   ○ = 尚未进行的专注（灰色）
    dots = []
    for i in range(CYCLE_LIMIT):
        if i < cycle:
            dots.append("[red]●[/red]")           # 已完成的
        elif i == cycle and mode == Mode.WORK:
            dots.append("[yellow]◉[/yellow]")     # 正在进行中的专注
        else:
            dots.append("[dim]○[/dim]")           # 未来的
    dots_line = "  ".join(dots)

    # 用 Group 把多个元素纵向堆叠，传入 Panel
    # Align.center() 使每个元素居中显示
    # Text() 单独使用相当于一个空行，用来增加间距
    content = Group(
        Align.center(Text()),                   # 顶部留白
        Align.center(Text(label, style=timer_style)),  # 模式名称
        Text(),                                 # 空行
        Align.center(Text(format_time(remaining),  # 倒计时
                          style=display_style + " bold",
                          no_wrap=True)),
        Text(),                                 # 空行
        Align.center(
            Text(f"  {progress_bar(ratio)}  {int(ratio * 100)}%",
                 no_wrap=True),
        ),
        Text(),                                 # 空行
        Align.center(
            Text("[Space] 开始/暂停  [r] 重置  [n] 跳过  [q] 退出",
                 style="dim"),
        ),
        Text(),                                 # 空行
        Align.center(Text(f"今日完成 {sessions} 个番茄", style="dim")),
        Align.center(Text(dots_line)),
    )

    title = Text(" 🍅 番茄时钟 ", style="bold")
    return Panel(content, title=title, border_style=border_color, padding=(1, 2))


# ====== 主循环 ======

def main():
    """
    程序入口。核心逻辑是一个事件循环：

    1. 用 time.monotonic() 计算真实经过的时间来更新倒计时
       这样做的好处是：即使渲染偶尔卡顿，计时也不会漂移
    2. 用 msvcrt.kbhit() 非阻塞检测键盘输入
       不会因为等待按键而阻塞计时更新
    3. 用 rich.live.Live 实现全屏实时刷新
       screen=True 使用终端"备用屏幕"，退出时自动恢复原内容

    循环频率：每秒 10 帧（refresh_per_second=10），
    同时每次循环 sleep(0.05s) 避免 CPU 空转。
    """
    global running, paused, remaining, last_tick

    reset()  # 初始化为专注模式，25:00
    try:
        # Live 上下文管理器：
        #   - 进入时切换到备用屏幕（全屏显示我们的 UI）
        #   - 退出时恢复原终端内容
        #   - refresh_per_second=10 表示每秒最多刷新 10 次
        with Live(render(), refresh_per_second=10, screen=True) as live:
            while True:
                # ---- 计时更新 ----
                # 只在 running 状态才更新时间
                # 用 time.monotonic() 两次调用的差值计算经过时间
                # 这比 time.sleep() 固定间隔更精确，不会累积误差
                if running:
                    now = time.monotonic()
                    elapsed = now - last_tick  # 距离上次 tick 过了多少秒
                    last_tick = now
                    remaining = max(0, remaining - elapsed)
                    if remaining <= 0:
                        auto_advance()  # 时间到，自动切换下一阶段

                # ---- 键盘处理 ----
                # msvcrt.kbhit() 检查是否有按键在缓冲区等待
                # 用 while 循环一次性处理完所有积压按键
                # 防止按键堆积导致响应延迟
                while msvcrt.kbhit():
                    ch = msvcrt.getch()  # 读取按键，返回 bytes
                    try:
                        k = ch.decode()  # 将 bytes 解码为 str
                    except UnicodeDecodeError:
                        continue         # 忽略功能键（方向键等）
                    if not handle_key(k):
                        return           # q 键退出

                # ---- 刷新 UI ----
                live.update(render())
                time.sleep(0.095)  # ~10fps, 与 Live refresh_per_second 对齐
    except KeyboardInterrupt:
        # Ctrl+C 也能退出，不报错
        pass
    finally:
        # 退出时恢复终端，打印一行提示
        console.print("[dim]🍅 番茄时钟已退出[/dim]")


if __name__ == "__main__":
    main()
