import json
import logging
import requests
from config import Config

logger = logging.getLogger(__name__)


def complete(messages, max_tokens=4096, temperature=0.7):
    """Non-streaming completion. Returns full response string."""
    headers = {
        'Authorization': f'Bearer {Config.ASTRA_API_KEY}',
        'Content-Type': 'application/json',
    }
    payload = {
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': temperature,
        'stream': False,
    }
    try:
        resp = requests.post(Config.ASTRA_API_URL, headers=headers, json=payload, timeout=90)
        resp.raise_for_status()
        data = resp.json()
        return data['choices'][0]['message']['content']
    except requests.exceptions.Timeout:
        raise RuntimeError('The AI took too long to respond. Please try again.')
    except requests.exceptions.HTTPError as e:
        _handle_http_error(e.response.status_code)
    except Exception as e:
        logger.exception('Astra Core API error')
        raise RuntimeError(f'Connection error: {e}')


def stream_complete(messages, max_tokens=4096, temperature=0.7):
    """Streaming completion. Yields text content chunks."""
    headers = {
        'Authorization': f'Bearer {Config.ASTRA_API_KEY}',
        'Content-Type': 'application/json',
    }
    payload = {
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': temperature,
        'stream': True,
    }
    try:
        with requests.post(Config.ASTRA_API_URL, headers=headers, json=payload,
                           stream=True, timeout=120) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines():
                if not raw_line:
                    continue
                line = raw_line.decode('utf-8') if isinstance(raw_line, bytes) else raw_line
                if not line.startswith('data: '):
                    continue
                data_str = line[6:].strip()
                if data_str == '[DONE]':
                    break
                try:
                    chunk = json.loads(data_str)
                    delta = chunk.get('choices', [{}])[0].get('delta', {})
                    content = delta.get('content', '')
                    # API may return numeric values as JSON numbers (not strings)
                    # e.g. SVG attribute values like r=100 come as {"content": 100}
                    if content is not None and content != '':
                        yield str(content)
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
    except requests.exceptions.Timeout:
        raise RuntimeError('The AI took too long to respond. Please try again.')
    except requests.exceptions.HTTPError as e:
        _handle_http_error(e.response.status_code)
    except Exception as e:
        logger.exception('Astra Core streaming error')
        raise RuntimeError(f'Connection error: {e}')


def _handle_http_error(status_code):
    messages = {
        400: 'Invalid request to AI service.',
        401: 'AI service authentication failed. Check API key.',
        429: 'AI service rate limit reached. Please wait a moment.',
        500: 'AI service is temporarily unavailable.',
    }
    raise RuntimeError(messages.get(status_code, f'AI service error (HTTP {status_code}).'))
