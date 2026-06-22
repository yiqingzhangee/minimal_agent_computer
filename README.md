# 最小 Agent 计算机 (Minimal Agent Computer)

> **最小 Agent 计算机 = Model + Loop + Sandbox + Persistent Storage + Permission Boundary**

一个约 200 行 Python 的最小可运行 Agent 实现，验证了 Agent 计算机的五元组架构理论。

## 架构

```
┌──────────────────────────────────────────────┐
│            ⑤ Permission Boundary             │
│  ┌────────────────────────────────────────┐  │
│  │           ② Agent Loop                 │  │
│  │                                        │  │
│  │   ┌──────┐  ┌────────┐  ┌──────────┐  │  │
│  │   │  ①   │─▶│ Think  │─▶│ Perm     │  │  │
│  │   │Model │  │        │  │ Check    │  │  │
│  │   │(LLM) │◀─│ Act    │◀─│ ✓ Exec   │  │  │
│  │   │      │  │        │  │ ✗ Block  │  │  │
│  │   │      │  │Observe │  │ ? Confirm│  │  │
│  │   └──────┘  └────────┘  └────┬─────┘  │  │
│  └──────────────────────────────┼────────┘  │
│                                 ▼            │
│  ┌──────────────┐  ┌────────────────────┐   │
│  │④ Persistent  │  │③ Sandbox           │   │
│  │  Storage     │  │  (bash+filesystem) │   │
│  └──────────────┘  └────────────────────┘   │
└──────────────────────────────────────────────┘
```

## 五元组映射

| 经典计算机 | Agent 计算机 | 实现 |
|---|---|---|
| CPU | Model | OpenAI 兼容 API |
| 指令周期 | Agent Loop | `think → act → observe` 循环 |
| RAM + I/O | Sandbox | `subprocess` + `tempdir` |
| 磁盘 | Persistent Storage | `.agent/memory/` 目录 |
| Ring 0/Ring 3 | Permission Boundary | 白名单 + 确认闸门 |

## 快速开始

### 1. 安装依赖

```bash
pip install openai
```

### 2. 配置 API

```bash
# 使用 OpenAI
export OPENAI_API_KEY="sk-..."

# 或使用其他兼容 API（如 DeepSeek、Qwen 等）
export OPENAI_API_KEY="your-key"
export OPENAI_BASE_URL="https://api.deepseek.com/v1"
export AGENT_MODEL="deepseek-chat"
```

### 3. 运行

```bash
# 基础使用
python agent.py "列出当前目录并创建一个 hello.py"

# 编程任务
python agent.py "用 Python 实现快速排序算法并写单测"

# 数据处理
python agent.py "创建一个 CSV 文件并用 Python 分析其中的数据"
```

## 配置

### 环境变量

| 变量 | 说明 | 默认值 |
|---|---|---|
| `OPENAI_API_KEY` | API 密钥（必需） | - |
| `OPENAI_BASE_URL` | API 地址 | `https://api.openai.com/v1` |
| `AGENT_MODEL` | 模型名 | `gpt-4o` |
| `AGENT_MAX_STEPS` | 最大执行步数 | `50` |

### 权限配置

编辑 `.agent/permissions.yaml` 自定义权限策略：

- **block**：绝对禁止的操作（如 `rm -rf /`）
- **confirm**：需要人工确认的操作（如 `git push`）
- **allow**：默认允许的操作

## 设计哲学

1. **完备性**：五个元素覆盖 Agent 所有本质特征——推理、行动、记忆、安全
2. **最小性**：去掉任何一个，系统就不再是完整的 Agent 计算机
3. **可扩展**：每个组件都有从 Level 0 到 Level N 的升级路径

## License

MIT
