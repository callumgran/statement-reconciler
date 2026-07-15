from __future__ import annotations

from .models import PdfWord
from .normalise import collapse_whitespace, normalise_word


def line_text(words: list[PdfWord]) -> str:
    return collapse_whitespace(" ".join(word.text for word in words))


def group_words_into_lines(
    raw_words: list[dict], *, y_tolerance: float = 3.0
) -> list[list[PdfWord]]:
    words = [
        PdfWord(
            text=word["text"],
            x0=float(word["x0"]),
            x1=float(word["x1"]),
            top=float(word["top"]),
        )
        for word in raw_words
    ]

    words.sort(key=lambda word: (word.top, word.x0))

    lines: list[list[PdfWord]] = []

    for word in words:
        if not lines or abs(lines[-1][0].top - word.top) > y_tolerance:
            lines.append([word])
        else:
            lines[-1].append(word)

    return lines


def find_word_sequence(
    words: list[PdfWord], sequence: list[str]
) -> tuple[int, int] | None:
    normalised = [normalise_word(word.text) for word in words]

    for start_index in range(0, len(normalised) - len(sequence) + 1):
        end_index = start_index + len(sequence)

        if normalised[start_index:end_index] == sequence:
            return start_index, end_index - 1

    return None


def sequence_center(words: list[PdfWord], start_index: int, end_index: int) -> float:
    return (words[start_index].x0 + words[end_index].x1) / 2

