"""Funções para manter o contexto da conversa durante a sessão atual.

Este módulo não salva nada em disco e não depende de banco de dados. Quando a
persistência existir, as funções de leitura e gravação podem ficar na camada
que chama estas funções.
"""


def adicionar_turno(historico, pergunta, resposta):
    """Adiciona um turno de conversa (pergunta e resposta) ao histórico."""
    historico.extend((
        {"papel": "usuario", "conteudo": pergunta},
        {"papel": "assistente", "conteudo": resposta},
    ))


def VerificadorLimiteTurnos(historico, limite_turnos):
    """Verifica se o histórico excede o limite de turnos e remove os mais antigos."""
    if limite_turnos is None:
        return
    if limite_turnos <= 0:
        historico.clear()
        return

    if len(historico) <= limite_turnos * 2:
        return
    # Backups antigos podem conter mensagens órfãs. Quando for preciso limitar,
    # conserva somente turnos completos para não deixar pergunta/resposta partidas.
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
    """Cria uma lista vazia de mensagens para um novo chat."""
    return []


def adicionar_mensagem(historico, papel, conteudo, limite_mensagens):
    """Adiciona uma mensagem e mantém apenas o número de mensagens definido."""
    if limite_mensagens == 0:
        historico.clear()
        return
    historico.append({"papel": papel, "conteudo": conteudo})

    if limite_mensagens is not None:
        del historico[:-limite_mensagens]


def montar_prompt(system_prompt, historico, pergunta_atual):
    papeis = {
        "usuario": "Usuário",
        "assistente": "Assistente"
    }

    linhas = [system_prompt]

    for mensagem in historico:
        papel = papeis[mensagem["papel"]]
        linhas.append(f"{papel}: {mensagem['conteudo']}")

    linhas.append(f"Usuário: {pergunta_atual}")
    linhas.append("Assistente:")

    return "\n\n".join(linhas)

def montar_mensagens(system_prompt, historico, pergunta_atual):
    """Converte o histórico em mensagens estruturadas."""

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
