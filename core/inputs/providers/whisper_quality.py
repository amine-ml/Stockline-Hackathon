"""Estimate a confidence hint from metadata returned by Whisper models."""

import math
from collections.abc import Iterable
from statistics import mean
from typing import Protocol


class WhisperSegment(Protocol):
    @property
    def no_speech_prob(self) -> float | None: ...

    @property
    def avg_logprob(self) -> float | None: ...


def whisper_quality(
    segments: Iterable[WhisperSegment],
) -> tuple[float | None, list[str]]:
    silence: list[float] = []
    logprobs: list[float] = []
    for segment in segments:
        no_speech = segment.no_speech_prob
        logprob = segment.avg_logprob
        if no_speech is not None and 0.0 <= no_speech <= 1.0:
            silence.append(no_speech)
        if logprob is not None and math.isfinite(logprob):
            logprobs.append(logprob)
    if not silence and not logprobs:
        return None, []

    silence_probability = mean(silence) if silence else 0.0
    word_score = math.exp(min(mean(logprobs), 0.0)) if logprobs else 1.0
    warnings = ["low_audio_quality"] if silence_probability >= 0.6 else []
    return round((1.0 - silence_probability) * word_score, 3), warnings
