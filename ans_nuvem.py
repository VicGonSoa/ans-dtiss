"""ANS D-TISS na nuvem (GitHub Actions): mesma lógica e mesmo formato de pipeline/fontes_extra.py ans().

Para cada UF x mês grava em ./saida:
  cons_<UF>_<AAAAMM>.parquet   eventos por CBO x município do prestador x município do paciente x modalidade
  proc_<UF>_<AAAAMM>.parquet   procedimentos por CBO x município x código TUSS
  plano_<UF>_<AAAAMM>.parquet  preço por plano nos procedimentos-marcadores
Pula os meses listados em feitos.txt (já coletados no computador do Victor).

  python ans_nuvem.py --ano 2018 --ufs "SP"
"""
import argparse, shutil, time, unicodedata, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow.parquet as pq
import requests

AQUI = Path(__file__).resolve().parent
OUT, TMP = AQUI / "saida", AQUI / "tmp"
UA = {"User-Agent": "Mozilla/5.0 (pesquisa academica)"}
UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def baixar(url, destino, tentativas=4):
    for k in range(tentativas):
        try:
            with requests.get(url, headers=UA, stream=True, timeout=300) as r:
                if r.status_code == 404:
                    return False
                r.raise_for_status()
                with open(destino, "wb") as f:
                    for b in r.iter_content(1 << 20):
                        f.write(b)
            return True
        except Exception as e:
            log("falha download", url, e); time.sleep(30 * (k + 1))
    return False


def zst(df, arq):
    df.to_parquet(arq, compression="zstd", compression_level=19, index=False)


def marca_tuss():
    mk = pd.read_csv(AQUI / "marcadores_subarea.csv")
    tuss = pd.read_csv(AQUI / "tuss_procedimentos.csv", dtype=str)
    nome = tuss.nome_tuss.map(lambda t: unicodedata.normalize("NFKD", str(t).lower()).encode("ascii", "ignore").decode())
    cods = set()
    for rx in mk[mk.fonte == "tuss"].regex:
        cods |= set(tuss.proc[nome.str.contains(rx.replace("(", "(?:"), regex=True, na=False)])
    return cods


def ans(ano, ufs):
    OUT.mkdir(parents=True, exist_ok=True)
    T = TMP / f"ans{ano}"; T.mkdir(parents=True, exist_ok=True)
    base = f"https://dadosabertos.ans.gov.br/FTP/PDA/TISS/AMBULATORIAL/{ano}"
    feitos = set((AQUI / "feitos.txt").read_text().split()) if (AQUI / "feitos.txt").exists() else set()
    MARCA = marca_tuss()

    def pronto(tag):
        pr = OUT / f"proc_{tag}.parquet"
        return tag in feitos or ((OUT / f"cons_{tag}.parquet").exists() and pr.exists() and "modalidade" in pq.read_schema(pr).names)

    def obter(uf, tag):
        arqs = {}
        for t in ("CONS", "DET"):
            z = T / f"{tag}_{t}.zip"
            if not baixar(f"{base}/{uf}/{tag}_AMB_{t}.zip", z):
                break
            with zipfile.ZipFile(z) as zf:
                nome = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
                zf.extract(nome, T)
                arqs[t] = T / nome
            z.unlink()
        return arqs

    fila = [(uf, f"{uf}_{ano}{m:02d}") for uf in ufs for m in range(1, 13)]
    fila = [x for x in fila if not pronto(x[1])]
    log(f"{ano} {' '.join(ufs)}: {len(fila)} meses a fazer")
    ex = ThreadPoolExecutor(1)
    prox = ex.submit(obter, *fila[0]) if fila else None
    for i, (uf, tag) in enumerate(fila):
        arqs = prox.result()
        prox = ex.submit(obter, *fila[i + 1]) if i + 1 < len(fila) else None
        if len(arqs) < 2:
            log("sem arquivo", tag); continue
        cab = {t: set(open(arqs[t], encoding="latin1").readline().strip().replace('"', "").split(";")) for t in arqs}
        vl_c = "TRY_CAST(REPLACE(VL_EVENTO_PAGO, ',', '.') AS DOUBLE)" if "VL_EVENTO_PAGO" in cab["CONS"] else "NULL::DOUBLE"
        qt_d = next((f"TRY_CAST(REPLACE(d.{k}, ',', '.') AS DOUBLE)" for k in ("QT_ITEM_EVENTO_PAGO", "QT_ITEM_EVENTO_INFORMADO") if k in cab["DET"]), "NULL::DOUBLE")
        vl_k = next((k for k in ("VL_ITEM_EVENTO_PAGO", "VL_ITEM_EVENTO_INFORMADO") if k in cab["DET"]), None)
        vl_d = f"TRY_CAST(REPLACE(d.{vl_k}, ',', '.') AS DOUBLE)" if vl_k else "NULL::DOUBLE"
        base_valor = "pago" if vl_k == "VL_ITEM_EVENTO_PAGO" else "informado"
        con = duckdb.connect()
        con.execute(f"SET temp_directory='{(T / 'duck').as_posix()}'; SET memory_limit='4GB'; SET preserve_insertion_order=false")
        leia = lambda p: (f"read_csv('{p.as_posix()}', delim=';', quote='\"', header=true, all_varchar=true, ignore_errors=true)")
        con.execute(f"CREATE TEMP TABLE c AS SELECT ID_EVENTO_ATENCAO_SAUDE id, CAST(CBO AS VARCHAR) cbo, "
                    f"CAST(CD_MUNICIPIO_PRESTADOR AS VARCHAR) mun, CAST(CD_MUNICIPIO_BENEFICIARIO AS VARCHAR) mun_benef, "
                    f"CAST(ID_PLANO AS VARCHAR) plano, CAST(CD_MODALIDADE AS VARCHAR) modalidade, CAST(PORTE AS VARCHAR) porte, "
                    f"CAST(TIPO_CONSULTA AS VARCHAR) tipo_consulta, "
                    f"CAST(TIPO_ATENDIMENTO AS VARCHAR) tipo_atend, {vl_c} vl "
                    f"FROM {leia(arqs['CONS'])} WHERE CAST(CBO AS VARCHAR) LIKE '225%'")
        a = con.execute("""SELECT cbo, mun, mun_benef, modalidade, porte, tipo_consulta, tipo_atend,
                                  count(*) eventos, sum(vl) valor_pago FROM c GROUP BY ALL""").df()
        con.execute(f"""CREATE TEMP TABLE d AS SELECT d.ID_EVENTO_ATENCAO_SAUDE id, CAST(d.CD_PROCEDIMENTO AS VARCHAR) proc,
                               CAST(d.CD_TABELA_REFERENCIA AS VARCHAR) tabela,
                               {qt_d} qtd, {vl_d} valor
                        FROM {leia(arqs['DET'])} d SEMI JOIN c ON c.id = d.ID_EVENTO_ATENCAO_SAUDE""")
        b = con.execute("""SELECT c.cbo, c.mun, c.modalidade, c.porte, d.proc, d.tabela,
                                  sum(d.qtd) qtd, sum(d.valor) valor, count(*) linhas
                           FROM d JOIN c USING (id) GROUP BY ALL""").df()
        cods = "','".join(sorted(MARCA))
        op = con.execute(f"""SELECT c.plano, c.cbo, d.proc, sum(d.qtd) qtd, sum(d.valor) valor
                             FROM d JOIN c USING (id)
                             WHERE d.proc LIKE '101010%' OR d.proc IN ('{cods}') GROUP BY ALL""").df()
        con.close()
        for p in arqs.values():
            p.unlink()
        am = tag.split("_")[1]
        for x in (a, b, op):
            x.insert(0, "uf", uf); x.insert(1, "ano_mes", am); x["base_valor"] = base_valor
        zst(op, OUT / f"plano_{tag}.parquet")
        zst(b, OUT / f"proc_{tag}.parquet")
        zst(a, OUT / f"cons_{tag}.parquet")   # gravado por último = marca de pronto
        log(f"ANS {tag}: {a.eventos.sum():,.0f} eventos médicos, {len(b):,} combinações CBO x procedimento")
    shutil.rmtree(T, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ano", type=int, required=True)
    ap.add_argument("--ufs", default=" ".join(UFS), help='lista separada por espaço, ou "resto" = todas menos SP RJ MG PR RS')
    a = ap.parse_args()
    ufs = [u for u in UFS if u not in "SP RJ MG PR RS".split()] if a.ufs == "resto" else a.ufs.split()
    ans(a.ano, ufs)
