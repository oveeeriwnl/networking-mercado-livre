# Revisão da branch de entrega

Esta branch conserva o [commit inicial do projeto](https://github.com/oveeeriwnl/networking-mercado-livre/commit/0260663eaebe3eae1ae627b5e9522e47e464c1cf) com a identidade original e acrescenta um commit de consolidação a partir de [`2c5c027`](https://github.com/oveeeriwnl/networking-mercado-livre/tree/2c5c0272cce6e09de5252a49fa96e309c8bb051c). O novo commit registra a preparação desta entrega, não a autoria das alterações anteriores.

- **Histórico de desenvolvimento:** [commits da `main`](https://github.com/oveeeriwnl/networking-mercado-livre/commits/main/). É ali que a banca deve conferir a sequência de commits e os marcos da implementação.
- **O que mudou nesta cópia:** a abertura do README e este registro. Código, scripts, topologias e evidências seguem a revisão de origem. Não houve novo ensaio em IOS nesta branch.
- **Como reproduzir:** [README](../README.md#reproduzir-a-parte-1-do-lab-à-evidência) · [guia do CML](GUIA-BANCA-CML.md) · [prints, logs e configurações](evidencias/README.md).
- **Revisões fixadas nos guias:** os SHAs dos ensaios continuam no histórico da `main`. Para trabalhar com um SHA desses, use clone normal, sem `--single-branch`, ou busque a `main` explicitamente. A branch de revisão não substitui esses SHAs.

Para examinar esta versão sem mudar o seu clone atual:

```bash
git clone --branch entrega-revisao https://github.com/oveeeriwnl/networking-mercado-livre.git atlas-entrega-revisao
cd atlas-entrega-revisao
git log --oneline
git diff 2c5c0272cce6e09de5252a49fa96e309c8bb051c HEAD --stat
```

O diff deve listar somente `README.md` e `docs/REVISAO-ENTREGA.md`.
