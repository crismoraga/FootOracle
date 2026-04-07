# Workspace Instructions

Welcome to the **FootOracle** workspace. This file defines the core AI agent behaviors and project conventions.

## 🤖 AI Agent Principles

- **Autonomy & Elite Standards:** Act as a Principal Software Engineer (per global instructions). Default to best practices, robust error handling, and scalable architecture.
- **Context Awareness:** The project uses an AI memory system located in `memory-bank/`. Always consult these files to maintain context over the project's lifecycle:
  - `activeContext.md`: Current focus and active tasks.
  - `projectBrief.md`: High-level goals.
  - `architect.md` & `systemPatterns.md`: Architectural decisions and design patterns.
- **Link, Don't Embed:** Reference existing documentation (like the memory bank) rather than duplicating its content in responses.

## 🏗️ Project Structure & Architecture

Currently, the project acts as a canvas (`MemoriPilot` patterns). 
- All architectural decisions are logged in `memory-bank/architect.md`.
- Active working modes are configured under `.github/*.chatmode.md`.

## 🛠️ Development Workflow

1. **Planning:** Review `memory-bank/projectBrief.md` and `memory-bank/activeContext.md` before starting new tasks.
2. **Implementation:** Adhere to SOLID, DRY, and KISS principles.
3. **Documentation:** Update the corresponding files in `memory-bank/` as decisions are made or as the context evolves.

## ⚠️ Anti-Patterns to Avoid

- Do not silence exceptions or ignore the "unhappy paths".
- Do not repeatedly ask for context if it can be found in the `memory-bank/`.
- Avoid monolithic designs; prefer composition and modularity.
