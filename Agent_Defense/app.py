"""Desktop interface for an oral lab defense rehearsal."""

import argparse
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

from defense import Interview, load_fragments

ROOT = Path(__file__).resolve().parent


class DefenseApp:
    def __init__(self, root: tk.Tk, demo: bool):
        self.root = root
        self.demo = demo
        self.interview = None
        self.results = queue.Queue()
        root.title("Репетиция защиты")
        root.geometry("1080x690")
        root.minsize(770, 520)
        root.configure(bg="#eef2f6")

        header = tk.Frame(root, bg="#16243a", padx=22, pady=16)
        header.pack(fill="x")
        tk.Label(header, text="Репетиция защиты", font=("TkDefaultFont", 21, "bold"),
                 bg="#16243a", fg="white").pack(side="left")
        tk.Label(header, text="Демонстрация · без API" if demo else "OpenAI Agents SDK",
                 bg="#16243a", fg="#b5caf0").pack(side="right")

        toolbar = ttk.Frame(root, padding=(18, 12))
        toolbar.pack(fill="x")
        self.load_button = ttk.Button(toolbar, text="Загрузить документы", command=self.choose)
        self.load_button.pack(side="left")
        self.status = tk.StringVar(value="Выберите методичку и отчёт в формате Markdown или TXT.")
        ttk.Label(toolbar, textvariable=self.status).pack(side="left", padx=12)

        body = ttk.Panedwindow(root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        main = ttk.Frame(body, padding=(0, 0, 10, 0))
        side = ttk.Frame(body, padding=(10, 0, 0, 0))
        body.add(main, weight=3)
        body.add(side, weight=2)

        self.dialog = self.panel(main, "Ход защиты", 12)
        ttk.Label(main, text="Ваш ответ").pack(anchor="w", pady=(10, 3))
        self.answer = tk.Text(main, height=4, wrap="word", font="TkDefaultFont")
        self.answer.pack(fill="x")
        self.send_button = ttk.Button(main, text="Отправить ответ", command=self.send, state="disabled")
        self.send_button.pack(anchor="e", pady=(8, 0))
        self.sources = self.panel(side, "Источники текущего хода", 10)
        self.topics_panel = self.panel(side, "Темы для повторения", 5)
        self.topics = []
        if demo:
            root.after(0, lambda: self.start(sorted((ROOT / "examples").glob("*.md"))))

    def panel(self, parent, title, height):
        ttk.Label(parent, text=title, font=("TkDefaultFont", 11, "bold")).pack(anchor="w", pady=(5, 5))
        widget = ScrolledText(parent, height=height, width=34, wrap="word",
                              state="disabled", font="TkDefaultFont", padx=10, pady=8,
                              bg="#ffffff", fg="#18283d", relief="flat")
        widget.pack(fill="both", expand=True)
        return widget

    def write(self, widget, value, replace=False):
        widget.configure(state="normal")
        if replace:
            widget.delete("1.0", "end")
        widget.insert("end", value)
        widget.see("1.0" if replace else "end")
        widget.configure(state="disabled")

    def choose(self):
        paths = filedialog.askopenfilenames(filetypes=[("Markdown и текст", "*.md *.txt")])
        if paths:
            self.start([Path(path) for path in paths])

    def start(self, paths):
        try:
            fragments = load_fragments(paths)
        except (OSError, UnicodeError) as error:
            self.status.set(f"Ошибка чтения: {error}")
            return
        if not fragments:
            self.status.set("В выбранных файлах нет текста для поиска.")
            return
        self.interview = Interview(fragments, self.demo)
        self.topics.clear()
        for widget in (self.dialog, self.sources, self.topics_panel):
            self.write(widget, "", replace=True)
        self.answer.delete("1.0", "end")
        self.request("")

    def send(self):
        answer = self.answer.get("1.0", "end").strip()
        if answer:
            self.request(answer)

    def request(self, answer):
        self.load_button.configure(state="disabled")
        self.send_button.configure(state="disabled")
        self.answer.configure(state="disabled")
        self.status.set("Подготовка вопроса и поиск по документам…")
        threading.Thread(target=self.work, args=(answer,), daemon=True).start()
        self.root.after(60, self.poll)

    def work(self, answer):
        try:
            self.results.put((answer, self.interview.run(answer), None))
        except Exception as error:
            self.results.put((answer, None, type(error).__name__))

    def poll(self):
        try:
            answer, result, error = self.results.get_nowait()
        except queue.Empty:
            self.root.after(60, self.poll)
            return
        self.load_button.configure(state="normal")
        self.answer.configure(state="normal")
        if error:
            if answer:
                self.send_button.configure(state="normal")
            self.status.set(f"Ошибка запуска ({error}). Проверьте SDK, ключ и доступ к API.")
            return
        self.send_button.configure(state="normal")
        self.answer.delete("1.0", "end")
        turn, sources = result
        if answer:
            self.write(self.dialog, f"Ваш ответ\n{answer}\n\n")
        if turn.feedback:
            self.write(self.dialog, f"Разбор\n{turn.feedback}\n\n")
        self.write(self.dialog, f"Вопрос\n{turn.question}\n\n")
        self.write(self.sources, "\n\n".join(
            f"[{item.id}] {item.file}, строка {item.line}\n{item.section}\n{item.text}"
            for item in sources
        ), replace=True)
        self.topics.extend(topic for topic in turn.topics if topic not in self.topics)
        self.write(self.topics_panel, "\n".join(f"• {topic}" for topic in self.topics), replace=True)
        self.status.set("Ожидаю ваш ответ.")


def main():
    parser = argparse.ArgumentParser(description="Репетиция защиты лабораторной работы")
    parser.add_argument("--demo", action="store_true", help="запустить локальную демонстрацию")
    args = parser.parse_args()
    if not args.demo and not os.getenv("OPENAI_API_KEY"):
        parser.error("задайте OPENAI_API_KEY или запустите с --demo")
    root = tk.Tk()
    DefenseApp(root, args.demo)
    root.mainloop()


if __name__ == "__main__":
    main()
