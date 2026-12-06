import os
import re
from dataclasses import dataclass
from pathlib import Path

from agents import Agent, OpenAIChatCompletionsModel, RunConfig, Runner, function_tool
from dotenv import load_dotenv
from openai import AsyncOpenAI

ROOT = Path(__file__).resolve().parent
load_dotenv(os.getenv("MYAGENT_ENV_FILE") or ROOT / ".env")
manuscript = (ROOT / "play.md").read_text(encoding="utf-8")
parts = re.split(r"^## Действие \d+\s*$", manuscript, flags=re.M)
TITLE = parts[0].strip().lstrip("# ")
ACTS = [part.strip() for part in parts[1:]]


@dataclass(frozen=True)
class Passage:
    act: int
    line: int
    speaker: str
    text: str

    @property
    def source(self):
        return f"Д{self.act} · {self.speaker} · play.md, стр. {self.line}"


def index_manuscript(text):
    act = 0
    speaker = "Ремарка"
    for paragraph in re.finditer(r"[^\n]+(?:\n[^\n]+)*", text):
        body = paragraph.group()
        line = text.count("\n", 0, paragraph.start()) + 1
        if heading := re.fullmatch(r"## Действие (\d+)", body):
            act = int(heading[1])
            speaker = "Ремарка"
        elif act:
            if label := re.match(r"\*\*([А-ЯЁ]+):\*\*\s*", body):
                speaker = label[1].title()
                body = body[label.end():]
            if body.startswith("*") and body.endswith("*"):
                yield Passage(act, line, "Ремарка", body.strip("*"))
            elif body:
                yield Passage(act, line, speaker, body)


PASSAGES = list(index_manuscript(manuscript))
SPEECHES = [p for p in PASSAGES if p.speaker != "Ремарка"]
CAST = sorted({p.speaker for p in SPEECHES})
SKILLS = {"Дуга персонажа": "arc.md", "Проверка противоречия": "continuity.md"}


def quote_sources(answer):
    def normalize(s):
        return " ".join(s.casefold().replace("ё", "е").split())

    for match in re.finditer(r"«([^«»]+)»(?:\s*\[Д(\d+)\])?", answer):
        quote, cited_act = match.groups()
        # При поиске пропускаем многоточие по краям цитаты.
        phrase = normalize(re.sub(r"^(?:…|\.{3})\s*|\s*(?:…|\.{3})$", "", quote.strip()))
        found = [p for p in PASSAGES if phrase and phrase in normalize(p.text)]
        wrong_act = cited_act is not None and found and all(str(p.act) != cited_act for p in found)
        sources = ", ".join(p.source for p in found) or "точное совпадение не найдено"
        if wrong_act:
            sources = f"В ответе указано Д{cited_act}. В рукописи: {sources}"
        yield quote, sources


@function_tool
def character_lines(character: str) -> str:
    """Собрать все реплики героя по порядку."""
    return "\n\n".join(f"[{p.source}] {p.text}" for p in SPEECHES
                       if p.speaker.casefold() == character.strip().casefold()) or ", ".join(CAST)


def search_text(query):
    terms = set(re.findall(r"\w{3,}", query.casefold().replace("ё", "е")))
    hits = []
    for p in PASSAGES:
        words = re.findall(r"\w+", p.text.casefold().replace("ё", "е"))
        score = sum(any(word.startswith(term[:5]) for word in words) for term in terms)
        score += 2 * (p.speaker.casefold() in terms)
        if score:
            hits.append((score, f"**{p.source}**\n\n{p.text}"))
    hits.sort(key=lambda hit: -hit[0])
    return "\n\n".join(hit[1] for hit in hits[:4]) or "Совпадений нет."


@function_tool
def search_lines(query: str) -> str:
    """Найти реплики и ремарки по ключевым словам на русском."""
    return search_text(query)


@function_tool
def read_act(number: int) -> str:
    """Открыть действие по номеру."""
    return ACTS[number - 1] if 1 <= number <= len(ACTS) else "Нет такого действия."


async def review(history, mode="Свободный разбор"):
    folder = os.getenv("folder_id")
    key = os.getenv("api_key")
    if not folder or not key:
        raise ValueError("Укажите folder_id и api_key в файле .env.")
    async with AsyncOpenAI(base_url="https://ai.api.cloud.yandex.net/v1", api_key=key, project=folder) as client:
        agent = Agent(
            name="Редактор пьесы",
            instructions="Ты литературный редактор. Для вопросов о пьесе ищи реплики инструментами. "
            "Проверяй контекст по действиям. Сразу после каждой цитаты укажи действие в формате «цитата» [Д1]. "
            "Отделяй предлагаемые правки от авторского текста. Если доказательств мало, скажи об этом. "
            "Используй «ёлочки» только для дословных цитат. Пиши коротко и простыми словами. "
            + ((ROOT / "skills" / SKILLS[mode]).read_text(encoding="utf-8-sig") if mode in SKILLS else ""),
            model=OpenAIChatCompletionsModel(os.getenv("MODEL_URI") or f"gpt://{folder}/deepseek-v4.1-flash", client),
            tools=[search_lines, read_act, character_lines],
        )
        result = await Runner.run(agent, history, max_turns=8, run_config=RunConfig(tracing_disabled=True))
        calls = [item.raw_item.name for item in result.new_items if item.type == "tool_call_item"]
        return result.final_output, calls
