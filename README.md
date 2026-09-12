# ⚡ ThinkAI

> **Multi-Agent AI Research Platform**

ThinkAI is an AI-powered research platform that automatically searches the web, reads relevant sources, generates detailed research reports, and reviews the generated content using multiple AI agents.

Instead of manually searching through multiple websites, ThinkAI automates the research workflow from **Search → Read → Write → Critique**.

---

## 🚀 Live Demo

🌐 **Try ThinkAI:**  
[Add your Streamlit Community Cloud URL here]

---

## ✨ Features

- 🔍 **AI-Powered Web Search**
  - Searches for recent and relevant information.
  - Finds reliable sources related to the research topic.

- 📖 **Webpage Reading**
  - Reads relevant online resources.
  - Extracts useful information for deeper research.

- ✍️ **AI Report Generation**
  - Converts collected research into a structured report.
  - Uses Mistral AI for report generation.

- 🧐 **AI Critic**
  - Reviews the generated report.
  - Provides feedback on quality and completeness.

- 📄 **PDF Export**
  - Download generated research reports as PDF.
  - Supports English and Hindi/Devanagari content.

- 📝 **Markdown Export**
  - Download reports in Markdown format.

- ⚡ **Multi-Agent Architecture**
  - Different AI components handle different stages of the research process.

- 🌐 **Streamlit Web Interface**
  - Simple and responsive research interface.
  - Live progress indicators for each research stage.

---

## 🧠 How ThinkAI Works

```text
                 User Query
                     │
                     ▼
              🔍 Search Agent
                     │
                     ▼
              📖 Reader Agent
                     │
                     ▼
              ✍️ Writer Chain
                     │
                     ▼
              🧐 Critic Chain
                     │
                     ▼
             📄 Final Report
                     │
              ┌──────┴──────┐
              ▼             ▼
          Markdown          PDF
