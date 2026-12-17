import re
import logging
from lxml import etree

logger = logging.getLogger(__name__)

_DANGEROUS_ATTRS = re.compile(
    r'\s(on\w+|href\s*=\s*["\']javascript|xlink:href\s*=\s*["\']javascript)',
    re.IGNORECASE,
)
_SCRIPT_TAG = re.compile(r'<script[\s\S]*?>[\s\S]*?</script>', re.IGNORECASE)
_FOREIGNOBJECT = re.compile(r'<foreignObject[\s\S]*?>[\s\S]*?</foreignObject>', re.IGNORECASE)

# Matches attr="value that contains embedded attr2=val2 pairs"
# e.g. r="100 fill=none"  or  cx="400 cy=200 r=50"
_MERGED_ATTRS = re.compile(r'([\w:-]+)="([^"]*\s[\w-]+=\S[^"]*)"')

# Matches unquoted numeric attribute: attr=123 or attr=12.5 (not already in quotes)
_UNQUOTED_NUM = re.compile(r'(?<==)(\d+(?:\.\d+)?)(?=[^\d"\'=\w])')


def repair(svg_string: str) -> str:
    """
    Repair common LLM-generated SVG issues:
    1. height="auto" → remove (viewBox handles aspect ratio)
    2. Merged attributes: r="100 fill=none" → r="100" fill="none"
    3. Unquoted numeric values: x=50 → x="50"
    """
    # 1. Fix invalid height="auto"
    svg_string = re.sub(r'\s+height="auto"', '', svg_string)

    # 2. Fix merged attributes in quoted values, e.g. cx="400 cy=200 r=50"
    svg_string = _fix_merged_attrs(svg_string)

    # 3. Add quotes to all unquoted attribute values: x=50 → x="50", fill=none → fill="none"
    svg_string = _fix_unquoted_attrs(svg_string)

    return svg_string.strip()


def sanitize(svg_string: str) -> str:
    """Strip dangerous elements/attrs, then repair common formatting issues."""
    svg_string = _SCRIPT_TAG.sub('', svg_string)
    svg_string = _FOREIGNOBJECT.sub('', svg_string)
    svg_string = _DANGEROUS_ATTRS.sub('', svg_string)
    svg_string = repair(svg_string)
    return svg_string.strip()


def validate(svg_string: str) -> tuple[bool, str]:
    """Validate SVG XML structure. Returns (is_valid, error_message)."""
    try:
        etree.fromstring(svg_string.encode('utf-8'))
        return True, ''
    except etree.XMLSyntaxError as e:
        return False, str(e)


def extract_svg_blocks(text: str) -> list[str]:
    """Extract all <svg>...</svg> blocks from a text string."""
    pattern = re.compile(r'(<svg[\s\S]*?</svg>)', re.IGNORECASE)
    return pattern.findall(text)


def extract_and_split(text: str) -> list[dict]:
    """
    Split text into parts: {'type': 'text', 'content': ...} and
    {'type': 'svg', 'content': ...}.
    """
    pattern = re.compile(r'(<svg[\s\S]*?</svg>)', re.IGNORECASE)
    parts = []
    last_end = 0

    for match in pattern.finditer(text):
        pre_text = text[last_end:match.start()].strip()
        if pre_text:
            parts.append({'type': 'text', 'content': pre_text})
        svg_content = sanitize(match.group(1))
        parts.append({'type': 'svg', 'content': svg_content})
        last_end = match.end()

    remaining = text[last_end:].strip()
    if remaining:
        parts.append({'type': 'text', 'content': remaining})

    if not parts:
        parts.append({'type': 'text', 'content': text})

    return parts


# ── Internal repair helpers ───────────────────────────────────────────────────

def _fix_merged_attrs(svg: str) -> str:
    """
    Fix attribute values that contain embedded attr=value pairs.
    e.g. cx="400 cy=200 r=50" → cx="400" cy="200" r="50"
         r="100 fill=none"    → r="100" fill="none"
    """
    def _expand(m: re.Match) -> str:
        lead_attr = m.group(1)
        inner = m.group(2).strip()

        # Split at whitespace that precedes an attr= pattern
        segments = re.split(r'\s+(?=[\w:-]+=)', inner)
        if len(segments) <= 1:
            return m.group(0)  # nothing to expand

        parts = []
        for i, seg in enumerate(segments):
            if i == 0:
                # First segment is the value for lead_attr
                parts.append(f'{lead_attr}="{seg}"')
            else:
                # Remaining segments are attr=value pairs
                if '=' in seg:
                    k, v = seg.split('=', 1)
                    v = v.strip('"\'')
                    parts.append(f'{k}="{v}"')
                else:
                    parts.append(seg)
        return ' '.join(parts)

    # Repeat until no more merged attrs (handles nested cases)
    for _ in range(5):
        new_svg = _MERGED_ATTRS.sub(_expand, svg)
        if new_svg == svg:
            break
        svg = new_svg
    return svg


def _fix_unquoted_attrs(svg: str) -> str:
    """
    Add quotes to any unquoted attribute values inside SVG tags.
    Processes only content inside < > brackets.
    e.g. x=50 → x="50", fill=none → fill="none"
    """
    def fix_tag(m: re.Match) -> str:
        tag = m.group(0)
        # Match attr=value where value is not already quoted
        tag = re.sub(
            r'(?<=\s)([\w:-]+)=(?!["\'])([^\s/>]+)',
            r'\1="\2"',
            tag,
        )
        return tag

    # Match opening SVG tags only (not closing tags, not text nodes)
    return re.sub(r'<(?!/)[^>]+>', fix_tag, svg)


# Keep old name as alias
_fix_unquoted_numerics = _fix_unquoted_attrs
