# EduForge AI – Educational Content Studio

A Flask web app that uses an LLM to generate educational content and visual learning material. Several cooperating agents handle lessons, assessments, diagrams (SVG and data-flow), multilingual output and tutoring. Results can be exported.

## Features

- Content generation agent and orchestrator.
- Assessment builder.
- SVG diagram engine with a validator.
- Multilingual support.
- Tutor agent with session management.
- Export engine for downloadable files.

## Getting started

```bash
pip install -r requirements.txt
cp .env.example .env     # set ASTRA_API_KEY and SECRET_KEY
python app.py
```

Open http://localhost:5000. More detail is in [`HOW_TO_RUN.md`](HOW_TO_RUN.md).

## Layout

```
agents/      content, assessment, diagram, tutor and multilingual agents
services/    LLM client, export, file and session management
templates/ static/   web UI
```

Never commit your `.env` file or API keys.