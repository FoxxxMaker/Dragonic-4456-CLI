import os
import time

def checar_tamanho(caminho):
    # O tamanho em disco não determina se o modelo cabe na memória.
    os.stat(caminho)
    for i in range(20):
        os.system("cls" if os.name == "nt" else "clear")
        print("carregando modelo" + "." * (i + 1))
        time.sleep(0.5)
    return True


def verificar_recursos(caminho, n_ctx, n_gpu_layers=0, saida=print):
    """Compara recursos disponíveis sem prometer que a carga caberá na memória."""
    import Diagnostico

    tamanho = os.stat(caminho).st_size
    ram = Diagnostico._memoria_total_bytes(disponivel=True)
    placas = Diagnostico._gpu_nvidia() or Diagnostico._gpu_sistema()

    def gib(valor):
        return f"{valor / 1024**3:.2f} GiB" if valor is not None else "não detectável"

    saida(f"Pré-carga: modelo {gib(tamanho)}; contexto {n_ctx} tokens; RAM disponível {gib(ram)}.")
    for placa in placas:
        saida(f"GPU {placa['nome']}: VRAM disponível {gib(placa.get('vram_disponivel_bytes'))}; "
              f"total {gib(placa.get('vram_bytes'))}.")
    if not placas:
        saida("VRAM não detectável.")
    alerta_ram = ram is not None and tamanho >= ram
    if alerta_ram:
        saida("Aviso: o arquivo do modelo alcança ou excede a RAM disponível; pode haver lentidão ou falha.")
    livres = [p['vram_disponivel_bytes'] for p in placas if p.get('vram_disponivel_bytes') is not None]
    alerta_vram = bool(n_gpu_layers and livres and tamanho >= max(livres))
    if alerta_vram:
        saida("Aviso: o modelo pode não caber inteiro na VRAM de uma GPU; o uso depende do offload.")
    saida("Estimativa preventiva, sem garantia: tamanho em disco não é consumo de memória. "
          "Contextos maiores aumentam o cache KV; buffers, arquitetura e offload também afetam RAM/VRAM.")
    return alerta_ram or alerta_vram
