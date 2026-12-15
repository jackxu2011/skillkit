# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

## Claude Code 专属的 skill frontmatter 字段

规范字段（含 `allowed-tools` / `metadata`）见 [AGENTS.md 的 frontmatter 的规范字段](AGENTS.md#frontmatter-的规范字段)。只有下面两个是 Claude Code 独有，随仓库分发到别的智能体时会被忽略：

- `model` —— 覆盖默认模型（如 `model: sonnet`），只给对成本/速度敏感的 skill 用
- `argument-hint` —— 斜杠命令的参数提示，仅在 skill 支持 `$ARGUMENTS` 时写
