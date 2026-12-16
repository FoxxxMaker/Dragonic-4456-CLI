"""Functions for maintaining conversation context during the current session.

This module does not write to disk or require a database. When
persistence is available, reading and writing can be handled by the layer
that calls these functions.
"""


def adicionar_turno(historico, pergunta, resposta):
    """Add a conversation turn (question and answer) to the history."""
    historico.extend((
        {"papel": "usuario", "conteudo": pergunta},
        {"papel": "assistente", "conteudo": resposta},
    ))


def VerificadorLimiteTurnos(historico, limite_turnos):
    """Remove the oldest turns when history exceeds the turn limit."""
    if limite_turnos is None:
        return
    if limite_turnos <= 0:
        historico.clear()
        return

    if len(historico) <= limite_turnos * 2:
        return
    # Old backups may contain orphaned messages. When trimming history,
    # keep only complete turns so questions and answers remain together.
    pares = []
    indice = 0
    while indice < len(historico) - 1:
        if (
            historico[indice].get("papel") == "usuario"
            and historico[indice + 1].get("papel") == "assistente"
        ):
            pares.append((historico[indice], historico[indice + 1]))
            indice += 2
        else:
            indice += 1
    pares = pares[-limite_turnos:]
    historico[:] = [mensagem for par in pares for mensagem in par]


def criar_historico():
    """Create an empty message list for a new chat."""
    return []


def adicionar_mensagem(historico, papel, conteudo, limite_mensagens):
    """Add a message and retain only the specified number of messages."""
    if limite_mensagens == 0:
        historico.clear()
        return
    historico.append({"papel": papel, "conteudo": conteudo})

    if limite_mensagens is not None:
        del historico[:-limite_mensagens]


def montar_prompt(system_prompt, historico, pergunta_atual):
    papeis = {
        "usuario": "User",
        "assistente": "Assistant"
    }

    linhas = [system_prompt]

    for mensagem in historico:
        papel = papeis[mensagem["papel"]]
        linhas.append(f"{papel}: {mensagem['conteudo']}")

    linhas.append(f"User: {pergunta_atual}")
    linhas.append("Assistant:")

    return "\n\n".join(linhas)

def montar_mensagens(system_prompt, historico, pergunta_atual):
    """Convert history into structured messages."""

    papeis = {
        "usuario": "user",
        "assistente": "assistant"
    }

    mensagens = [
        {"role": "system", "content": system_prompt}
    ]

    for mensagem in historico:
        mensagens.append({
            "role": papeis[mensagem["papel"]],
            "content": mensagem["conteudo"]
        })

    mensagens.append({
        "role": "user",
        "content": pergunta_atual
    })

    return mensagens
