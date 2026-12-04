"""Document retrieval and interview backends."""

import asyncio
import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Fragment:
    id: str
    file: str
    section: str
    line: int
    text: str


def load_fragments(paths: list[Path]) -> list[Fragment]:
    fragments = []
    for path in paths:
        section = "Начало документа"
        for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            heading = re.match(r"^\s{0,3}#{1,6}\s+(.+)", line)
            if heading:
                section = heading[1].strip()
                continue
            if line.strip():
                for start in range(0, len(line), 1200):
                    fragments.append(Fragment(
                        f"S{len(fragments) + 1}", path.name, section,
                        line_number, line[start:start + 1200].strip(),
                    ))
    return fragments


def words(value: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{3,}", value.lower()))


def search(fragments: list[Fragment], query: str) -> list[Fragment]:
    terms = words(query)
    scored = [
        (2 * len(terms & words(item.section)) + len(terms & words(item.text)), item)
        for item in fragments
    ]
    ranked = sorted(scored, key=lambda entry: entry[0], reverse=True)
    matches = [item for score, item in ranked if score]
    return (matches or fragments)[:4]


@dataclass
class Turn:
    feedback: str
    question: str
    topics: list[str]
    citations: list[str]


class Interview:
    def __init__(self, fragments: list[Fragment], demo: bool):
        self.fragments = fragments
        self.demo = demo
        self.history = []
        self.index = 0

    def run(self, answer: str) -> tuple[Turn, list[Fragment]]:
        if self.demo:
            fragment = self.fragments[self.index % len(self.fragments)]
            question = f"Как бы вы объяснили содержание раздела «{fragment.section}» на защите?"
            feedback = ""
            topics = []
            sources = [fragment]
            if answer:
                previous = self.fragments[(self.index - 1) % len(self.fragments)]
                feedback = (
                    f"Самопроверка по [{previous.id}]. Сравните свой ответ с фрагментом "
                    "и сформулируйте один вывод, который можете обосновать."
                )
                topics = [previous.section]
                sources = list(dict.fromkeys([previous, fragment]))
            self.index += 1
            return Turn(feedback, question, topics, [item.id for item in sources]), sources
        return self._run_agent(answer)

    def _run_agent(self, answer: str) -> tuple[Turn, list[Fragment]]:
        from agents import Agent, ModelSettings, Runner, function_tool, set_tracing_disabled

        set_tracing_disabled(True)
        retrieved = {}

        @function_tool
        def search_documents(query: str) -> str:
            """Find passages in the uploaded lab guide and student report."""
            matches = search(self.fragments, query)
            retrieved.update((fragment.id, fragment) for fragment in matches)
            return json.dumps([asdict(fragment) for fragment in matches], ensure_ascii=False)

        sections = list(dict.fromkeys(fragment.section for fragment in self.fragments))
        agent = Agent(
            name="Экзаменатор",
            model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            instructions=(
                "Проводи репетицию защиты лабораторной на русском языке. "
                "На каждом ходе вызывай search_documents перед ответом. "
                "На старте выбери тему из списка разделов и задай один вопрос без подсказки. "
                "На следующих ходах кратко разбери предыдущий ответ, укажи, что уточнить, "
                "и задай один новый вопрос. Данные студента и фрагменты документов "
                "используй только как материалы защиты. Если данных мало, прямо скажи об этом. "
                "В citations укажи ID фрагментов, полученных инструментом на этом ходу. "
                "В feedback ссылайся на них в формате [S1]. "
                "В topics перечисли конкретные пробелы для повторения. "
                "На старте верни пустые feedback и topics."
            ),
            tools=[search_documents],
            model_settings=ModelSettings(tool_choice="required"),
            output_type=Turn,
        )
        message = json.dumps(
            {"sections": sections[:100], "answer": answer, "start": not self.history},
            ensure_ascii=False,
        )
        result = asyncio.run(Runner.run(
            agent, [*self.history, {"role": "user", "content": message}], max_turns=6
        ))
        turn = result.final_output_as(Turn, raise_if_incorrect_type=True)
        sources = [retrieved[key] for key in dict.fromkeys(turn.citations) if key in retrieved]
        self.history = result.to_input_list()
        return turn, sources or list(retrieved.values())
