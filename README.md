# Travel Mate AI — Production-Ready Multi-Agent Travel Orchestrator

[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![Flutter](https://img.shields.io/badge/Flutter-3.24+-02569B.svg)](https://flutter.dev/)
[![Google Cloud Run](https://img.shields.io/badge/GCP-Cloud%20Run-4285F4.svg)](https://cloud.google.com/run)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-green.svg)](LICENSE)

**Travel Mate AI** is an end-to-end, production-grade agentic travel planning system built on a decoupled monorepo architecture (`backend` + `frontend-mobile`). It combines **LangGraph** state-machine routing with **CrewAI** specialized agents, strict **Pydantic v2** defensive validation, and **Vertex AI (Gemini)** deployed on **Google Cloud Run** with a companion **Flutter** cross-platform client.

---

## System Architecture

```text
┌─────────────────────────┐       HTTPS / SSE        ┌──────────────────────────────────────────┐
│     frontend-mobile     │ ───────────────────────► │          Google Cloud Run (API)          │
│  (Flutter / Dart App)   │ ◄─────────────────────── │       FastAPI + Pydantic v2 Guardrails   │
└───────────┬─────────────┘   Structured JSON &      └────────────────────┬─────────────────────┘
            │                 Real-time Agent Traces                      │
            │ (Optional Direct SDK)                                       ▼
            ▼                                        ┌──────────────────────────────────────────┐
┌─────────────────────────┐                          │       Multi-Agent Orchestration Layer    │
│  Vertex AI for Firebase │                          │    LangGraph State Machine + CrewAI      │
└─────────────────────────┘                          └───┬──────────────────┬───────────────────┘
                                                         │                  │
                                    ┌────────────────────┘                  └────────────────────┐
                                    ▼                                                            ▼
                      ┌───────────────────────────┐                                ┌───────────────────────────┐
                      │   Vertex AI / Gemini API  │                                │  Resilient Tooling Layer  │
                      │    (Gemini 1.5 Flash)     │                                │ Open-Meteo & Tavily Search│
                      └───────────────────────────┘                                │  (Tenacity Retry/Fallback)│
                                                                                   └───────────────────────────┘
```

## Core Engineering Capabilities

- **Hybrid Multi-Agent Orchestration (LangGraph + CrewAI):** Uses LangGraph for deterministic state transitions, validation loops, and error recovery, delegating domain tasks (Destination Research, Budget Optimisation, Logistics Planning) to specialized CrewAI agents.

- **Defensive Input & Output Guardrails:** Enforces Pydantic v2 schemas at API boundaries to sanitize historical travel dates, currency/budget mismatches, and prompt injection attempts before invoking LLM tokens, returning deterministic JSON decision matrices.

- **Resilient External Tool Invocation:** Integrates live weather forecasts (Open-Meteo) and real-time web search (Tavily API) wrapped in exponential backoff, circuit-breaking, and fallback logic to prevent third-party rate limits from crashing agent execution.

- **Real-Time Mobile UX (`frontend-mobile`):** Cross-platform Flutter client featuring Server-Sent Events (SSE) to stream intermediate agent reasoning steps alongside structured itinerary cards and cost breakdowns.

- **Low-Cost, Scale-to-Zero Cloud Footprint:** Engineered for Google Cloud Run (`min-instances=0`) and Vertex AI Gemini Flash to keep idle infrastructure costs at **$0/month** while supporting burst traffic.


## Repository Structure

```
travel-mate-ai/
├── .devcontainer/          # VS Code Dev Container configuration for reproducible local setups
├── .github/workflows/      # SHA-pinned CI/CD pipelines (linting, pytest, Flutter analyze, Cloud Run)
├── backend/                # FastAPI, LangGraph, CrewAI, Pydantic schemas, and tool integrations
├── frontend-mobile/        # Flutter cross-platform application (Clean Architecture + BLoC)
├── docker-compose.yml      # Local multi-container orchestration
└── LICENSE                 # Apache License 2.0
```

## Local Development Setup

### Prerequisites

- Docker Desktop & VS Code (with Dev Containers extension)
- Google Cloud Project with Vertex AI API enabled (or a Gemini API key for local prototyping)
- Flutter SDK `3.24+` (for running `frontend-mobile` on emulator or physical device)

### 1. Environment Configuration

```bash
cp backend/.env.example backend/.env
# Configure GCP_PROJECT_ID, GCP_LOCATION, and TAVILY_API_KEY inside backend/.env
```

### 2. Run via Docker Compose

```bash
docker compose up --build
```

- **API Health Check:** `http://localhost:8000/health`
- **Interactive Swagger Docs:** `http://localhost:8000/docs`

### 3. Run Flutter Mobile Client

```bash
cd frontend-mobile
flutter pub get

# Option A: Android Emulator
flutter run --dart-define=API_BASE_URL=[http://10.0.2.2:8000](http://10.0.2.2:8000)

# Option B: Physical Android Device (via USB tunnel)
adb reverse tcp:8000 tcp:8000
flutter run

# Option C: Windows Desktop / Chrome Web
flutter run -d windows
```

## Engineering Roadmap & Observability

- [x] **Phase 1:** Monorepo foundation, DevContainers, and scale-to-zero Cloud Run Docker spec

- [ ] **Phase 2:** Defensive Pydantic v2 schemas & FastAPI streaming endpoints

- [ ] **Phase 3:** LangGraph state machine + CrewAI itinerary & budget optimizer agents

- [ ] **Phase 4:** `frontend-mobile` Flutter UI with live SSE agent trace rendering

- [ ] **Phase 5:** Automated evaluation harness (schema compliance & latency benchmarks) and GitHub Actions CI/CD

## License

Licensed under the *Apache License, Version 2.0*.
