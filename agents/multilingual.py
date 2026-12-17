SUPPORTED_LANGUAGES = {
    'english': 'en',
    'shona': 'sn',
    'ndebele': 'nd',
    'french': 'fr',
    'swahili': 'sw',
    'portuguese': 'pt',
    'zulu': 'zu',
}

LANGUAGE_INSTRUCTIONS = {
    'en': '',
    'sn': '\n\nIMPORTANT: Generate ALL output in Shona (ChiShona). Use natural, grammatically correct Shona as spoken in Zimbabwe. Technical terms may be kept in English with a Shona explanation in brackets where no direct translation exists.',
    'nd': '\n\nIMPORTANT: Generate ALL output in Ndebele (IsiNdebele). Use natural, grammatically correct Ndebele as spoken in Zimbabwe. Technical terms may be kept in English with an Ndebele explanation in brackets.',
    'fr': '\n\nIMPORTANT: Generate ALL output in French. Use formal academic French appropriate for educational contexts. Technical terms should use standard French academic terminology.',
    'sw': '\n\nIMPORTANT: Generate ALL output in Swahili (Kiswahili). Use standard Swahili appropriate for educational materials across East Africa. Technical terms may be kept in English with Swahili explanation.',
    'pt': '\n\nIMPORTANT: Generate ALL output in Portuguese (European or Mozambican standard). Use formal academic Portuguese. Technical terms should use standard Portuguese academic terminology.',
    'zu': '\n\nIMPORTANT: Generate ALL output in Zulu (IsiZulu). Use natural, grammatically correct Zulu. Technical terms may be kept in English with Zulu explanation.',
}


def detect_language(message: str) -> str | None:
    """Detect language instruction in user message. Returns language code or None."""
    msg_lower = message.lower()
    for lang, code in SUPPORTED_LANGUAGES.items():
        if f'in {lang}' in msg_lower or f'translate to {lang}' in msg_lower or f'write in {lang}' in msg_lower:
            return code
    return None


def get_language_instruction(lang_code: str) -> str:
    return LANGUAGE_INSTRUCTIONS.get(lang_code, '')
