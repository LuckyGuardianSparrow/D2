import os
import sys
import json
import time
import hashlib
from pathlib import Path
from typing import Optional

PASTA_PADRAO = r"D:\Jogos\Diablo2"
NOME_SUBPASTA_FRAGMENTOS = "fragmentado"
LIMITE_TAMANHO_MB = 100
TAMANHO_FRAGMENTO_MB = 25


class FragmentadorArquivos:
    METADATA_SUFFIX = ".metadata.json"

    def __init__(self, tamanho_fragmento_mb: int = TAMANHO_FRAGMENTO_MB):
        self.tamanho_fragmento = tamanho_fragmento_mb * 1024 * 1024

    def _limpar_fragmentos_anteriores(self, arquivo_metadata: Path, diretorio_saida: Path) -> None:
        if not arquivo_metadata.is_file():
            return

        try:
            with open(arquivo_metadata, "r", encoding="utf-8") as f_meta:
                metadata_antigo = json.load(f_meta)

            for frag_info in metadata_antigo.get("fragmentos", []):
                nome_antigo = frag_info.get("nome")
                if not nome_antigo:
                    continue
                caminho_antigo = diretorio_saida / nome_antigo
                if caminho_antigo.is_file():
                    caminho_antigo.unlink()
        except (OSError, ValueError):
            pass

    def fragmentar(
        self,
        caminho_arquivo: str,
        diretorio_saida: Optional[str] = None,
        caminho_relativo: Optional[str] = None,
    ) -> bool:
        try:
            arquivo = Path(caminho_arquivo)

            if not arquivo.is_file():
                print(f"[ERRO] Arquivo não encontrado: '{caminho_arquivo}'")
                return False

            destino = Path(diretorio_saida) if diretorio_saida else arquivo.parent
            destino.mkdir(parents=True, exist_ok=True)

            arquivo_metadata = destino / f"{arquivo.name}{self.METADATA_SUFFIX}"
            self._limpar_fragmentos_anteriores(arquivo_metadata, destino)

            tamanho_total = arquivo.stat().st_size
            nome_base = arquivo.stem
            extensao = arquivo.suffix
            num_fragmentos = (tamanho_total + self.tamanho_fragmento - 1) // self.tamanho_fragmento

            print(f"\n[FRAGMENTANDO] {arquivo.name}")
            print(f"  Origem: {arquivo}")
            print(f"  Destino: {destino}")
            print(f"  Tamanho total: {self._formatar_bytes(tamanho_total)}")
            print(f"  Fragmentos previstos: {num_fragmentos} ({self._formatar_bytes(self.tamanho_fragmento)} cada)")

            fragmentos_info = []
            numero_fragmento = 1

            with open(arquivo, "rb") as f_original:
                while True:
                    dados = f_original.read(self.tamanho_fragmento)
                    if not dados:
                        break

                    nome_fragmento = f"{nome_base}{numero_fragmento}{extensao}"
                    caminho_fragmento = destino / nome_fragmento

                    with open(caminho_fragmento, "wb") as f_fragmento:
                        f_fragmento.write(dados)

                    tamanho_fragmento = len(dados)
                    fragmentos_info.append({
                        "numero": numero_fragmento,
                        "nome": nome_fragmento,
                        "tamanho": tamanho_fragmento,
                        "hash": self._calcular_hash_simples(dados),
                    })

                    print(
                        f"  [OK] Fragmento {numero_fragmento}/{num_fragmentos}: "
                        f"{nome_fragmento} ({self._formatar_bytes(tamanho_fragmento)})"
                    )
                    numero_fragmento += 1

            metadata = {
                "arquivo_original": arquivo.name,
                "caminho_relativo": caminho_relativo if caminho_relativo else arquivo.name,
                "tamanho_original": tamanho_total,
                "tamanho_fragmento": self.tamanho_fragmento,
                "numero_fragmentos": num_fragmentos,
                "fragmentos": fragmentos_info,
                "hash_original": self._calcular_hash_arquivo(arquivo),
            }

            with open(arquivo_metadata, "w", encoding="utf-8") as f_meta:
                json.dump(metadata, f_meta, indent=2, ensure_ascii=False)

            print(f"  [OK] Metadados salvos: {arquivo_metadata.name}")
            return True

        except Exception as erro:
            print(f"[ERRO] Falha ao fragmentar '{caminho_arquivo}': {erro}")
            return False

    def fragmentar_pasta(
        self,
        pasta_base: str = PASTA_PADRAO,
        limite_mb: int = LIMITE_TAMANHO_MB,
    ) -> None:
        base_path = Path(pasta_base)

        if not base_path.is_dir():
            print(f"[ERRO] Pasta não encontrada: {base_path}")
            return

        base_resolvida = base_path.resolve()
        destino_resolvido = (base_resolvida / NOME_SUBPASTA_FRAGMENTOS).resolve()
        limite_bytes = limite_mb * 1024 * 1024

        print("=" * 70)
        print("FRAGMENTAÇÃO / REFRAGMENTAÇÃO EM LOTE")
        print("=" * 70)
        print(f"Pasta do jogo:    {base_resolvida}")
        print(f"Pasta fragmentos: {destino_resolvido}")
        print(f"Critério:         Arquivos maiores que {limite_mb} MB")
        print(f"Tamanho bloco:    {self._formatar_bytes(self.tamanho_fragmento)}")
        print("=" * 70)

        arquivos_elegiveis = []
        ignorados_tamanho = 0

        for raiz, subpastas, arquivos in os.walk(base_resolvida):
            raiz_path = Path(raiz)
            subpastas_filtradas = []
            for nome in sorted(subpastas, key=str.lower):
                sub_resolvida = (raiz_path / nome).resolve()
                if sub_resolvida != destino_resolvido and destino_resolvido not in sub_resolvida.parents:
                    subpastas_filtradas.append(nome)
            subpastas[:] = subpastas_filtradas

            for nome_arquivo in sorted(arquivos, key=str.lower):
                if nome_arquivo.endswith(self.METADATA_SUFFIX):
                    continue

                caminho_completo = raiz_path / nome_arquivo
                try:
                    tamanho = caminho_completo.stat().st_size
                except OSError as erro:
                    print(f"[AVISO] Não foi possível ler '{caminho_completo}': {erro}")
                    continue

                if tamanho > limite_bytes:
                    arquivos_elegiveis.append((caminho_completo, tamanho))
                else:
                    ignorados_tamanho += 1

        if not arquivos_elegiveis:
            print(f"\n[INFO] Nenhum arquivo maior que {limite_mb} MB encontrado em '{base_resolvida}'.")
            return

        print(f"\n[INFO] Arquivos encontrados acima de {limite_mb} MB: {len(arquivos_elegiveis)}")
        for idx, (arq, tam) in enumerate(arquivos_elegiveis, start=1):
            print(f"  {idx}. {arq.relative_to(base_resolvida)} ({self._formatar_bytes(tam)})")

        inicio = time.time()
        sucessos = 0
        falhas = 0
        lista_falhas = []

        for idx, (arquivo, _) in enumerate(arquivos_elegiveis, start=1):
            print("\n" + "-" * 70)
            print(f"Processando arquivo {idx}/{len(arquivos_elegiveis)}")
            relativo_arquivo = arquivo.relative_to(base_resolvida)
            destino_final = destino_resolvido / relativo_arquivo.parent

            if self.fragmentar(
                str(arquivo),
                str(destino_final),
                caminho_relativo=relativo_arquivo.as_posix(),
            ):
                sucessos += 1
            else:
                falhas += 1
                lista_falhas.append(str(arquivo))

        duracao = time.time() - inicio
        minutos = int(duracao // 60)
        segundos = int(duracao % 60)

        print("\n" + "=" * 70)
        print("RESUMO DA FRAGMENTAÇÃO")
        print("=" * 70)
        print(f"Arquivos fragmentados com sucesso: {sucessos}")
        print(f"Arquivos ignorados (menores ou iguais a {limite_mb} MB): {ignorados_tamanho}")
        print(f"Falhas: {falhas}")
        print(f"Tempo total: {minutos} min {segundos} s")
        if lista_falhas:
            print("Arquivos com falha:")
            for item in lista_falhas:
                print(f"  - {item}")
        print("=" * 70)

    def desfragmentar(
        self,
        caminho_metadata: str,
        diretorio_saida: Optional[str] = None,
        nome_novo: Optional[str] = None,
    ) -> bool:
        try:
            arquivo_metadata = Path(caminho_metadata)

            if not arquivo_metadata.is_file():
                print(f"[ERRO] Arquivo de metadados não encontrado: '{caminho_metadata}'")
                return False

            with open(arquivo_metadata, "r", encoding="utf-8") as f_meta:
                metadata = json.load(f_meta)

            destino = Path(diretorio_saida) if diretorio_saida else arquivo_metadata.parent
            destino.mkdir(parents=True, exist_ok=True)

            nome_final = nome_novo if nome_novo else metadata["arquivo_original"]
            caminho_saida = destino / nome_final
            diretorio_origem = arquivo_metadata.parent

            print(f"\n[DESFRAGMENTANDO] {metadata['arquivo_original']}")
            print(f"  Metadados: {arquivo_metadata.name}")
            print(f"  Tamanho esperado: {self._formatar_bytes(metadata['tamanho_original'])}")
            print(f"  Total de fragmentos: {metadata['numero_fragmentos']}")
            print(f"  Destino: {caminho_saida}")

            for frag_info in metadata["fragmentos"]:
                caminho_fragmento = diretorio_origem / frag_info["nome"]
                if not caminho_fragmento.is_file():
                    print(f"  [ERRO] Fragmento ausente: {frag_info['nome']}")
                    return False

            with open(caminho_saida, "wb") as f_saida:
                for i, frag_info in enumerate(metadata["fragmentos"], start=1):
                    caminho_fragmento = diretorio_origem / frag_info["nome"]
                    with open(caminho_fragmento, "rb") as f_fragmento:
                        f_saida.write(f_fragmento.read())
                    print(f"  [OK] Fragmento {i}/{metadata['numero_fragmentos']}: {frag_info['nome']}")

            tamanho_final = caminho_saida.stat().st_size
            if tamanho_final != metadata["tamanho_original"]:
                print(
                    f"  [ERRO] Tamanho final ({self._formatar_bytes(tamanho_final)}) "
                    f"difere do esperado ({self._formatar_bytes(metadata['tamanho_original'])})"
                )
                return False

            hash_final = self._calcular_hash_arquivo(caminho_saida)
            if hash_final == metadata.get("hash_original"):
                print("  [OK] Hash SHA-256 validado com sucesso.")
            else:
                print("  [ERRO] Hash SHA-256 diferente do original.")
                return False

            return True

        except Exception as erro:
            print(f"[ERRO] Falha durante desfragmentação: {erro}")
            return False

    def desfragmentar_pasta(self, pasta_base: str = PASTA_PADRAO) -> None:
        base_path = Path(pasta_base)

        if not base_path.is_dir():
            print(f"[ERRO] Pasta não encontrada: {base_path}")
            return

        base_resolvida = base_path.resolve()
        pasta_fragmentados = (base_resolvida / NOME_SUBPASTA_FRAGMENTOS).resolve()

        if not pasta_fragmentados.is_dir():
            print(f"[ERRO] Subpasta de fragmentos não encontrada: {pasta_fragmentados}")
            return

        print("=" * 70)
        print("DESFRAGMENTAÇÃO (RECOMBINAÇÃO) EM LOTE")
        print("=" * 70)
        print(f"Pasta de fragmentos: {pasta_fragmentados}")
        print(f"Pasta de destino:    {base_resolvida}")
        print("=" * 70)

        arquivos_meta = []
        for raiz, subpastas, arquivos in os.walk(pasta_fragmentados):
            subpastas[:] = sorted(subpastas, key=str.lower)
            raiz_path = Path(raiz)
            for nome_arquivo in sorted(arquivos, key=str.lower):
                if nome_arquivo.endswith(self.METADATA_SUFFIX):
                    arquivos_meta.append(raiz_path / nome_arquivo)

        if not arquivos_meta:
            print(f"\n[INFO] Nenhum arquivo '{self.METADATA_SUFFIX}' encontrado em '{pasta_fragmentados}'.")
            return

        print(f"\n[INFO] Conjuntos encontrados para recombinar: {len(arquivos_meta)}")
        for idx, meta in enumerate(arquivos_meta, start=1):
            print(f"  {idx}. {meta.relative_to(pasta_fragmentados)}")

        inicio = time.time()
        sucessos = 0
        falhas = 0
        lista_falhas = []

        for idx, arquivo_meta in enumerate(arquivos_meta, start=1):
            print("\n" + "-" * 70)
            print(f"Recombinando conjunto {idx}/{len(arquivos_meta)}")

            try:
                with open(arquivo_meta, "r", encoding="utf-8") as f_meta:
                    dados_meta = json.load(f_meta)
            except (OSError, ValueError) as erro:
                print(f"[ERRO] Não foi possível ler '{arquivo_meta}': {erro}")
                falhas += 1
                lista_falhas.append(str(arquivo_meta))
                continue

            caminho_relativo = dados_meta.get("caminho_relativo")
            if caminho_relativo:
                destino_arquivo = base_resolvida / Path(caminho_relativo)
                destino_final = destino_arquivo.parent
                nome_final = destino_arquivo.name
            else:
                relativo_pai = arquivo_meta.parent.relative_to(pasta_fragmentados)
                destino_final = base_resolvida / relativo_pai
                nome_final = dados_meta.get("arquivo_original")

            if self.desfragmentar(str(arquivo_meta), str(destino_final), nome_final):
                sucessos += 1
            else:
                falhas += 1
                lista_falhas.append(str(arquivo_meta))

        duracao = time.time() - inicio
        minutos = int(duracao // 60)
        segundos = int(duracao % 60)

        print("\n" + "=" * 70)
        print("RESUMO DA DESFRAGMENTAÇÃO")
        print("=" * 70)
        print(f"Arquivos recombinados com sucesso: {sucessos}")
        print(f"Falhas: {falhas}")
        print(f"Tempo total: {minutos} min {segundos} s")
        if lista_falhas:
            print("Conjuntos com falha:")
            for item in lista_falhas:
                print(f"  - {item}")
        print("=" * 70)

    @staticmethod
    def _formatar_bytes(bytes_val: float) -> str:
        for unidade in ["B", "KB", "MB", "GB", "TB"]:
            if bytes_val < 1024.0:
                return f"{bytes_val:.2f} {unidade}"
            bytes_val /= 1024.0
        return f"{bytes_val:.2f} PB"

    @staticmethod
    def _calcular_hash_simples(dados: bytes) -> str:
        return hashlib.sha256(dados).hexdigest()[:16]

    @staticmethod
    def _calcular_hash_arquivo(caminho_arquivo: Path) -> str:
        sha256_hash = hashlib.sha256()
        with open(caminho_arquivo, "rb") as f:
            for bloco in iter(lambda: f.read(1024 * 1024), b""):
                sha256_hash.update(bloco)
        return sha256_hash.hexdigest()


def menu_interativo():
    print("=" * 70)
    print("GERENCIADOR DE FRAGMENTAÇÃO EM LOTE")
    print("=" * 70)
    print("  [1] Fragmentar / Refragmentar em massa (arquivos maiores que 100 MB)")
    print("  [2] Desfragmentar / Recombinar em massa (para os caminhos originais)")

    while True:
        opcao = input("Escolha uma opção [1/2]: ").strip()
        if opcao in ("1", "2"):
            break
        print("[AVISO] Opção inválida. Digite 1 ou 2.")

    entrada_pasta = input(f"Pasta do jogo [Enter para '{PASTA_PADRAO}']: ").strip()
    pasta_escolhida = entrada_pasta.strip('"').strip("'") if entrada_pasta else PASTA_PADRAO

    fragmentador = FragmentadorArquivos(tamanho_fragmento_mb=TAMANHO_FRAGMENTO_MB)
    if opcao == "1":
        fragmentador.fragmentar_pasta(pasta_base=pasta_escolhida)
    else:
        fragmentador.desfragmentar_pasta(pasta_base=pasta_escolhida)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        comando = sys.argv[1].lower()
        pasta_arg = sys.argv[2] if len(sys.argv) > 2 else PASTA_PADRAO
        frag = FragmentadorArquivos(tamanho_fragmento_mb=TAMANHO_FRAGMENTO_MB)

        if comando == "fragmentar":
            frag.fragmentar_pasta(pasta_base=pasta_arg)
        elif comando == "desfragmentar":
            frag.desfragmentar_pasta(pasta_base=pasta_arg)
        else:
            print("Uso:")
            print("  python fragmentador_lote.py")
            print('  python fragmentador_lote.py fragmentar "D:\\Jogos\\Diablo2"')
            print('  python fragmentador_lote.py desfragmentar "D:\\Jogos\\Diablo2"')
    else:
        menu_interativo()