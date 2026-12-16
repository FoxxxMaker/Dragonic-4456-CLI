"""Functions for maintaining conversation context during the current session.

This module does not write to disk or require a database. When
persistence is available, reading and writing can be handled by the layer
that calls these functions.
"""


def add_turn(history, question, response):
    """Add a conversation turn (question and answer) to the history."""
    history.extend((
        {"papel": "usuario", "conteudo": question},
        {"papel": "assistente", "conteudo": response},
    ))


def trim_history_turns(history, turn_limit):
    """Remove the oldest turns when history exceeds the turn limit."""
    if turn_limit is None:
        return
    if turn_limit <= 0:
        history.clear()
        return

    if len(history) <= turn_limit * 2:
        return
    # Old backups may contain orphaned messages. When trimming history,
    # keep only complete turns so questions and answers remain together.
    pairs = []
    index = 0
    while index < len(history) - 1:
        if (
            history[index].get("papel") == "usuario"
            and history[index + 1].get("papel") == "assistente"
        ):
            pairs.append((history[index], history[index + 1]))
            index += 2
        else:
            index += 1
    pairs = pairs[-turn_limit:]
    history[:] = [message for pair in pairs for message in pair]


def create_history():
    """Create an empty message list for a new chat."""
    return []


def add_message(history, role, content, message_limit):
    """Add a message and retain only the specified number of messages."""
    if message_limit == 0:
        history.clear()
        return
    history.append({"papel": role, "conteudo": content})

    if message_limit is not None:
        del history[:-message_limit]


def build_prompt(system_prompt, history, current_question):
    roles = {
        "usuario": "User",
        "assistente": "Assistant"
    }

    lines = [system_prompt]

    for message in history:
        role = roles[message["papel"]]
        lines.append(f"{role}: {message['conteudo']}")

    lines.append(f"User: {current_question}")
    lines.append("Assistant:")

    return "\n\n".join(lines)

def build_messages(system_prompt, history, current_question):
    """Convert history into structured messages."""

    roles = {
        "usuario": "user",
        "assistente": "assistant"
    }

    messages = [
        {"role": "system", "content": system_prompt}
    ]

    for message in history:
        messages.append({
            "role": roles[message["papel"]],
            "content": message["conteudo"]
        })

    messages.append({
        "role": "user",
        "content": current_question
    })

    return messages
