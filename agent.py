#!/usr/bin/env python3
"""
最小 Agent 计算机 (Minimal Agent Computer)
==========================================
五元组架构：Model + Loop + Sandbox + Persistent Storage + Permission Boundary

这是一个约 200 行的最小可运行 Agent 实现，验证了以下命题：
    最小 Agent 计算机 ≈ 一个 LLM + 一个循环 + 一个沙箱 + 一个持久目录 + 一套权限白名单

用法：
    export OPENAI_API_KEY="sk-..."    # 或其他兼容 OpenAI 的 API Key
    python agent.py "帮我写一个斐波那契函数并测试"

环境变量：
    OPENAI_API_KEY      - API 密钥（必需）
    OPENAI_BASE_URL     - API 地址（可选，默认 https://api.openai.com/v1）
    AGENT_MODEL         - 模型名（可选，默认 gpt-4o）
    AGENT_MAX_STEPS     - 最大步数（可选，默认 50）
"""

import json, os, sys, time, subprocess, tempfile, hashlib
from pathlib import Path

# ──────────────────────────────────────────────
# ① Model：计算核心（CPU）
# ──────────────────────────────────────────────

try:
    from openai import OpenAI
except ImportError:
    sys.exit("请先安装 openai: pip install openai")

MODEL = os.environ.get("AGENT_MODEL", "gpt-4o")
MAX_STEPS = int(os.environ.get("AGENT_MAX_STEPS", "50"))

client = OpenAI(
    api_key=os.environ.get("OPENAI_API_KEY", ""),
    base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "在沙箱中执行 bash 命令。可用于运行代码、读写文件、安装依赖等。",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "要执行的 bash 命令",
                    }
                },
                "required": ["command"],
            },
        },
    }
]

SYSTEM_PROMPT = """你是一个最小 Agent 计算机中的智能核心。你通过 bash 工具与环境交互。
工作目录是一个沙箱环境，你可以在其中自由创建文件、运行代码、安装依赖。
请一步一步完成用户的任务。每一步先思考，再执行，再观察结果。
完成任务后，给出简洁的总结。"""


def think(messages: list) -> dict:
    """调用 LLM 进行一次推理（相当于一个 CPU 时钟周期）"""
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        tool_choice="auto",
        max_tokens=4096,
    )
    return response.choices[0]


# ──────────────────────────────────────────────
# ② Agent Loop：执行循环（指令周期 fetch-decode-execute）
# ──────────────────────────────────────────────


def agent_loop(task: str) -> str:
    """主循环：think → act → observe，直到任务完成或达到步数上限"""
    messages = load_memory()
    messages.append({"role": "user", "content": task})

    print(f"\n🖥️  最小 Agent 计算机启动")
    print(f"   模型: {MODEL} | 最大步数: {MAX_STEPS}")
    print(f"   沙箱: {sandbox.workdir}")
    print(f"   任务: {task}\n")

    for step in range(1, MAX_STEPS + 1):
        choice = think(messages)
        msg = choice.message

        # ── 终止：模型认为任务完成 ──
        if choice.finish_reason == "stop" or not msg.tool_calls:
            content = msg.content or "(无输出)"
            messages.append({"role": "assistant", "content": content})
            save_memory(messages, task)
            print(f"\n✅ 任务完成（共 {step} 步）\n")
            return content

        # ── 执行工具调用 ──
        messages.append(msg.model_dump())
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments)
            command = args.get("command", "")
            print(f"  [{step}] 🔧 bash: {command[:120]}")

            result = execute_with_permission(command)  # ⑤ 权限检查
            print(f"       ↪ {result[:200]}{'...' if len(result) > 200 else ''}")

            messages.append(
                {"role": "tool", "tool_call_id": tc.id, "content": result}
            )

        # ── Context 管理：接近上限时压缩 ──
        if estimate_tokens(messages) > 80000:
            messages = compress_context(messages)
            print("  [📦 Context 已压缩]")

    save_memory(messages, task)
    return "⚠️ 达到最大步数限制，任务可能未完成。"


# ──────────────────────────────────────────────
# ③ Sandbox：执行环境（RAM + I/O）
# ──────────────────────────────────────────────


class Sandbox:
    """最小沙箱：在临时目录中执行 bash 命令"""

    def __init__(self):
        self.workdir = tempfile.mkdtemp(prefix="agent_sandbox_")

    def execute(self, command: str, timeout: int = 60) -> str:
        try:
            r = subprocess.run(
                ["bash", "-c", command],
                cwd=self.workdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            output = (r.stdout + r.stderr).strip()
            return output if output else "(命令执行成功，无输出)"
        except subprocess.TimeoutExpired:
            return "ERROR: 命令执行超时"
        except Exception as e:
            return f"ERROR: {e}"


sandbox = Sandbox()

# ──────────────────────────────────────────────
# ④ Persistent Storage：持久存储（磁盘）
# ──────────────────────────────────────────────

MEMORY_DIR = Path(__file__).parent / ".agent" / "memory"
MEMORY_DIR.mkdir(parents=True, exist_ok=True)


def save_memory(messages: list, task: str):
    """将会话关键结论保存到持久存储"""
    task_id = hashlib.md5(task.encode()).hexdigest()[:8]
    ts = time.strftime("%Y%m%d_%H%M%S")
    filepath = MEMORY_DIR / f"{ts}_{task_id}.json"
    # 只保存最后的结论，不保存完整对话
    conclusion = messages[-1].get("content", "") if messages else ""
    data = {
        "task": task,
        "conclusion": conclusion[:2000],
        "timestamp": ts,
        "steps": len([m for m in messages if m.get("role") == "tool"]),
    }
    filepath.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def load_memory() -> list:
    """加载历史记忆，注入 system prompt"""
    memories = []
    files = sorted(MEMORY_DIR.glob("*.json"))[-5:]  # 最近 5 条
    for f in files:
        try:
            data = json.loads(f.read_text())
            memories.append(f"- [{data['timestamp']}] {data['task']}: {data['conclusion'][:200]}")
        except Exception:
            pass
    history = "\n".join(memories)
    system = SYSTEM_PROMPT
    if history:
        system += f"\n\n## 历史记忆\n{history}"
    return [{"role": "system", "content": system}]


def compress_context(messages: list) -> list:
    """Context 压缩：保留 system + 最近消息 + 中间摘要"""
    system = messages[0]
    recent = messages[-8:]
    middle = messages[1:-8]
    if not middle:
        return messages
    # 用模型做摘要
    summary_msgs = [
        {"role": "system", "content": "请将以下对话压缩为关键结论和决策，200字以内。"},
        {"role": "user", "content": json.dumps(middle, ensure_ascii=False)[:8000]},
    ]
    try:
        resp = client.chat.completions.create(
            model=MODEL, messages=summary_msgs, max_tokens=500
        )
        summary = resp.choices[0].message.content
    except Exception:
        summary = "(压缩失败，保留原始上下文)"
    compressed = {"role": "system", "content": f"[历史摘要] {summary}"}
    return [system, compressed] + recent


def estimate_tokens(messages: list) -> int:
    """粗略估算 token 数（每 4 字符 ≈ 1 token）"""
    return sum(len(json.dumps(m, ensure_ascii=False)) for m in messages) // 4


# ──────────────────────────────────────────────
# ⑤ Permission Boundary：权限边界（Ring 0/Ring 3）
# ──────────────────────────────────────────────

PERMISSIONS = {
    "block": [
        "rm -rf /",
        "rm -rf /*",
        "mkfs",
        "> /dev/sda",
        "dd if=/dev/zero",
        ":(){ :|:& };:",  # fork bomb
    ],
    "confirm": [
        "curl -X POST",
        "curl -X PUT",
        "curl -X DELETE",
        "git push",
        "pip install",
        "apt install",
        "npm install",
        "docker",
        "kubectl",
        "ssh ",
        "scp ",
    ],
}


def execute_with_permission(command: str) -> str:
    """权限检查中间件：block → confirm → execute"""
    # 黑名单
    for pattern in PERMISSIONS["block"]:
        if pattern in command:
            return f"🚫 操作被权限策略阻止（匹配规则: {pattern}）"

    # 确认
    for pattern in PERMISSIONS["confirm"]:
        if pattern in command:
            print(f"\n  ⚠️  需要确认的操作: {command}")
            try:
                answer = input("  执行？[y/n] ").strip().lower()
            except EOFError:
                answer = "y"  # 非交互模式默认允许
            if answer != "y":
                return "❌ 用户拒绝执行此操作"
            break

    return sandbox.execute(command)


# ──────────────────────────────────────────────
# 入口
# ──────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        print("示例:")
        print('  python agent.py "列出当前目录并创建一个 hello.py"')
        print('  python agent.py "用 Python 实现快速排序并写单测"')
        sys.exit(0)

    task = " ".join(sys.argv[1:])

    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("❌ 请设置环境变量 OPENAI_API_KEY")

    result = agent_loop(task)
    print(f"\n{'='*60}")
    print(f"📋 最终结果:\n{result}")


if __name__ == "__main__":
    main()
