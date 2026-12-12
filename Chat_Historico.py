"""Funções para manter o contexto da conversa durante a sessão atual.

Este módulo não salva nada em disco e não depende de banco de dados. Quando a
persistência existir, as funções de leitura e gravação podem ficar na camada
que chama estas funções.
"""

LimiteTurnos = 5

def adicionar_turno(historico, pergunta, resposta):
    """Adiciona um turno de conversa (pergunta e resposta) ao histórico."""
    historico.append({"papel": "usuario", "conteudo": pergunta})
    historico.append({"papel": "assistente", "conteudo": resposta})

def VerificadorLimiteTurnos(historico, limite_turnos):
    """Verifica se o histórico excede o limite de turnos e remove os mais antigos."""
    if limite_turnos is not None and len(historico) > limite_turnos:
        historico[:] = historico[-limite_turnos * 2:]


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
    """Monta o prompt com o contexto anterior e a nova pergunta do usuário."""
    papeis = {
        "usuario": "Usuário",
        "assistente": "Assistente",
    }

    linhas = [system_prompt]
    for mensagem in historico:
        papel = papeis[mensagem["papel"]]
        linhas.append(f"{papel}: {mensagem['conteudo']}")

    linhas.append(f"Usuário: {pergunta_atual}")
    linhas.append("Assistente:")
    return "\n\n".join(linhas)
