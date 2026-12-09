"""
Gera web/static/web/og-conexao-coral.png: a imagem de prévia (Open Graph, 1200x630)
que o WhatsApp e as redes mostram ao compartilhar um link da Conexão Coral.

O WhatsApp não exibe SVG, por isso o emblema é redesenhado aqui em PNG.
Uso: python scripts/gerar_imagem_og.py [caminho/da/fonte-negrito.ttf]
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PRETO, BRANCO, VERMELHO, CINZA = "#0B0B0B", "#FFFFFF", "#E30613", "#BDBDBD"
LARGURA, ALTURA = 1200, 630
DESTINO = Path(__file__).resolve().parent.parent / "web" / "static" / "web" / "og-conexao-coral.png"
FONTES = [
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]


def fonte(tamanho: int, caminho: str | None) -> ImageFont.FreeTypeFont:
    for opcao in ([caminho] if caminho else []) + FONTES:
        if opcao and Path(opcao).exists():
            return ImageFont.truetype(opcao, tamanho)
    raise SystemExit("Nenhuma fonte TTF encontrada: informe o caminho de uma fonte em negrito.")


def emblema(tamanho: int) -> Image.Image:
    """O emblema do app (emblema.svg): aro preto, aro branco e faixas preto → branco → vermelho."""
    escala = 4  # desenha grande e reduz, para bordas suaves
    t = tamanho * escala
    img = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = t / 100
    d.ellipse((0, 0, t, t), fill=PRETO)
    d.ellipse((5 * u, 5 * u, 95 * u, 95 * u), fill=BRANCO)
    faixas = Image.new("RGBA", (t, t), BRANCO)
    df = ImageDraw.Draw(faixas)
    df.rectangle((0, 0, t, 30 * u), fill=PRETO)
    df.rectangle((0, 70 * u, t, t), fill=VERMELHO)
    mascara = Image.new("L", (t, t), 0)
    ImageDraw.Draw(mascara).ellipse((10 * u, 10 * u, 90 * u, 90 * u), fill=255)
    img.paste(faixas, (0, 0), mascara)
    return img.resize((tamanho, tamanho), Image.LANCZOS)


def main() -> None:
    caminho = sys.argv[1] if len(sys.argv) > 1 else None
    img = Image.new("RGB", (LARGURA, ALTURA), PRETO)
    d = ImageDraw.Draw(img)
    # Faixa do uniforme na base: preto → branco → vermelho (o preto nunca encosta no vermelho).
    d.rectangle((0, ALTURA - 54, LARGURA, ALTURA - 28), fill=BRANCO)
    d.rectangle((0, ALTURA - 28, LARGURA, ALTURA), fill=VERMELHO)
    img.paste(emblema(220), (90, 175), emblema(220))
    d.text((360, 200), "Conexão Coral", font=fonte(88, caminho), fill=BRANCO)
    d.text((364, 315), "A Nação Tricolor conectada", font=fonte(40, caminho), fill=CINZA)
    d.text((364, 377), "Consulados · Eventos · Bolão · Carona", font=fonte(32, caminho), fill=CINZA)
    img.save(DESTINO, optimize=True)
    print(f"Imagem salva em {DESTINO}")


if __name__ == "__main__":
    main()
