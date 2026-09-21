import re


def sanitize_for_speech(text: str) -> str:
    if not text:
        return ""

    # Replace multi-line code blocks with speech-friendly placeholder
    clean = re.sub(r"```[^\n]*\n[\s\S]*?\n```", " (code omitted) ", text)

    # Replace inline markdown links [text](url) with just text
    clean = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", clean)

    # Remove bare URLs without stripping trailing punctuation at sentence ends
    clean = re.sub(r"https?://\S+?(?=[.,!?;:]?(?:\s|$))", "", clean)

    # Strip inline backticks and bold/italic asterisks/underscores
    clean = re.sub(r"`([^`]+)`", r"\1", clean)
    clean = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean)
    clean = re.sub(r"\*([^*]+)\*", r"\1", clean)
    clean = re.sub(r"__([^_]+)__", r"\1", clean)
    clean = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"\1", clean)

    # Remove markdown header hashes
    clean = re.sub(r"^#{1,6}\s+", "", clean, flags=re.MULTILINE)

    # Clean up whitespace and newlines
    lines = [line.strip() for line in clean.splitlines() if line.strip()]
    return " ".join(lines)
