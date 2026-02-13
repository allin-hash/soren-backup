# Soren Architecture

## Design Principles

### 1. Pragmatic, Not Perfect
Every design decision optimizes for a single-user local AI agent, not an enterprise system. We defend against LLM hallucination and accidental damage, not malicious attackers with shell access.

### 2. Modular by Concern
Each module owns one concern completely. No module reaches into another's internals.

### 3. Observable
Every operation is logged in both machine-readable (JSON) and human-readable formats. Trust metrics are visible. Decisions are traceable.

### 4. Growable
The architecture supports adding new tools, new trust policies, and new self-improvement strategies without modifying existing code.

## Module Dependency Graph
