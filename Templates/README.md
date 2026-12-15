# Chat templates externos

Para `Models/modelo.gguf`, coloque o template UTF-8 em `Templates/modelo.jinja`.
O template integrado ao GGUF tem prioridade. Sem ambos, o prompt tradicional é preservado.
Use um template compatível com o modelo e com o Jinja2ChatFormatter do llama-cpp-python.
Arquivos vazios ou inválidos geram erro; não há substituição silenciosa por outro formato.
A contagem de tokens e a inferência compartilham o formatador, incluindo tokens especiais.
Templates que dependem de horário podem produzir prompts diferentes entre chamadas.
Os templates pessoais não são incluídos automaticamente no ZIP de distribuição.
