# ANS D-TISS na nuvem (GitHub Actions)

Baixa e agrega a ANS D-TISS nos servidores do GitHub, sem depender do seu computador ligado. O formato é o mesmo do
`pipeline/fontes_extra.py ans` (`cons_`, `proc_` e `plano_` por UF × mês). Cada mês baixa alguns GB de CSV na nuvem,
mas para você volta só o Parquet agregado (~1 MB por mês). Os meses que já estão no `feitos.txt` são pulados.

## Passo a passo

### 1. Criar o repositório

1. Entre em <https://github.com/new>. Se não tiver conta, crie uma.
2. Dê o nome `ans-dtiss`.
3. Escolha **Public**. Em repositório público o GitHub Actions é grátis e sem limite de minutos. No privado o limite é
   de 2.000 min/mês, e esta coleta usa perto disso.
   - Vai para o repositório só este código e dois dicionários (TUSS e marcadores). Não vai nenhum dado, chave ou senha.
4. Clique em **Create repository**.

### 2. Enviar os arquivos

1. Na página do repositório vazio, clique em **uploading an existing file**.
2. Abra `E:\Sistema carreira medica\nuvem\ans` no Explorador e arraste **todo o conteúdo** da pasta para a página.
   - Leve a pasta `.github` junto com os arquivos `ans_nuvem.py`, `feitos.txt`, `marcadores_subarea.csv`,
     `tuss_procedimentos.csv` e `README.md`.
3. Clique em **Commit changes**.
4. Se a pasta `.github` não subir: clique em **Add file → Create new file**, digite o nome
   `.github/workflows/ans.yml` e cole o conteúdo de `nuvem\ans\.github\workflows\ans.yml`. Depois, **Commit changes**.

### 3. Rodar

1. Abra a aba **Actions**. Se pedir, clique em "I understand my workflows, go ahead and enable them".
2. À esquerda, clique em **ANS D-TISS**.
3. Clique em **Run workflow → Run workflow**. A lista de anos já vem preenchida.
4. Ele abre 32 tarefas: 8 anos × 4 grupos de UF (SP; RJ e MG; PR e RS; resto), 8 por vez.
   - Tempo total estimado: **~4–8 h**.
   - Pode fechar o navegador e desligar o computador.

### 4. Baixar só o que é novo

1. Quando terminar, abra a execução em **Actions**. No fim da página, em **Artifacts**, aparecem os pacotes
   (`ans_2018_SP`, `ans_2018_RJ-MG`...). Eles ficam disponíveis por 30 dias.
2. Baixe todos os pacotes para **`E:\Sistema carreira medica\dados\nuvem_ans\`**.
   - Se o navegador baixar sozinho para outra pasta (C: ou D:), mova os arquivos para essa pasta do E: e apague o original.
   - Para evitar isso, ative no navegador "Perguntar onde salvar cada arquivo".
3. Rode:

   ```powershell
   .venv\Scripts\python.exe -X utf8 pipeline\importar_ans_nuvem.py
   ```

   O script copia só os meses que ainda não existem em `dados/quant/ans_tiss` e apaga os .zip.
   Ele também atualiza o `feitos.txt` local.

### 5. Se alguma tarefa falhar

Quando uma tarefa aparecer com um X vermelho, faça assim:

1. Importe o que veio, como no passo 4.
2. Suba o `feitos.txt` atualizado no repositório: **Add file → Upload files**.
3. Rode de novo com os anos que faltaram, por exemplo `[2019]`. Ele pula os meses já feitos.

O GitHub derruba qualquer tarefa que passe de 6 h. Cada grupo foi pensado para levar bem menos que isso.

A ANS publica 2025 com atraso. Os meses que ainda não estão no servidor dela aparecem no log como "sem arquivo".
