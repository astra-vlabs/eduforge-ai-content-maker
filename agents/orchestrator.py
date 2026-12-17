import re
import json
import logging
from agents import content_agent, tutor_agent, svg_engine, dfd_agent, assessment_builder, multilingual
from services import astra_core, svg_validator

logger = logging.getLogger(__name__)

_INTENT_PATTERNS = {
    'dfd':        r'\b(dfd|data[\s\-]?flow|context[\s\-]?diagram|level[\s\-]?[012]|sdlc|erd|entity[\s\-]?relation|use[\s\-]?case|sequence[\s\-]?diagram|class[\s\-]?diagram|uml|system[\s\-]?diagram)\b',
    'svg':        r'\b(diagram|draw|illustrate|visualize|visualise|svg|sketch|show[\s\-]?me|circuit|cell[\s\-]?diagram|anatomy|biology[\s\-]?diagram|physics[\s\-]?diagram|chem[\s\-]?diagram|graph|chart|binary[\s\-]?tree|topology|flowchart|mind[\s\-]?map|timeline)\b',
    'assessment': r'\b(quiz|test|exam|questions|mcq|multiple[\s\-]?choice|marking[\s\-]?scheme|assessment|mark[\s\-]?scheme|past[\s\-]?paper|exam[\s\-]?paper|revision[\s\-]?test)\b',
    'worksheet':  r'\b(worksheet|study[\s\-]?guide|flashcard|notes|revision[\s\-]?notes|summary[\s\-]?notes|chapter[\s\-]?notes)\b',
    'lesson':     r'\b(lesson[\s\-]?plan|create[\s\-]?a[\s\-]?lesson|teach|lesson[\s\-]?on|plan[\s\-]?for|class[\s\-]?plan|unit[\s\-]?plan|syllabus|curriculum)\b',
    'explain':    r'\b(explain|what[\s\-]?is|how[\s\-]?does|describe|define|tell[\s\-]?me|help[\s\-]?me[\s\-]?understand|why[\s\-]?is|what[\s\-]?are|how[\s\-]?do)\b',
}

_PRIORITY = ['dfd', 'svg', 'assessment', 'worksheet', 'lesson', 'explain']


def detect_intent(message: str) -> str:
    msg_lower = message.lower()
    for intent in _PRIORITY:
        if re.search(_INTENT_PATTERNS[intent], msg_lower, re.IGNORECASE):
            return intent
    return 'explain'


def _build_system_prompt(intent: str, session: dict) -> str:
    grade = session.get('grade', 'Form 4')
    subject = session.get('subject', '') or 'General'
    language = session.get('language', 'English')
    curriculum = session.get('curriculum', 'ZIMSEC')
    lang_code = multilingual.SUPPORTED_LANGUAGES.get(language.lower(), 'en')
    lang_instruction = multilingual.get_language_instruction(lang_code)

    context = (
        f"\n\n---\nSESSION CONTEXT:\n"
        f"- Grade/Level: {grade}\n"
        f"- Subject: {subject}\n"
        f"- Language: {language}\n"
        f"- Curriculum: {curriculum}\n---"
    )

    # Also check if user mentioned a language inline
    prompts = {
        'dfd':        dfd_agent.SYSTEM_PROMPT,
        'svg':        svg_engine.SYSTEM_PROMPT,
        'assessment': assessment_builder.SYSTEM_PROMPT,
        'worksheet':  content_agent.WORKSHEET_PROMPT,
        'lesson':     content_agent.LESSON_PLAN_PROMPT,
        'explain':    tutor_agent.get_system_prompt(grade),
    }
    base = prompts.get(intent, tutor_agent.get_system_prompt(grade))
    return base + context + lang_instruction


def _trim_messages(messages: list[dict]) -> list[dict]:
    """Keep context under MAX_CONTEXT_TOKENS by removing old exchanges."""
    from config import Config
    while True:
        total_chars = sum(len(m.get('content', '')) for m in messages)
        if total_chars // 4 <= Config.MAX_CONTEXT_TOKENS:
            break
        # Find oldest non-system message pair to remove
        if len(messages) <= 3:
            break
        # Remove message at index 1 (first user or assistant after system)
        messages.pop(1)
    return messages


def process(user_message: str, session: dict):
    """
    Generator: processes the user message against the session, yields SSE-ready dicts.
    Each yielded dict has 'type' (text | svg | error) and 'content'.
    Also updates session['messages'] in place.
    """
    # Detect language override in message
    inline_lang = multilingual.detect_language(user_message)
    if inline_lang:
        session['language'] = [k for k, v in multilingual.SUPPORTED_LANGUAGES.items() if v == inline_lang][0].title()

    intent = detect_intent(user_message)
    system_prompt = _build_system_prompt(intent, session)

    # Build messages array
    history = list(session.get('messages', []))
    messages = [{'role': 'system', 'content': system_prompt}] + history
    messages.append({'role': 'user', 'content': user_message})
    messages = _trim_messages(messages)

    # Choose max_tokens based on intent (diagrams need more tokens)
    max_tokens = 4096 if intent in ('svg', 'dfd', 'lesson') else 3000

    # Stream and parse
    full_response = ''
    text_buffer = ''
    svg_buffer = ''
    in_svg = False

    try:
        for chunk in astra_core.stream_complete(messages, max_tokens=max_tokens):
            full_response += chunk

            if in_svg:
                svg_buffer += chunk
                close_tag = '</svg>'
                lower_svg = svg_buffer.lower()
                if close_tag in lower_svg:
                    end_idx = lower_svg.find(close_tag) + len(close_tag)
                    complete_svg = svg_buffer[:end_idx]
                    leftover = svg_buffer[end_idx:]
                    sanitized = svg_validator.sanitize(complete_svg)
                    yield {'type': 'svg', 'content': sanitized}
                    in_svg = False
                    svg_buffer = ''
                    text_buffer = leftover
            else:
                text_buffer += chunk
                lower_buf = text_buffer.lower()
                if '<svg' in lower_buf:
                    svg_start = lower_buf.find('<svg')
                    pre_text = text_buffer[:svg_start].strip()
                    if pre_text:
                        yield {'type': 'text', 'content': pre_text}
                    in_svg = True
                    svg_buffer = text_buffer[svg_start:]
                    text_buffer = ''
                elif len(text_buffer) > 300:
                    # Flush keeping tail buffer for <svg detection
                    flush = text_buffer[:-15]
                    text_buffer = text_buffer[-15:]
                    if flush:
                        yield {'type': 'text', 'content': flush}

        # Flush remaining buffers
        if in_svg and svg_buffer:
            # Incomplete SVG — emit as text
            yield {'type': 'text', 'content': svg_buffer}
        elif text_buffer.strip():
            yield {'type': 'text', 'content': text_buffer}

    except RuntimeError as e:
        yield {'type': 'error', 'content': str(e)}
        return

    # Update session history (strip system prompt, keep user+assistant)
    session.setdefault('messages', [])
    session['messages'].append({'role': 'user', 'content': user_message})
    session['messages'].append({'role': 'assistant', 'content': full_response})
    # Trim stored history
    session['messages'] = _trim_messages(
        [{'role': 'system', 'content': ''}] + session['messages']
    )[1:]
