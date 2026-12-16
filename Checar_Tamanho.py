import os
import time

def checar_tamanho(caminho):
    # File size on disk does not determine whether the model fits in memory.
    os.stat(caminho)
    for i in range(20):
        os.system("cls" if os.name == "nt" else "clear")
        print("loading model" + "." * (i + 1))
        time.sleep(0.5)
    return True


def verificar_recursos(caminho, n_ctx, n_gpu_layers=0, saida=print):
    """Compare available resources without guaranteeing the model will fit in memory."""
    import Diagnostico

    tamanho = os.stat(caminho).st_size
    ram = Diagnostico._memoria_total_bytes(disponivel=True)
    placas = Diagnostico._gpu_nvidia() or Diagnostico._gpu_sistema()

    def gib(valor):
        return f"{valor / 1024**3:.2f} GiB" if valor is not None else "not detected"

    saida(f"Pre-load: model {gib(tamanho)}; context {n_ctx} tokens; available RAM {gib(ram)}.")
    for placa in placas:
        saida(f"GPU {placa['nome']}: available VRAM {gib(placa.get('vram_disponivel_bytes'))}; "
              f"total {gib(placa.get('vram_bytes'))}.")
    if not placas:
        saida("VRAM not detected.")
    alerta_ram = ram is not None and tamanho >= ram
    if alerta_ram:
        saida("Warning: the model file meets or exceeds available RAM; loading may be slow or fail.")
    livres = [p['vram_disponivel_bytes'] for p in placas if p.get('vram_disponivel_bytes') is not None]
    alerta_vram = bool(n_gpu_layers and livres and tamanho >= max(livres))
    if alerta_vram:
        saida("Warning: the model may not fit entirely in a GPU's VRAM; usage depends on offloading.")
    saida("Preliminary estimate, not a guarantee: file size is not memory consumption. "
          "Larger contexts increase the KV cache; buffers, architecture, and offloading also affect RAM/VRAM.")
    return alerta_ram or alerta_vram
