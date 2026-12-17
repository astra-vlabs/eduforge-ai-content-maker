# How to Run EduForge AI

## Requirements

- Python 3.10 or newer
- pip

## 1. Install dependencies

```bash
pip install -r requirements.txt
```

## 2. Run the development server

```bash
python -m flask run --host=0.0.0.0 --port=5000
```

Or simply:

```bash
python app.py
```

## 3. Open in browser

```
http://localhost:5000
```

---

## Optional: set your own API key

Copy the example env file and edit it:

```bash
cp .env.example .env
```

Then open `.env` and set:

```
ASTRA_API_KEY=sk-astra-your-key-here
SECRET_KEY=any-random-string
```

---

## Folder structure

```
app.py              — Flask entry point
config.py           — API keys and settings
agents/             — AI agent modules (content, SVG, DFD, assessment, tutor)
services/           — API client, session manager, export engine, SVG validator
templates/          — HTML pages
static/             — CSS and JavaScript
exports/            — Generated files (PDF, PNG, SVG, DOCX)
```

---

## Stopping the server

Press `Ctrl + C` in the terminal where the server is running.
