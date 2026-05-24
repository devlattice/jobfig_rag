from __future__ import annotations

import re
import uuid
from dataclasses import dataclass


@dataclass
class ResumeChunk:
    id: str
    text: str
    section: str
    metadata: dict


SECTION_PATTERNS = [
    ("experience", re.compile(r"(?im)^(experience|work history|employment)\s*$")),
    ("skills", re.compile(r"(?im)^(skills|technical skills|core competencies)\s*$")),
    ("summary", re.compile(r"(?im)^(summary|professional summary|profile)\s*$")),
    ("education", re.compile(r"(?im)^(education)\s*$")),
]


def chunk_resume(resume_text: str) -> list[ResumeChunk]:
    lines = [line.strip() for line in resume_text.splitlines()]
    chunks: list[ResumeChunk] = []
    current_section = "general"
    buffer: list[str] = []

    def flush_buffer() -> None:
        nonlocal buffer
        if not buffer:
            return
        text = "\n".join(buffer).strip()
        if len(text) < 20:
            buffer = []
            return
        chunks.extend(_split_section(current_section, text))
        buffer = []

    for line in lines:
        if not line:
            flush_buffer()
            continue
        matched = False
        for name, pattern in SECTION_PATTERNS:
            if pattern.match(line):
                flush_buffer()
                current_section = name
                matched = True
                break
        if not matched:
            buffer.append(line)

    flush_buffer()

    if not chunks:
        chunks = _split_section("general", resume_text)

    return chunks


def _split_section(section: str, text: str) -> list[ResumeChunk]:
    if section != "experience":
        return [
            ResumeChunk(
                id=f"chunk-{uuid.uuid4().hex[:12]}",
                text=text,
                section=section,
                metadata={"section": section},
            )
        ]

    blocks = re.split(r"\n(?=[•\-\*]|\d+\.)", text)
    result: list[ResumeChunk] = []
    for block in blocks:
        cleaned = block.strip()
        if len(cleaned) < 20:
            continue
        result.append(
            ResumeChunk(
                id=f"chunk-{uuid.uuid4().hex[:12]}",
                text=cleaned,
                section=section,
                metadata={"section": section},
            )
        )
    return result or [
        ResumeChunk(
            id=f"chunk-{uuid.uuid4().hex[:12]}",
            text=text,
            section=section,
            metadata={"section": section},
        )
    ]
