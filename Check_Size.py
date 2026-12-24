from i18n import tr
import os
import sys
import time

def check_size(path):
    # File size on disk does not determine whether the model fits in memory.
    os.stat(path)
    for i in range(20):
        if sys.stdout.isatty():
            os.system("cls" if os.name == "nt" else "clear")
        print(tr("loading model") + "." * (i + 1))
        time.sleep(0.5)
    return True


def check_resources(path, n_ctx, n_gpu_layers=0, output=print):
    """Compare available resources without guaranteeing the model will fit in memory."""
    import Diagnostics

    size = os.stat(path).st_size
    ram = Diagnostics._memory_bytes(available=True)
    gpus = Diagnostics._gpu_nvidia() or Diagnostics._system_gpus()

    def gib(value):
        return f"{value / 1024**3:.2f} GiB" if value is not None else tr("not detected")

    output(tr("Pre-load: model {size}; context {context} tokens; available RAM {ram}.").format(
        size=gib(size), context=n_ctx, ram=gib(ram)
    ))
    for gpu_info in gpus:
        output(tr("GPU {name}: available VRAM {available}; total {total}.").format(
            name=gpu_info["nome"], available=gib(gpu_info.get("vram_disponivel_bytes")),
            total=gib(gpu_info.get("vram_bytes"))
        ))
    if not gpus:
        output(tr("VRAM not detected."))
    ram_warning = ram is not None and size >= ram
    if ram_warning:
        output(tr("Warning: the model file meets or exceeds available RAM; loading may be slow or fail."))
    free_values = [p['vram_disponivel_bytes'] for p in gpus if p.get('vram_disponivel_bytes') is not None]
    vram_warning = bool(n_gpu_layers and free_values and size >= max(free_values))
    if vram_warning:
        output(tr("Warning: the model may not fit entirely in a GPU's VRAM; usage depends on offloading."))
    output(tr("Preliminary estimate, not a guarantee: file size is not memory consumption. "
          "Larger contexts increase the KV cache; buffers, architecture, and offloading also affect RAM/VRAM."))
    return ram_warning or vram_warning
