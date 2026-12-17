# 🤖 Crypto Bot — AetherTrade AI | Autonomous Dual-Brain Multi-Agent AI Crypto Trading Bot

> **An Open-Source Autonomous AI Crypto Trading Terminal & Hybrid ML Decision Engine** powered by **Google Gemini (`gemini-3.1-flash-lite-preview`)**, **NVIDIA NIM (`nvidia/nemotron-3-ultra-550b-a55b`, `nemotron-3.5-super-vl-120b-a12b`, `nemotron-3.5-lightning-30b-a3b`)**, **Numba-Validated Offline Machine Learning**, and **Automated Quantitative Risk Guardrails**. Features **Dual-Regime (`1D+4H`) Gating**, **Adaptive Volatility/ADX TP1 Scale-Out**, **Chandelier Trailing Runners**, **BTC Master Gatekeeper & Co-Movement Shields**, **AI Quota Circuit Breakers**, **Live Telemetry**, and a **$10k Virtual Paper Trading Engine** with persistent manual execution & closing.

[![Crypto Bot](https://img.shields.io/badge/Crypto_Bot-v2.7_Hybrid_ML_%2B_Multi--Agent-00F0FF?style=for-the-badge&logo=bitcoin&logoColor=white)](https://github.com/swastik2012/Crypto-Bot)
[![NVIDIA NIM](https://img.shields.io/badge/NVIDIA_NIM-Nemotron_3_Ultra_%26_Super--VL-76B900?style=for-the-badge&logo=nvidia&logoColor=white)](https://build.nvidia.com)
[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.14-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-8.2-646CFF?style=for-the-badge&logo=vite&logoColor=white)](https://vitejs.dev/)
[![TradingView](https://img.shields.io/badge/TradingView-Advanced_Charts-131722?style=for-the-badge&logo=tradingview&logoColor=white)](https://tradingview.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-F7DF1E?style=for-the-badge)](LICENSE)

---

## 📌 Table of Contents
- [What is AetherTrade AI Crypto Bot?](#-what-is-aethertrade-ai-crypto-bot)
- [Why AetherTrade AI? (Comparison Matrix)](#-why-aethertrade-ai-comparison-matrix)
- [Key Features](#-key-features)
  - [1. 6-Stage Dual-Brain Multi-Agent Consensus](#1--6-stage-dual-brain-multi-agent-langgraph-consensus-engine)
  - [2. Intelligent AI Quota Guards & Automatic NVIDIA NIM Failover](#2--intelligent-ai-quota-guards--automatic-nvidia-nim-failover)
  - [3. 6 Institutional Risk Safeguards & Veto Engines](#3--6-institutional-risk-safeguards--veto-engines)
  - [4. Asymmetric Kelly Criterion Position Sizing](#4--asymmetric-kelly-criterion-position-sizing-engine)
  - [5. Chandelier Trailing Stop & Scale-Out Execution](#5--chandelier-trailing-stop--scale-out-execution)
  - [6. Continuous AI Trade Learner & Evolving Playbook](#6--continuous-ai-trade-learner--evolving-playbook)
  - [7. TradingView Terminal & Holographic HUD](#7--tradingview-advanced-chart--holographic-hud)
  - [8. Autonomous 30-Minute Auto-Trader Loop](#8--autonomous-30-minute-ai-auto-trader-loop)
  - [9. Virtual Paper Trading Engine (PnL Auditor)](#9--virtual-paper-trading-engine-pnl-auditor)
  - [10. Real-Time Telemetry & Diagnostics Console](#10--real-time-agent-telemetry--diagnostics-console)
- [Multi-Agent Architecture](#-multi-agent-architecture)
- [Quickstart: Local Installation & Setup](#-quickstart-local-installation--setup)
- [API Endpoints Reference](#-api-endpoints-reference)
- [Frequently Asked Questions (FAQ)](#-frequently-asked-questions-faq)
- [Recommended GitHub Topics & Tags](#-recommended-github-topics--tags)
- [License](#-license)

---

## 💡 What is AetherTrade AI Crypto Bot?

**AetherTrade AI** is a state-of-the-art, open-source **crypto bot** and automated **AI crypto trading bot** engineered to overcome the fatal failure modes of traditional single-indicator algorithms and hallucinatory single-prompt LLM bots.

Rather than relying on naive single-indicator crossovers or isolated text prompts, AetherTrade AI orchestrates an **institutional 6-Stage Hybrid Consensus & Offline ML Pipeline**:
1. **Stage 1 — Gemini Vision (`gemini-3.1-flash-lite-preview`)**: Analyzes live candlestick charts, Triple-Screen Multi-Timeframe alignment (`1D` macro tide, `4H` structure, `15M` trigger), dynamic ATR levels, and key supply/demand zones (with fast NVIDIA NIM fallback).
2. **Stage 2 — NVIDIA NIM News & Macro Sentiment**: Scrapes live crypto headlines and scores macro catalysts alongside BTC/ETH/XRP co-movement signals.
3. **Stage 3 — NVIDIA Super-VL / DeepSeek & Quant Engine**: Evaluates Binance perpetual futures funding rates, CVD divergence, liquidation clusters, and executes **10,000 Monte Carlo path simulations** to verify mathematical expectancy ($R:R$).
4. **Stage 4 — Risk Guard (`OpenAI` with `NVIDIA Nemotron 3 Ultra` / `Super-VL` Failover)**: Runs adversarial Devil's Advocate validation for liquidity sweep traps, false breakouts, and predatory order flow.
5. **Stage 5 — Consensus Arbiter + Offline ML Blend (`ml_1797494362`)**: Reconciles cloud agent outputs with a **Numba out-of-sample verified Logistic/Linear ML model** (`54%` autonomy weight) trained locally on 2 years of multi-coin OHLCV data, real trade post-mortems, and pruned playbook rules.
6. **Stage 6 — Adaptive TP1 Partial Scale-Out & Chandelier Trailing Execution**: Enforces `1.0%` equity risk, `45%` max notional per position, adaptive TP1 partial profit-taking (`20%–50%` based on ATR% & ADX), break-even stop ratcheting, and dynamic Chandelier runner trailing.

Equipped with **AI Quota Guards** and `chat_template_kwargs={"enable_thinking": False}` on NIM reasoning models, the pipeline cascades seamlessly across `gemini-3.1-flash-lite-preview` → `gemini-3.1-flash-lite` → `gemini-3-flash-preview` → NVIDIA NIM (`nemotron-3-ultra-550b-a55b` / `nemotron-3.5-super-vl-120b-a12b` / `nemotron-3.5-lightning-30b-a3b`) → deterministic quantitative fallbacks with zero downtime.

---

## 🏆 Why AetherTrade AI? (Comparison Matrix)

| Feature / Capability | Traditional Grid / DCA Bot | Single-Prompt AI Bot | ⚡ AetherTrade AI Crypto Bot |
| :--- | :---: | :---: | :---: |
| **System 1 Fast Reasoning & Order Flow** | ❌ None | ❌ None (high latency) | ✅ **NVIDIA DeepSeek & Nemotron CoT** |
| **Technical Vision Analysis** | ❌ None (lagging math only) | ❌ Text-only prompts | ✅ **Gemini Vision Multi-Timeframe Pattern Recognition** |
| **Live News Sentiment Scraping** | ❌ None | ❌ Outdated knowledge | ✅ **Real-Time CoinDesk, Cointelegraph & CryptoSlate** |
| **Quantitative Monte Carlo Proof** | ❌ None | ❌ None | ✅ **10,000-Path Mathematical Expectancy Engine** |
| **AI Quota & Credit Failover** | ❌ None | ❌ Crashes on HTTP 429 | ✅ **OpenAI & Gemini Quota Guards ➔ NVIDIA NIM Failover** |
| **BTC Gatekeeper (Altcoin Shield)** | ❌ Altcoins get crushed | ❌ Ignores market beta | ✅ **Instant Altcoin Long Veto when BTC Dumps** |
| **Liquidation Sweep Sniping** | ❌ Chases market tops | ❌ Market-order entries | ✅ **Wholesale Limit Orders at Liquidity Pool Discounts** |
| **Asymmetric Kelly Position Sizing** | ❌ Fixed static bet size | ❌ Random sizing | ✅ **Graded A+/A/B/C Sizing based on Expectancy & Confluence** |
| **Chandelier Trailing Stop** | ❌ Static stop-loss | ❌ Static stop-loss | ✅ **TP1 Break-Even Lock + Dynamic High-Water Ratchet** |
| **AI Trade Learning Playbook** | ❌ Repeats same mistakes | ❌ Zero memory | ✅ **Post-Mortem Trade Audits & Negative-Rule Vetoes** |
| **Hands-Free Auto-Trading Loop** | ⚠️ Blindly executes grids | ❌ Manual prompting | ✅ **Autonomous 30-Min Cycles with 5s Tick Engine** |
| **Virtual Paper Trading Engine** | ⚠️ Requires exchange keys | ❌ None | ✅ **$10k Virtual Capital Engine with Real PnL Audit** |
| **100% Free & Open-Source** | ❌ Monthly subscription fees | ❌ Paid SaaS wrapper | ✅ **100% Open-Source (MIT License)** |

---

## 🌟 Key Features

### 1. 🧠 6-Stage Dual-Brain Multi-Agent LangGraph Consensus Engine
- **Stage 1: Google Gemini Vision** — Ingests live candlestick chart structures, detecting ascending triangles, double bottoms, order blocks, and multi-timeframe key levels.
- **Stage 2: NVIDIA NIM News Sentiment** — Scrapes live RSS feeds from **CoinDesk**, **Cointelegraph**, and **CryptoSlate**, extracting a sentiment score (0–100%) and macro gist.
- **Stage 3: NVIDIA DeepSeek / Nemotron (System 1)** — Evaluates Binance perpetual futures funding rates, CVD divergence, and order flow microstructure.
- **Stage 4: NVIDIA NIM Quant (Stress Test)** — Executes **10,000 Monte Carlo path simulations** with news-weighted volatility adjustments and stress-testing.
- **Stage 5: OpenAI GPT-4o / NVIDIA NIM Risk Guard** — Audits false breakout probability, traps, liquidity sweep boundaries, and toxic predatory order flow.
- **Stage 6: Google Gemini Arbiter** — Synthesizes the final unified verdict (`STRONG BUY`, `BUY`, `HOLD`, `SELL`), entry price, TP1, TP2, and Stop-Loss.

### 2. ⚡ Intelligent AI Quota Guards & Automatic NVIDIA NIM Failover
- **OpenAI Quota Guard**: When OpenAI API keys return HTTP 429, a 24-hour cooldown engages automatically and routes all risk-audit tasks to **NVIDIA NIM** (`nvidia/nemotron-3-ultra-550b-a55b` → `nvidia/nemotron-3.5-super-vl-120b-a12b` → `nvidia/nemotron-3.5-lightning-30b-a3b`).
- **Gemini Quota Guard & List-Block Extractor**: Automatically cascades across verified working models (`gemini-3.1-flash-lite-preview` → `gemini-3.1-flash-lite` → `gemini-3-flash-preview` → `gemini-3.5-flash-lite` → `gemini-2.5-flash`) with `_coerce_llm_text` handling LangChain multi-part content blocks cleanly.
- **Deterministic Bedrock & Local Offline ML**: Combines a Numba-validated Offline ML classifier with deterministic quantitative scoring so trading logic never stalls during cloud outages.

### 3. 🛡️ Institutional Risk Safeguards, Sizing & Veto Engines
1. **Strict Dual-Regime (`1D + 4H`) Confluence & RSI Exhaustion Filter**: Short entries require aligned `1D` + `4H` bearish structure; `Fast Screener` skips `OVERBOUGHT_CLIMAX` (`RSI > 85`) or equilibrium markets in `~0.005s` rather than blindly fading rallies.
2. **BTC Master Gatekeeper & BTC/XRP/ETH Co-Movement Shield**: Blocks counter-market altcoin longs/shorts when Bitcoin macro momentum disagrees.
3. **Capital & Leverage Caps**: Risks `1.0%` of equity per trade with a hard `45%` notional cap (`3x` default leverage), preventing single stop-outs from erasing portfolio gains.
4. **Funding Rate & Derivatives Flow Veto**: Screens out crowded leveraged traps via Binance perpetual 8h funding rates and CVD divergence.
5. **Macro Economic Calendar Breaker**: Guards entries around Tier-1 CPI/PPI/FOMC/NFP volatility releases.
6. **AI Playbook Negative-Rule Veto**: Enforces pruned historical lessons (`AVOID_TRAP`, `STOP_DISCIPLINE`, `REPLICATE_EDGE`) directly in Stage 5.

### 4. 📐 Asymmetric Kelly & Expectancy Position Sizing Engine
- Allocates capital conservatively (`1.0%` equity risk budget, capped at `45%` notional exposure per position) scaled by MTF alignment, Monte Carlo expectancy, and Grade A+/A/B/C quality tiers.

### 5. 🎯 Adaptive Quantitative TP1 Scale-Out & Chandelier Runner
- **Adaptive TP1 Partial Close (`20%–50%`)**: As soon as TP1 is hit, `calculate_adaptive_tp1_partial_scale` closes an adaptive slice (`f1 = clip(0.35 + 0.10*max(0, ATR% - 1.8) - 0.14*clip((ADX - 18)/25, 0, 1) - 0.04*max(0, R_trail - 3.0), 0.20, 0.50)`), keeping larger runners in strong ADX trends and banking larger partials in volatile chop before ratcheting stop-loss toward breakeven.
- **TP2 Runner with Chandelier Trailing Stop**: The remaining position trails dynamically behind the high/low watermark to capture trend extensions.

### 6. 🧠 Continuous AI Trade Learner & Local Numba Offline ML (`ENABLE_LOCAL_ML_TRAINING`)
- Heavy Numba JIT backtesting (`2`-year OHLCV across 7 liquid coins) and Offline ML model training run **strictly on the local workstation** (`ENABLE_LOCAL_ML_TRAINING=true`) via `backend/scripts/sync_train_and_deploy_ml.py`.
- Lightweight cloud VMs (`ENABLE_LOCAL_ML_TRAINING=false`) serve pure inference using the promoted `offline_ml_model.json` artifact alongside pruned playbook rules.

### 7. 📊 TradingView Advanced Chart & Holographic HUD
- Official TradingView Advanced Chart widget with real-time price streaming and HUD overlays for Entry, TP1, TP2, and Stop-Loss.

### 8. 🤖 Autonomous 30-Minute AI Auto-Trader Loop
- Periodically scans 7 liquid pairs (`BTC/USDT`, `ETH/USDT`, `XRP/USDT`, `SOL/USDT`, `BNB/USDT`, `DOGE/USDT`, `AVAX/USDT` — `ADA/USDT` removed after 2-year Numba & live expectancy auditing).
- Background 5-second tick engine checks TP1 adaptive partial closes, Chandelier trailing exits, and Stop-Loss triggers in real time.

### 9. 💰 Virtual Paper Trading Engine (Net PnL & Persistent Manual Controls)
- `$10,000` baseline virtual capital tracking **net realized PnL after fees**, isolated margin, open positions, and closed trade audit trails.
- Supports full backend persistence for both manual orders (`POST /api/paper-trading/order`) and manual position closing from the dashboard (`POST /api/paper-trading/close`).

### 10. 📡 Real-Time Agent Telemetry & Diagnostics Console
- Live outbound LLM telemetry tracking round-trip latency (ms), HTTP status codes, tokens, and raw payloads.
- Filterable by provider (`Gemini`, `NVIDIA`, `OpenAI`, `News`, `Errors`) with a single-click buffer purge.

---

## 🏗️ Multi-Agent Architecture

```mermaid
flowchart TD
    subgraph UI ["🎨 Frontend (React 19 + Vite + Tailwind CSS)"]
        TVChart["📊 TradingView Live Chart"]
        DebateHUD["💬 6-Stage Consensus Debate Stream"]
        PaperUI["💰 Virtual Paper Portfolio & History"]
        TelemetryUI["📡 Real-Time API Telemetry Console"]
    end

    subgraph Backend ["⚡ FastAPI Backend Engine"]
        Resolver["🔍 Fuzzy Crypto Symbol Resolver (Binance)"]
        PaperEngine["📈 Virtual Paper Engine (TP/SL Exits)"]
        Scheduler["⏱️ 30-Min Autonomous Trading Loop"]
        TelemetryStore["📋 Circular Telemetry Ring Buffer"]
        Gatekeeper["🛡️ BTC Master Gatekeeper Shield"]
        MacroBreaker["📅 Macro Calendar Circuit Breaker"]
    end

    subgraph Consensus ["🤖 6-Stage Dual-Brain Multi-Agent Pipeline"]
        S1["Stage 1: Gemini Vision (Chart Technicals)"]
        S2["Stage 2: NVIDIA News Sentiment (CoinDesk/Cointelegraph)"]
        S3["Stage 3: NVIDIA DeepSeek & Nemotron (System 1 Order Flow)"]
        S4["Stage 4: NVIDIA Quant (10k Monte Carlo Simulations)"]
        S5["Stage 5: OpenAI / NVIDIA Risk Guard (Trap & Veto Audit)"]
        S6["Stage 6: Gemini Arbiter (Dual-Brain Reconciled Verdict & TP/SL)"]
    end

    subgraph Failover ["⚡ Dynamic AI Quota Guard"]
        QG1["Gemini Quota Guard (Model Cascade)"]
        QG2["OpenAI Quota Guard (Failover to NVIDIA NIM 30B)"]
        QG3["Deterministic Quant Bedrock Engine"]
    end

    TVChart --> Resolver
    Scheduler --> Gatekeeper
    Gatekeeper --> S1
    S1 --> S2 --> S3 --> S4 --> S5 --> S6
    S5 -.->|429 Rate Limit| QG2
    QG2 -->|Reroute| S5
    S1 -.->|503/Quota| QG1
    S6 --> PaperEngine
    S1 & S2 & S3 & S4 & S5 & S6 --> TelemetryStore
    TelemetryStore --> TelemetryUI
```

---

## 🚀 Quickstart: Local Installation & Setup

### Prerequisites
- **Node.js**: v18.0+ or v20.0+
- **Python**: v3.10+ (or v3.11 / v3.12 / v3.14)
- **Git**

### Installation Steps

1. **Clone the repository**:
   ```bash
   git clone https://github.com/swastik2012/Crypto-Bot.git
   cd Crypto-Bot
   ```

2. **Install Frontend Dependencies**:
   ```bash
   npm install
   ```

3. **Install Backend Dependencies**:
   ```bash
   python3 -m venv backend/venv
   source backend/venv/bin/activate    # On Windows: backend\venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. **Configure API Keys (Optional)**:
   > *Note: If API keys are omitted or credits are exhausted, the crypto bot automatically engages NVIDIA NIM failovers and deterministic mathematical algorithms with zero downtime.*
   
   Copy `.env.example` to `backend/.env`:
   ```bash
   cp backend/.env.example backend/.env
   ```
   Configure your keys in `backend/.env`:
   ```env
   # Google Gemini (Stages 1 & 5)
   GEMINI_API_KEY=your_gemini_api_key_here
   GEMINI_MODEL=gemini-3.1-flash-lite-preview

   # NVIDIA NIM Models
   NVIDIA_API_KEY=your_nvidia_nim_api_key_here
   NVIDIA_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
   NVIDIA_DEEPSEEK_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
   NVIDIA_REASONING_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
   NVIDIA_FLAGSHIP_MODEL=nvidia/nemotron-3-ultra-550b-a55b
   NVIDIA_RISK_MODEL=nvidia/nemotron-3-ultra-550b-a55b

   # OpenAI (Optional - automatically fails over to NVIDIA NIM when exhausted)
   OPENAI_API_KEY=your_openai_api_key_here

   # Set true locally to enable Numba backtesting & Offline ML training; false on low-RAM VMs
   ENABLE_LOCAL_ML_TRAINING=true
   ```

5. **Run Local Tests & Start the Application**:
   ```bash
   # Verify backend unit & profitability tests
   backend/venv/bin/pytest backend/tests/ -o asyncio_mode=auto

   # Build frontend bundle or start dev stack
   npm run build
   ./start.sh
   ```
   > 💡 *The script automatically verifies your environment, handles port conflicts, displays your local and mobile Wi-Fi URLs, and starts both the FastAPI backend and Vite frontend concurrently.*

6. Open your browser and navigate to **[http://127.0.0.1:5173](http://127.0.0.1:5173)**!

---

## 📡 API Endpoints Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check endpoint confirming backend service status |
| `POST` | `/api/search-symbol` | Fuzzy crypto pair lookup with 24h Binance price/volume data |
| `POST` | `/api/analyze-and-trade` | Triggers the 6-Stage Multi-Agent Consensus debate pipeline |
| `GET` | `/api/analysis/latest/{symbol}` | Retrieves the latest cached multi-agent analysis for a symbol |
| `GET` | `/api/consensus/recent-signals` | Live multi-agent consensus signals feed with real-time PnL |
| `GET` | `/api/paper-trading/state` | Live virtual cash balance, open positions, unrealized & realized PnL |
| `POST` | `/api/paper-trading/order` | Executes a virtual paper trading market or limit order |
| `POST` | `/api/paper-trading/close` | Manually closes an open paper position at live market price and persists net PnL |
| `POST` | `/api/paper-trading/reset` | Resets paper portfolio back to $10,000 baseline capital |
| `GET` | `/api/paper-trading/learnings` | Retrieves persistent post-mortem AI trade learnings |
| `GET` | `/api/learning/offline-model` | Returns promoted Offline ML artifact status, Numba OOS metrics, and autonomy weight |
| `POST` | `/api/learning/train-offline-model` | Runs local Offline ML training & Numba OOS validation (disabled on hosting VMs) |
| `GET` | `/api/learning/summary` | Evolving playbook overview, audited trade count, and rule tally |
| `GET` | `/api/learning/playbook` | Active set of evolving trading rules and negative-rule vetoes |
| `GET` | `/api/learning/post-mortems` | Chronological list of AI post-mortems for winning/losing trades |
| `GET` | `/api/learning/scorecards` | Agent accuracy and reliability scorecards |
| `GET` | `/api/macro-calendar/status` | Macroeconomic circuit breaker status, lockout directives, upcoming CPI/FOMC |
| `GET` | `/api/macro-calendar/events` | Upcoming institutional macroeconomic event schedule |
| `GET` | `/api/forex/rates` | Real-time foreign exchange conversion rates |
| `GET` | `/api/auto-trader/status` | Current countdown and execution log for 30m auto-trading loop |
| `POST` | `/api/auto-trader/toggle` | Pauses or resumes the 30-minute auto-trading scheduler |
| `POST` | `/api/auto-trader/trigger-now` | Immediately triggers an on-demand consensus cycle |
| `GET` | `/api/telemetry/logs` | Real-time stream of outbound agent API calls with latency and payloads |
| `POST` | `/api/telemetry/clear` | Purges the telemetry diagnostics circular buffer |

---

## ❓ Frequently Asked Questions (FAQ)

### What is a crypto bot?
A crypto bot (cryptocurrency trading bot) is an automated software program that analyzes market conditions, price charts, order flow, and trading indicators to generate signals or automatically execute trades without requiring continuous manual human intervention.

### What happens when OpenAI or Gemini credits run out?
AetherTrade AI has built-in **AI Quota Guards**. If OpenAI credits are exhausted (HTTP 429), the circuit breaker triggers a 60-minute cooldown and immediately redirects all risk audit tasks to **NVIDIA NIM** (`nvidia/nemotron-3.5-lightning-30b-a3b`) in 0.0 ms. If all cloud LLMs are offline, the bot seamlessly executes deterministic mathematical algorithms, ensuring uninterrupted operation.

### How does the 6-stage consensus debate prevent false trades?
Unlike single-model bots that hallucinate on isolated indicators, AetherTrade AI requires cross-examination between technical vision (Gemini), macro news sentiment (NVIDIA), order flow microstructure (DeepSeek), mathematical Monte Carlo simulation (NVIDIA Quant), and a devil's advocate risk audit (OpenAI/NVIDIA Risk Guard). A trade is executed only when multi-agent conviction exceeds the threshold and passes all institutional veto filters.

### Can I run this crypto bot without risking real capital?
Yes! AetherTrade AI includes a built-in virtual paper trading engine initialized with $10,000 in simulated USDT capital. You can test strategies, monitor live win rates, and observe auto-trading executions risk-free.

### Is AetherTrade AI free to use?
Yes, the crypto bot is 100% free and open-source under the MIT License. You can clone, modify, and run it locally or deploy it on your own server.

### What cryptocurrency pairs are supported?
AetherTrade AI monitors the 7 most liquid high-expectancy pairs in its autonomous loop — **BTC/USDT**, **ETH/USDT**, **XRP/USDT**, **SOL/USDT**, **BNB/USDT**, **DOGE/USDT**, and **AVAX/USDT** — while supporting interactive fuzzy lookup across Binance USDT pairs.

### Where should Offline ML training and Numba backtests run?
Heavy Numba simulations and Offline ML model training should always run on your local development machine (`ENABLE_LOCAL_ML_TRAINING=true`) via `backend/scripts/sync_train_and_deploy_ml.py`. Cloud VMs should run with `ENABLE_LOCAL_ML_TRAINING=false` for lightweight `~300 MB` inference hosting.

---

## 🏷️ Recommended GitHub Topics & Tags

To maximize your repository's visibility in Google and GitHub search, add these topic tags in your GitHub repository settings:

```text
crypto-bot, ai-crypto-bot, crypto-trading-bot, trading-bot, cryptocurrency, bitcoin-bot, binance-bot, algorithmic-trading, automated-trading, langchain, langgraph, gemini-vision, deepseek, nvidia-nim, openai, fastapi, react-tradingview, paper-trading, quantitative-finance
```

---

## 📜 License

Distributed under the **MIT License**. See [`LICENSE`](LICENSE) for details.

---

<p align="center">
  <b>Built with ⚡ by AetherTrade AI — The Next-Gen Autonomous Crypto Bot</b>
</p>
