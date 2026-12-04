# letreiro

Legendas animadas estilo reel (palavra ativa destacada) a partir de um arquivo
SRT ou do JSON do WhisperX. Um único arquivo Python, sem dependências.

*English: word-by-word highlighted captions for vertical videos, generated from
SRT or WhisperX JSON. Single Python file, standard library only.*

## Requisitos

- Python 3.10 ou mais novo
- ffmpeg e ffprobe no PATH (somente para gravar a legenda no vídeo)

## Uso

Gerar um arquivo `.ass`:

```
python letreiro.py exemplo.srt
```

Gravar a legenda no vídeo:

```
python letreiro.py exemplo.srt --video entrada.mp4 -o saida.mp4
```

| Opção | Padrão | O que faz |
|---|---|---|
| `--max-words` | `3` | palavras por bloco |
| `--highlight` | `#FFD400` | cor da palavra ativa |
| `--font` | `Arial` | fonte instalada no sistema |
| `--size` | 8% do menor lado | tamanho da fonte |
| `--position` | `bottom` | `top`, `center` ou `bottom` |
| `--keep-case` | desligado | mantém maiúsculas e minúsculas originais |

Sem tempos por palavra (SRT), o tempo de cada palavra é estimado pelo tamanho
dela. Com o JSON do WhisperX alinhado, são usados os tempos reais.

## Testes

```
python -m unittest -v
```

## Licença

MIT
