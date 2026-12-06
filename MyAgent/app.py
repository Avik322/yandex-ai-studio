import asyncio

import streamlit as st

from editor import ACTS, CAST, SKILLS, SPEECHES, TITLE, quote_sources, review, search_text

st.set_page_config(page_title="Редактор пьесы", layout="wide")
st.title("Редактор пьесы")
st.caption(TITLE)
chat, manuscript = st.columns([1.1, 1], gap="large")

with manuscript:
    paper, cast, search = st.tabs(["Рукопись", "Партитура ролей", "Поиск"])
    with paper:
        act = st.radio("Действие", range(1, len(ACTS) + 1), horizontal=True)
        with st.container(height=420):
            st.markdown(ACTS[act - 1])
    with cast:
        character = st.selectbox("Персонаж", CAST)
        for act in range(1, len(ACTS) + 1):
            lines = [p for p in SPEECHES if p.act == act and p.speaker == character]
            with st.expander(f"Действие {act} · реплик: {len(lines)}", expanded=act == 1):
                for passage in lines:
                    st.caption(passage.source)
                    st.write(passage.text)
    with search:
        query = st.text_input("Найти реплику", placeholder="аванс, торги, сад")
        if query:
            st.markdown(search_text(query))

with chat:
    st.subheader("Редакторский стол")
    mode = st.selectbox("Метод разбора", ["Свободный разбор", *SKILLS])
    history = st.session_state.setdefault("history", [])
    evidence = st.session_state.setdefault("evidence", {})

    def show_answer(answer, calls):
        st.markdown(answer)
        with st.expander("Источники и инструменты"):
            st.write("Вызовы агента", " → ".join(calls) or "Инструменты не вызывались")
            for quote, sources in quote_sources(answer):
                st.write(f"«{quote}» — {sources}")

    for i, item in enumerate(history):
        with st.chat_message(item["role"]):
            if item["role"] == "assistant":
                show_answer(item["content"], evidence.get(i, []))
            else:
                st.markdown(item["content"])
    prompt = st.chat_input("Задайте вопрос о пьесе")
    if prompt:
        message = {"role": "user", "content": prompt}
        st.chat_message("user").markdown(prompt)
        try:
            with st.spinner("Редактор сверяется с рукописью…"):
                answer, calls = asyncio.run(review([*history, message], mode))
        except ValueError as error:
            st.error(str(error))
        except Exception as error:
            st.error(f"Запрос не завершён ({type(error).__name__}). Проверьте доступ к модели и повторите.")
        else:
            history.extend([message, {"role": "assistant", "content": answer}])
            evidence[len(history) - 1] = calls
            with st.chat_message("assistant"):
                show_answer(answer, calls)
