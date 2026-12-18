#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Generates the journey pages of the MoobFS site in English and Portuguese (ADR-0015).
Usage: python3 scripts/site-journey.py . from the repository root. Writes
site/{journey,status,research,how,agent-trials}.html and site/pt/ with the same pages in Portuguese; the
milestones, the status answers and the research topics are edited here, in both languages."""
import html, sys
from pathlib import Path

ROOT = Path(sys.argv[1])
GH = 'https://github.com/studiomoob/llmoobfs/blob/main/'
BASE = 'https://studiomoob.github.io/llmoobfs/'

def j(n, title=None):
    name = {p.name[:4]: p.name for p in (ROOT / 'docs/history').glob('0*.md')}[n]
    return f'<a href="{GH}docs/history/{name}">{title or "journal " + n}</a>'

def adr(n):
    name = {p.name[:4]: p.name for p in (ROOT / 'docs/decisions').glob('0*.md')}[n]
    return f'<a href="{GH}docs/decisions/{name}">ADR-{n}</a>'

# (date, en, pt, journals)
MILESTONES = [
 ('2026-10-10', 'The question: can the filesystem carry an agent\'s memory fields and answer queries on them? A native read-only module comes first.',
  'A pergunta: o sistema de arquivos pode carregar os campos de memória de um agente e responder consultas sobre eles? Primeiro vem um módulo nativo, só de leitura.', ['0001', '0002']),
 ('2026-10-10', f'Change of course: a stacked layer over ext4, btrfs and XFS instead of a new on-disk format ({adr("0007")}).',
  f'Mudança de rumo: uma camada empilhada sobre ext4, btrfs e XFS em vez de um formato novo em disco ({adr("0007")}).', ['0010', '0011', '0012']),
 ('2026-10-10', 'Typed attributes validated in the kernel; the first in-memory index and attribute query.',
  'Atributos tipados validados no kernel; o primeiro índice em memória e a primeira consulta por atributo.', ['0013', '0014']),
 ('2026-10-10', 'Our own KASAN and lockdep kernel, from the start.',
  'Kernel próprio com KASAN e lockdep, desde o começo.', ['0016']),
 ('2026-10-11', f'Queries scoped by directory and authorized by file permissions: per-domain partitions and the homogeneity rule ({adr("0009")}).',
  f'Consultas por diretório, autorizadas pelas permissões dos arquivos: partições por domínio e a regra de homogeneidade ({adr("0009")}).', ['0034', '0035']),
 ('2026-10-12', 'Measured against SQLite on the same machine: faster on filtered conjunctions, slower on long ordered traversals.',
  'Medido contra SQLite na mesma máquina: mais rápido em consultas filtradas, mais lento em percursos ordenados longos.', ['0047']),
 ('2026-10-12', f'A written threat and credential model, the contract every review is judged against ({adr("0011")}).',
  f'Um modelo de ameaças e de credenciais escrito, o contrato contra o qual toda revisão é julgada ({adr("0011")}).', ['0060']),
 ('2026-10-12', 'A security finding fixed: a write to a set-user-ID file crashed the kernel.',
  'Um achado de segurança corrigido: uma escrita num arquivo set-user-ID derrubava o kernel.', ['0069']),
 ('2026-10-13', 'A real memory client on the layer: equal answers from 150 to 60 000 memories.',
  'Um cliente de memória real sobre a camada: respostas iguais de 150 a 60 000 memórias.', ['0068', '0088']),
 ('2026-10-13', 'fstests\' quick group passes over the three lower filesystems; systematic allocation-failure injection.',
  'O grupo rápido do fstests passa sobre os três sistemas de arquivos de baixo; injeção sistemática de falha de alocação.', ['0091', '0096']),
 ('2026-10-13', 'The alternative without a kernel module, measured honestly; the module stays, its costs go.',
  'A alternativa sem módulo do kernel, medida com honestidade; o módulo fica, os custos dele saem.', ['0094', '0095']),
 ('2026-10-13', 'First answers from the kernel community, and the decisions that followed.',
  'As primeiras respostas da comunidade do kernel, e as decisões que vieram delas.', ['0097']),
 ('2026-10-14', f'An index built on demand and released under memory pressure ({adr("0012")}).',
  f'Um índice montado sob demanda e liberado sob pressão de memória ({adr("0012")}).', ['0098', '0101']),
 ('2026-10-14', 'SELinux shows the limit of the homogeneity rule; fixed.',
  'O SELinux mostra o limite da regra de homogeneidade; corrigido.', ['0104']),
 ('2026-10-14', f'SQL over a domain through a SQLite virtual table ({adr("0013")}).',
  f'SQL sobre um domínio por uma tabela virtual do SQLite ({adr("0013")}).', ['0108']),
 ('2026-10-14', 'syzkaller over the layer: a reference leak found and fixed; two six-hour runs.',
  'syzkaller sobre a camada: um vazamento de referência achado e corrigido; duas rodadas de seis horas.', ['0109', '0112']),
 ('2026-10-19', 'A measurement method with intervals finds a roughly 2x query regression; reusing the query buffer fixes it.',
  'Um método de medição com intervalos encontra uma regressão de aproximadamente 2x nas consultas; reutilizar o buffer da consulta a corrige.', ['0134', '0139']),
 ('2026-10-20', 'v0.4.1-experimental published; a fifth six-hour syzkaller run reports no crash and reaches 88.7% aggregate handler coverage, with xattr-get coverage still unexplained.',
  'v0.4.1-experimental publicada; a quinta rodada de seis horas do syzkaller termina sem relato de crash e chega a 88,7% de cobertura agregada dos handlers, ainda sem explicar a cobertura de xattr-get.', ['0142', '0143']),
 ('2026-10-25', f'Unprivileged domain builds gain experimental work, time and frequency limits, then a per-mount index_build_work choice (default 32,768; range 1,024–65,536). Issue 118 stays open ({adr("0019")}, {adr("0020")}).',
  f'Construções de domínio sem privilégio ganham limites experimentais de trabalho, tempo e frequência e, em seguida, a opção index_build_work por montagem (padrão 32.768; intervalo 1.024–65.536). A issue 118 continua aberta ({adr("0019")}, {adr("0020")}).', ['0182', '0193']),
 ('2026-10-27', 'Issue 118 closed: over a lower slowed to 400 ms per I/O the first build of a domain stops at its deadline with no partial answer.',
  'Issue 118 fechada: com um disco de baixo atrasado em 400 ms por E/S, o primeiro build de um domínio para no prazo, sem resposta parcial.', ['0210']),
 ('2026-10-28', 'Three kernel defects found by an external reviewer\'s AI-assisted private reports are fixed through private advisories: search-only directories (F15), records of a reused inode number, set-user-ID kept through a write (F16, the reviewer\'s own fix).',
  'Três defeitos do kernel achados pelos relatos privados, assistidos por IA, de um revisor externo são corrigidos por avisos privados: diretórios só de busca (F15), registros de um número de inode reutilizado, set-user-ID mantido numa escrita (F16, correção do próprio revisor).', ['0215', '0216', '0218', '0219']),
 ('2026-10-28', 'A third batch: F17 (a minimal ACL written outside the VFS) fixed; issues 119 (lookup errnos, the reserved byte of a query term, one privilege test) and 115 (fadvise, readahead, statx fields, drop_inode, O_NOATIME) closed; issue 117 fixed for inodes without an index record.',
  'Um terceiro lote: F17 (uma ACL mínima gravada por fora do VFS) corrigido; issues 119 (errnos do lookup, o byte reservado de um termo de consulta, um só teste de privilégio) e 115 (fadvise, readahead, campos de statx, drop_inode, O_NOATIME) fechadas; issue 117 corrigida para inodes sem registro no índice.', ['0221', '0222', '0223', '0224']),
 ('2026-10-28', 'v0.5.0-experimental published, with every correction up to that date: F1 to F17 except the fair shares of F2. Its source archive is the first one signed (Sigstore) and with SLSA provenance.',
  'v0.5.0-experimental publicada, com todas as correções até essa data: F1 a F17, exceto as cotas justas do F2. O arquivo de código-fonte é o primeiro assinado (Sigstore) e com proveniência SLSA.', ['0226']),
 ('2026-10-28', 'Fair shares of the index budget: a uid above its share lends its room back to a uid below its own, which closes finding F2; G2\'s latency ceiling is registered first and then met beside a noisy neighbour in three runs.',
  'Cotas justas do orçamento do índice: um uid acima da sua cota devolve o espaço a um uid abaixo da dele, o que fecha o achado F2; o teto de latência do G2 é registrado antes e cumprido ao lado de um vizinho barulhento em três rodadas.', ['0228']),
 ('2026-10-29', 'Experimental Debian packages: DKMS builds the module only for the listed kernels and signs it with the host\'s own key; under Secure Boot in a VM it loads once that key is enrolled, and an unsigned build is refused. Not published.',
  'Pacotes Debian experimentais: o DKMS compila o módulo só para os kernels da lista e o assina com uma chave do próprio host; com Secure Boot numa VM ele carrega depois que essa chave é cadastrada, e uma versão sem assinatura é recusada. Não publicados.', ['0229']),
('2026-10-31', 'A seventh six-hour syzkaller run, with seeds for the paths the sixth missed: no report, the handlers at 84.9% of their PCs, one PC below the 85% target on the manager\'s count. ADR-0032 then counts the handlers\' KCOV call sites, 28 of the manager\'s PCs being out of reach: 88.1%, and S3 is done.',
  'Uma sétima rodada de seis horas do syzkaller, com sementes para os caminhos que a sexta não alcançou: nenhum relatório, os handlers em 84,9% dos PCs, um PC abaixo da meta de 85% na contagem do manager. O ADR-0032 passa a contar os pontos de chamada do KCOV dos handlers, já que 28 PCs do manager são inalcançáveis: 88,1%, e o S3 está concluído.', ['0239', '0245']),
('2026-10-30', 'fstests\' auto group runs once over ext4, btrfs and XFS below the layer, with no defect of the layer among its failures; a sixth six-hour syzkaller run, with no report, covers every handler function, xattr-get included, at 84.5% of the handlers\' PCs.',
  'O grupo auto do fstests roda uma vez com ext4, btrfs e XFS embaixo da camada, sem nenhum defeito da camada entre as falhas; uma sexta rodada de seis horas do syzkaller, sem relatório, cobre todas as funções dos handlers, inclusive o xattr-get, com 84,5% dos PCs dos handlers.', ['0239']),
('2026-11-01', 'The fstests auto reruns with justified exclusion lists pass on all three lower filesystems: ext4 229 pass/549 skipped, btrfs 339/436, XFS 372/406, zero failures. The current classifier and saved diagnostics are checked; skipped cases remain explicit.',
  'As repetições do grupo auto do fstests com listas de exclusão justificadas passam nos três sistemas de arquivos de baixo: ext4 229 aprovados/549 pulados, btrfs 339/436, XFS 372/406, sem falhas. Classificador atual e diagnósticos salvos conferidos; casos pulados continuam explícitos.', ['0248', '0253']),
 ('2026-11-04', 'Two checks of a new kind: a regression test written by a second AI model from the specification alone, and a TLA+ model of the index loader whose two findings were corrected.',
  'Duas verificações de um tipo novo: um teste de regressão escrito por um segundo modelo de IA só a partir da especificação, e um modelo TLA+ do carregador do índice, cujos dois achados foram corrigidos.', ['0265', '0266']),
 ('2026-11-08', 'The moobfs CLI gains workspace commands; KCSAN on the code corrected in November finds no race in the module.',
  'O CLI moobfs ganha comandos de workspace; o KCSAN no código corrigido em novembro não acha nenhuma corrida no módulo.', ['0273', '0274']),
 ('2026-11-09', 'The layer is ported to Linux 7.3; Debian 6.12.115 and 7.3.3 become supported kernels. On IBM LinuxONE Community Cloud, the first big-endian run: the full suite passes in an s390x guest under KVM (exploratory, not a supported architecture).',
  'A camada é portada para o Linux 7.3; o Debian 6.12.115 e o 7.3.3 passam a ser kernels suportados. No IBM LinuxONE Community Cloud, a primeira rodada big-endian: a suíte completa passa num convidado s390x sob KVM (exploratório, não é uma arquitetura suportada).', ['0275', '0277', '0280']),
 ('2026-11-10', 'Ubuntu 26.04\'s Linux 7.0 joins the matrix for the layer module; the matrix and the known limitations fit on one page.',
  'O Linux 7.0 do Ubuntu 26.04 entra na matriz para o módulo da camada; a matriz e os limites conhecidos cabem numa página.', ['0281', '0282']),
 ('2026-11-11', 'A public call for an independent reproduction of the tests (issue 195). Every finding of the AI-assisted reviews has a regression test that fails without its fix, or a recorded reason.',
  'Uma chamada pública para que alguém de fora reproduza os testes (issue 195). Todo achado das revisões assistidas por IA tem um teste de regressão que falha sem a correção, ou um motivo registrado.', ['0283', '0284']),
 ('2026-11-12', 'Under SELinux a confined domain can mount the layer: lower files are opened with the mounter\'s credentials, as overlayfs does, with a test that fails on the old code. Debian\'s 7.3.4, which replaced 7.3.3 in sid that day, becomes a supported kernel next to it.',
  'Com SELinux, um domínio confinado pode montar a camada: os arquivos de baixo são abertos com as credenciais de quem montou, como no overlayfs, com um teste que falha no código antigo. O 7.3.4 do Debian, que substituiu o 7.3.3 no sid nesse dia, passa a ser kernel suportado ao lado dele.', ['0286', '0287']),
 ('2026-11-14', 'Smack runs for the first time under the layer. Issue 117 is closed in the kernel: the index keeps no pointer to cached inodes, so memory reclaim no longer waits for the index lock, with a test that fails on the old code.',
  'O Smack roda pela primeira vez com a camada. A issue 117 é fechada no kernel: o índice não guarda mais ponteiro para inodes em cache, então a recuperação de memória não espera mais pela trava do índice, com um teste que falha no código antigo.', ['0294', '0295']),
 ('2026-11-15', 'Stage 2, the technical preview, is declared and tagged v0.6.0-experimental, before any independent reproduction: that stays an open call, pinned to the tag. Recoll\'s maintainer merges a decoder for the typed attributes, behind a build option.',
  'A etapa 2, a prévia técnica, é declarada e marcada com a tag v0.6.0-experimental, antes de qualquer reprodução independente: ela segue como chamada aberta, fixada na tag. O mantenedor do Recoll incorpora um decodificador dos atributos tipados, atrás de uma opção de compilação.', ['0296', '0297']),
 ('2026-11-17', 'A Smack test finds that stat through a layer mounted by a labelled mounter never asked the lower\'s check for the caller. The fix lands with a test that fails on the old code, the advisory is published, and v0.6.1-experimental carries it.',
  'Um teste com Smack descobre que o stat numa camada montada por um montador com rótulo nunca consultava a verificação do sistema de baixo para quem chama. A correção entra com um teste que falha no código antigo, o aviso de segurança é publicado e a v0.6.1-experimental a traz.', ['0298', '0299', '0300']),
 ('2026-11-17', 'The Debian packages are published in a signed apt repository on the project\'s site, from v0.6.2-experimental. The maintainer signs offline; the site builds the packages again from the tag at every deploy and serves them only if they match the signature.',
  'Os pacotes Debian são publicados num repositório apt assinado no site do projeto, a partir da v0.6.2-experimental. O mantenedor assina offline; o site recompila os pacotes a partir da tag a cada publicação e só os serve se baterem com a assinatura.', ['0301', '0302']),
 ('2026-11-18', 'The first independent reproduction: Marcelo Jorge Vieira runs the whole stage-2 route on his own KVM host. Almost everything passes; his six findings, among them a build that reports E2BIG on a small domain under fast writers on Debian 7.3, become fixes; the E2BIG is explained the same day: renames spent the build allowance (ADR-0043).',
  'A primeira reprodução independente: Marcelo Jorge Vieira roda toda a rota da etapa 2 no seu próprio host com KVM. Quase tudo passa; os seus seis achados, entre eles um build que devolve E2BIG num domínio pequeno sob escritas rápidas no Debian 7.3, viram correções; o E2BIG é explicado no mesmo dia: renomeações gastavam o limite do build (ADR-0043).', ['0306']),
 ('2026-12-01', 'G6, the end-to-end evaluation, passes: a real memory client (a LangGraph store over about 54,000 memories, two users, private and shared domains) meets every bound set before the runs, in three runs on the dedicated host: changes visible to another user within 0.25 s, recovery within 20 s, warm queries within about 1 s, memory about 1.2 GB. The same client over plain files was as fast or faster; no speed advantage is claimed.',
  'O G6, a avaliação de ponta a ponta, passa: um cliente real de memória (um store do LangGraph com cerca de 54 mil memórias, dois usuários, domínios privados e compartilhados) cumpre todos os limites fixados antes das rodadas, em três rodadas no host dedicado: mudanças visíveis a outro usuário em até 0,25 s, recuperação em até 20 s, consultas aquecidas em cerca de 1 s, memória de cerca de 1,2 GB. O mesmo cliente sobre arquivos comuns foi tão rápido ou mais; nenhuma vantagem de velocidade é afirmada.', ['0314']),
 ('2026-12-02', f'M4 final campaign complete, on the current module: 30 repetitions with confidence intervals, ext4, btrfs and XFS, three data profiles, one host. The per-directory query took 0.27 to 0.58 of the time of the best SQLite setting on five shapes; a directory that falls back to per-result checks was slower than SQLite on all five shapes, and attribute changes wait behind long whole-mount queries under concurrent writes. Returning attribute values with the results (projection) is the next kernel feature ({adr("0046")}).',
  f'Campanha final do M4 concluída, no módulo atual: 30 repetições com intervalos de confiança, ext4, btrfs e XFS, três perfis de dados, uma máquina. A consulta por diretório levou de 0,27 a 0,58 do tempo da melhor configuração do SQLite em cinco formatos; um diretório que passa à checagem resultado a resultado foi mais lento que o SQLite nos cinco formatos, e as mudanças de atributo esperam consultas longas da montagem inteira sob escritas concorrentes. Devolver os valores dos atributos com os resultados (projeção) é a próxima funcionalidade do kernel ({adr("0046")}).', ['0316', '0317']),
 ('2026-12-03', f'Attribute values with the results: a new ioctl, QUERY3, returns the per-directory query\'s results plus the index\'s values of up to four named attributes ({adr("0014")}, {adr("0047")}). On the test host the query with four values took 1.57 to 1.75 times the query alone; the query followed by reading the same values with getxattr took 16.8 to 21.5 times as long as the query with values. The SQLite extension uses it; the command-line tool and the Python library do not yet.',
  f'Valores dos atributos com os resultados: um ioctl novo, o QUERY3, devolve os resultados da consulta por diretório mais os valores, no índice, de até quatro atributos nomeados ({adr("0014")}, {adr("0047")}). Na máquina de teste a consulta com quatro valores levou de 1,57 a 1,75 vez o tempo da consulta sozinha; a consulta seguida da leitura dos mesmos valores com getxattr levou de 16,8 a 21,5 vezes o tempo da consulta com valores. A extensão SQLite usa o QUERY3; a ferramenta de linha de comando e a biblioteca Python ainda não.', ['0318']),
 ('2026-12-05', 'In a directory that falls back to per-result checks, a query now checks only about as many candidates as it still needs, doubling after refusals, instead of 256 at a time. The newest 20 notes went from 562 to 59 µs, level with SQLite, and the newest 20 of one agent from 2.5 ms to 173 µs, faster than SQLite; answers are unchanged, and the three unordered shapes still lose to SQLite.',
  'Num diretório que passa à checagem resultado a resultado, uma consulta agora checa só mais ou menos os candidatos de que ainda precisa, dobrando depois de recusas, em vez de 256 de cada vez. As 20 notas mais recentes foram de 562 para 59 µs, empatando com o SQLite, e as 20 mais recentes de um agente de 2,5 ms para 173 µs, mais rápido que o SQLite; as respostas não mudam, e os três formatos sem ordem ainda perdem para o SQLite.', ['0319']),
 ('2026-12-06', f'A query now yields the index lock when a writer waits for it, as btrfs does with its commit-root lock ({adr("0048")}). Under a mixed load with long whole-mount queries, an attribute change at 100 processes waited 4.6 ms instead of 11.4 ms, and at 10 processes 197 instead of 506 µs; the selective queries took up to 5.3 times as long at 100 processes, and with one process nothing moved by more than 1 %. Answers do not change.',
  f'A consulta agora cede a trava do índice quando alguém espera para escrever, como o btrfs faz com a trava da sua raiz de commit ({adr("0048")}). Sob uma carga mista com consultas longas da montagem inteira, uma mudança de atributo com 100 processos esperou 4,6 ms em vez de 11,4 ms, e com 10 processos 197 em vez de 506 µs; as consultas seletivas levaram até 5,3 vezes o tempo com 100 processos, e com um processo nada mudou mais que 1 %. As respostas não mudam.', ['0321']),
 ('2026-12-09', f'Stage 3\'s criteria are fixed ({adr("0049")}): four consecutive weekly syzkaller rounds with no open report, the package test on each distribution of the matrix, a kernel upgrade with DKMS, the surfaces M3 and M4 added reviewed, a support window and the limits of scale stated. An independent AI-assisted review of QUERY3 and the index lock found one gap, fixed the same day.',
  f'Os critérios da etapa 3 são fixados ({adr("0049")}): quatro rodadas semanais seguidas de syzkaller sem relato aberto, o teste de pacotes em cada distribuição da matriz, uma atualização de kernel com DKMS, as superfícies que o M3 e o M4 trouxeram revisadas, uma janela de suporte e os limites de escala declarados. Uma revisão independente assistida por IA do QUERY3 e da trava do índice achou uma falha, corrigida no mesmo dia.', ['0323', '0324']),
 ('2026-12-11', 'A kernel upgrade is an ordinary apt upgrade: on Debian 13 under Secure Boot, apt installs a newer listed kernel, DKMS builds and signs the module for it by itself and skips an unlisted one, and after the reboot the layer loads with its data intact.',
  'Atualizar o kernel é um apt upgrade comum: no Debian 13 com Secure Boot, o apt instala um kernel mais novo da lista, o DKMS compila e assina o módulo para ele sozinho e pula um que não está na lista, e depois do reboot a camada carrega com os dados intactos.', ['0325']),
 ('2026-12-12', 'The same packages pass the package test on Debian 14\'s row (sid, kernel 7.3) and Ubuntu 26.04 (kernel 7.0), each on its own cloud image under Secure Boot, with a kernel upgrade by apt that DKMS follows by itself.',
  'Os mesmos pacotes passam no teste de pacotes na linha do Debian 14 (sid, kernel 7.3) e no Ubuntu 26.04 (kernel 7.0), cada um na sua imagem de nuvem com Secure Boot, com uma atualização de kernel pelo apt que o DKMS acompanha sozinho.', ['0325']),
 ('2026-12-12', f'Stage 3\'s syzkaller criterion becomes one continuous 72-hour campaign ({adr("0051")}), with no open report and coverage no longer growing: four times the 18 hours of fuzzing of four weekly rounds, in three days instead of four weeks. The dedicated host was idle most hours; a change to the layer now costs three days, not a month.',
  f'O critério de syzkaller da etapa 3 passa a ser uma campanha contínua de 72 horas ({adr("0051")}), sem relato aberto e com a cobertura estabilizada: quatro vezes as 18 horas de fuzzing de quatro rodadas semanais, em três dias em vez de quatro semanas. O host dedicado ficava parado a maior parte do tempo; uma mudança na camada agora custa três dias, não um mês.', ['0327']),
 ('2026-12-14', 'Agent-tool trials with scripted clients, on a slow shared s390x host: two agents under two uids through MCP servers get no leak and no miss from the indexed query, which stays near 140 to 195 ms where the reference filesystem server needs 4 to 36 s; under Landlock, queries still name files the sandbox denies (<a href="agent-trials.html">results</a>).',
  'Testes com ferramentas de agentes, com clientes roteirizados, numa máquina s390x lenta e compartilhada: dois agentes com dois uids por servidores MCP não têm vazamento nem falta na consulta indexada, que fica perto de 140 a 195 ms onde o servidor de arquivos de referência leva de 4 a 36 s; com Landlock, as consultas ainda nomeiam arquivos que o sandbox proíbe (<a href="agent-trials.html">resultados</a>).', ['0344']),
 ('2026-12-18', 'v0.7.0-experimental, the tag of 2026-12-18, carries four checks the layer made on its own inode and now leaves to the lower\'s, found by the project\'s own AI-assisted review, each with a test that fails on the old code (two advisories, both severity low), and everything since v0.6.2-experimental, QUERY3 and the build on Linux 7.4 among it.',
  'A v0.7.0-experimental, a tag de 2026-12-18, traz quatro verificações que a camada fazia no seu próprio inode e agora deixa para o do sistema de baixo, achadas pela revisão do próprio projeto assistida por IA, cada uma com um teste que falha no código antigo (dois avisos de segurança, ambos de severidade baixa), e tudo o que veio depois da v0.6.2-experimental, entre isso o QUERY3 e o build no Linux 7.4.', ['0334', '0351']),
]

T = {
 'en': dict(lang='en', other='pt', other_label='Português', home='index.html', prefix='',
   nav=[('guide.html', 'Documentation'), ('plan.html', 'Plan'), ('journey.html', 'Journey'), ('faq.html', 'FAQ')],
   journey_title='Journey', journey_desc='How MoobFS got here, milestone by milestone, from the first question to the current tests, with every step linked to its journal.',
   journey_lead='Every work session of the project is recorded in a journal: what was asked, what was decided, what was tested and what failed. This page picks the milestones. The full list is the journal index.',
   full='The full journal index', full_note='journals are in English',
   status_title='Status', status_desc='Where MoobFS stands against what the Linux kernel asks of a new filesystem: tests, maintainers, users, and what is still missing.',
   status_lead='The kernel documents what it expects before a new filesystem is considered (Documentation/filesystems/adding-new-filesystems.rst). MoobFS is out of tree and experimental; this page answers those questions honestly, as of the date below.',
   research_title='Open research topics', research_desc='Questions MoobFS raises that would make a good undergraduate project, master\'s thesis or workshop paper.',
   research_lead='Questions this project raises and does not answer yet. Each one comes with what exists to start from. If one interests you or a student, write to us.',
   how_title='How this project is made', how_desc='One maintainer, AI coding assistants, and a public journal of every decision and test.',
   trials_title='Agent-tool trials', trials_desc='MoobFS as agent memory under MCP servers, Letta Code\'s layout and agent sandboxes: isolation, query time, attacks, limits.',
   updated='Updated'),
 'pt': dict(lang='pt-BR', other='en', other_label='English', home='../index.html', prefix='../',
   nav=[('../guide.html', 'Documentação (inglês)'), ('../plan.html', 'Plano (inglês)'), ('journey.html', 'Trajetória'), ('../faq.html', 'Perguntas (inglês)')],
   journey_title='Trajetória', journey_desc='Como o MoobFS chegou até aqui, marco a marco, da primeira pergunta aos testes de hoje, com cada passo ligado ao seu diário.',
   journey_lead='Cada sessão de trabalho do projeto fica registrada num diário: o que foi pedido, o que se decidiu, o que foi testado e o que deu errado. Esta página escolhe os marcos. A lista completa é o índice dos diários.',
   full='O índice completo dos diários', full_note='os diários são em inglês',
   status_title='Situação', status_desc='Onde o MoobFS está diante do que o kernel Linux pede de um sistema de arquivos novo: testes, mantenedores, usuários e o que ainda falta.',
   status_lead='O kernel documenta o que espera antes de considerar um sistema de arquivos novo (Documentation/filesystems/adding-new-filesystems.rst). O MoobFS está fora da árvore e é experimental; esta página responde a essas perguntas com honestidade, na data abaixo.',
   research_title='Temas de pesquisa em aberto', research_desc='Perguntas que o MoobFS levanta e que dariam um bom TCC, uma dissertação de mestrado ou um artigo de workshop.',
   research_lead='Perguntas que o projeto levanta e ainda não responde. Cada uma vem com o que já existe para começar. Se alguma interessar a você ou a um aluno, escreva para a gente.',
   how_title='Como o projeto é feito', how_desc='Um mantenedor, assistentes de IA para programação e um diário público de cada decisão e teste.',
   trials_title='Testes com ferramentas de agentes', trials_desc='O MoobFS como memória de agentes com servidores MCP, o formato do Letta Code e sandboxes de agentes: isolamento, tempo de consulta, ataques, limites.',
   updated='Atualizado em'),
}

UPDATED = '2026-12-15'

STATUS = [
 ('What does it do that existing filesystems do not? Why is FUSE not enough?',
  'O que ele faz que os sistemas de arquivos existentes não fazem? Por que FUSE não basta?',
  f'Typed attributes validated by the kernel, an in-kernel index of them, and a query authorized by file permissions, over an unchanged ext4, btrfs or XFS tree. FUSE was considered and rejected for this design ({adr("0001")}): permission checks need the caller\'s full credentials, a FUSE daemon serving several users would act for them with its own privilege, and the workload is metadata, which FUSE passthrough does not cover ({adr("0052")}; no measured comparison yet); a user-space index kept by inotify was built and measured as the alternative ({j("0094")}).',
  f'Atributos tipados validados pelo kernel, um índice deles dentro do kernel e uma consulta autorizada pelas permissões dos arquivos, sobre uma árvore ext4, btrfs ou XFS que não muda. FUSE foi considerado e descartado para este desenho ({adr("0001")}): as checagens de permissão precisam das credenciais completas de quem chama, um daemon FUSE que servisse vários usuários agiria por eles com o próprio privilégio, e a carga é de metadados, que o passthrough do FUSE não cobre ({adr("0052")}; ainda sem comparação medida); um índice em espaço de usuário mantido por inotify foi construído e medido como alternativa ({j("0094")}).'),
 ('Modern kernel interfaces (iomap, folios)', 'Interfaces modernas do kernel (iomap, folios)',
  'Not applicable to the layer: it has no block mapping of its own and delegates data I/O to the lower filesystem through the kernel\'s backing-file helpers, as overlayfs does.',
  'Não se aplica à camada: ela não mapeia blocos e delega a E/S de dados ao sistema de arquivos de baixo pelas funções de backing file do kernel, como o overlayfs.'),
 ('mkfs and fsck', 'mkfs e fsck',
  'No on-disk format of its own. moobfs-check verifies the typed attributes of a tree and lists the files left out of query answers.',
  'Não há formato próprio em disco. O moobfs-check verifica os atributos tipados de uma árvore e lista os arquivos que ficam fora das respostas.'),
 ('fstests', 'fstests',
  f'The generic quick group passes on ext4, btrfs and XFS below the layer, with a documented exclusion list ({j("0091")}). The initial auto run identified only inapplicable-test failures ({j("0239")}); the rerun with justified exclusions passed on all three with zero failures: ext4 229 pass/549 skipped, btrfs 339/436, XFS 372/406 ({j("0248")}). Skips are not executed tests.',
  f'O grupo generic rápido passa com ext4, btrfs e XFS embaixo da camada, com uma lista de exclusões documentada ({j("0091")}). A primeira rodada auto encontrou apenas falhas de testes não aplicáveis ({j("0239")}); a repetição com exclusões justificadas passou nos três, sem falhas: ext4 229 aprovados/549 pulados, btrfs 339/436, XFS 372/406 ({j("0248")}). Casos pulados não foram executados.'),
 ('Sanitizers and fuzzing', 'Sanitizers e fuzzing',
  f'KASAN, UBSAN and lockdep on every pull request that touches the module (required before merge); allocation-failure injection inside the module ({j("0096")}); syzkaller, seven six-hour runs, the second to seventh with no report ({j("0109")}, {j("0133")}, {j("0138")}, {j("0143")}, {j("0239")}); libFuzzer over the attribute encoding, the image parser and the tools\' parsers, 30 s per target on every pull request, and a workflow for 45 minutes per target twice a week, its first manual GitHub run passed on 29 October and its first scheduled run passed on 31 October, with logs and artifacts verified on 3 November ({j("0237")}, {j("0262")}).',
  f'KASAN, UBSAN e lockdep em todo pull request que mexe no módulo (obrigatório antes do merge); injeção de falha de alocação dentro do módulo ({j("0096")}); syzkaller, sete rodadas de seis horas, da segunda à sétima sem nenhum relatório ({j("0109")}, {j("0133")}, {j("0138")}, {j("0143")}, {j("0239")}); libFuzzer sobre a codificação de atributos, o leitor de imagens e os leitores das ferramentas, 30 s por alvo em todo pull request, e um workflow de 45 minutos por alvo duas vezes por semana, a primeira execução manual no GitHub passou em 29/10 e a primeira agendada passou em 31/10, com logs e artefatos conferidos em 3/11 ({j("0237")}, {j("0262")}).'),
 ('Maintainers', 'Mantenedores',
  'One. The kernel asks for two or more: this is the main reason we are looking for collaborators.',
  'Um. O kernel pede dois ou mais: é o principal motivo de estarmos procurando colaboradores.'),
 ('Users', 'Usuários',
  f'Test clients only: an agent-memory tool and a LangGraph store, both with answers equal to their own storage ({j("0088")}, {j("0089")}). Scripted agent-tool trials: two agents under two uids through MCP servers, no leak and no miss ({j("0344")}, <a href="agent-trials.html">results</a>). No production users; it is not ready for them.',
  f'Só clientes de teste: uma ferramenta de memória para agentes e um store do LangGraph, os dois com respostas iguais às do armazenamento deles ({j("0088")}, {j("0089")}). Testes roteirizados com ferramentas de agentes: dois agentes com dois uids por servidores MCP, sem vazamento nem falta ({j("0344", "diário 0344")}, <a href="agent-trials.html">resultados</a>). Nenhum usuário em produção; o projeto não está pronto para isso.'),
 ('Kernel versions and architectures', 'Versões do kernel e arquiteturas', f'Three series on x86-64, in virtual machines: 6.12, and Ubuntu 26.04\'s 7.0 and Debian\'s 7.3 for the layer module only ({j("0277")}, {j("0281")}). The attribute encoding and the image tools also pass their tests on big-endian s390x under emulation, on every pull request; on arm64, under emulation and without KVM, the module passes the ext4, btrfs and XFS steps under KASAN in an exploratory job ({j("0137")}); on a big-endian kernel, in an s390x guest under KVM on IBM LinuxONE Community Cloud, the full suite passed on Debian\'s 6.12.111, the ext4, btrfs and XFS steps passed under KASAN, and trees written on a little-endian machine read the same (exploratory, not a supported kernel, {j("0280")}).', f'Três séries em x86-64, em máquinas virtuais: 6.12, e o 7.0 do Ubuntu 26.04 e o 7.3 do Debian só para o módulo da camada ({j("0277")}, {j("0281")}). A codificação de atributos e as ferramentas de imagem também passam nos testes em s390x big-endian, com emulação, em todo pull request; em arm64, com emulação e sem KVM, o módulo passa nos passos de ext4, btrfs e XFS sob KASAN num job exploratório ({j("0137")}); num kernel big-endian, num convidado s390x sob KVM no IBM LinuxONE Community Cloud, a suíte completa passou no 6.12.111 do Debian, os passos de ext4, btrfs e XFS passaram sob KASAN, e árvores escritas numa máquina little-endian foram lidas igual (exploratório, não é kernel suportado, {j("0280")}).'),
 ('Corrections from the 2026-10-20 review', 'Correções da revisão de 2026-10-20',
  f'The corrections are on main. They synchronize backing-file flags after F_SETFL (R1) and propagate operational getxattr errors (R2). v0.4.1-experimental still contains both original defects; v0.5.0-experimental has the corrections. The full integrated VM suite at 49098aa passed: clearing and setting append on ext4, btrfs and XFS, the injected-error regression, and acceptance/layer suites. Negative rounds detected both defects. The full local KASAN/UBSAN/lockdep suite also passed on Linux 6.12.112, and the required pull-request checks passed before that batch merged. Injected results do not reproduce a real lower-I/O fault (<a href="{GH}docs/history/0149-sync-backing-file-flags.md">R1</a>, <a href="{GH}docs/history/0150-propagate-index-xattr-read-errors.md">R2</a>).',
  f'As correções estão na main. Elas sincronizam flags do arquivo de baixo após F_SETFL (R1) e propagam erros operacionais de getxattr (R2). A v0.4.1-experimental ainda contém ambos os defeitos originais; a v0.5.0-experimental tem as correções. A suíte completa integrada em VM do commit 49098aa passou: limpar e ativar append em ext4, btrfs e XFS, regressão com erros injetados e suítes de aceitação e da camada. As negativas detectaram ambos os defeitos. A suíte local completa sob KASAN/UBSAN/lockdep também passou no Linux 6.12.112, e as verificações obrigatórias do pull request passaram antes do merge desse lote. Resultados injetados não reproduzem falha real de E/S de baixo (<a href="{GH}docs/history/0149-sync-backing-file-flags.md">R1</a>, <a href="{GH}docs/history/0150-propagate-index-xattr-read-errors.md">R2</a>).'),
 ('Unprivileged query cost', 'Custo de consulta sem privilégio',
  f'An authorized QUERY2 can build a domain. main bounds that build with index_build_work (default 32,768 units; a mounter may choose 1,024–65,536), a cooperative deadline of ten seconds of the builder’s CPU time with a 120 s elapsed backstop, and rebuild-frequency limits. The default denies the measured 17,000-file domain. The earlier deadline counted elapsed time and refused builds over a slow lower ({j("0210")}, {j("0238")}); {adr("0031")}, proposed, counts CPU time ({j("0241")}). These are not strict CPU or physical-I/O caps, and they are not fair memory shares ({adr("0019")}, {adr("0020")}, {j("0193")}).',
  f'Um QUERY2 autorizado pode construir um domínio. A main limita essa construção com index_build_work (padrão de 32.768 unidades; quem monta pode escolher de 1.024 a 65.536), um prazo cooperativo de dez segundos de CPU de quem constrói, com um limite de 120 s de tempo decorrido, e limites de frequência de reconstrução. O padrão recusa o domínio medido de 17 mil arquivos. O prazo anterior contava tempo decorrido e recusava construções sobre um disco de baixo lento ({j("0210")}, {j("0238")}); o {adr("0031")}, proposto, conta tempo de CPU ({j("0241")}). Isso não é teto estrito de CPU ou de E/S física, nem divisão justa de memória ({adr("0019")}, {adr("0020")}, {j("0193")}).'),
 ('Security', 'Segurança',
  f'A written threat model ({adr("0011")}) with every finding recorded; private reporting through <a href="{GH}SECURITY.md">SECURITY.md</a>. An external reviewer\'s AI-assisted private reports found three kernel defects, fixed in {j("0215")}, {j("0216")} and {j("0218")} with regression tests. Reviews so far are automated tools and AI-assisted reviews; there is no independent human review of the kernel code. Stage 2 rests on automated coverage and triaged findings; since 18 November stage 3 rests on two independent AI-assisted reviews of the credential paths and the QUERY2 authorization, made with different tools, instead of a human review, which remains welcome ({adr("0030")}, {adr("0042")}).',
  f'Um modelo de ameaças escrito ({adr("0011")}) com cada achado registrado; relato privado pelo <a href="{GH}SECURITY.md">SECURITY.md</a>. Os relatos privados de um revisor externo, assistidos por IA, acharam três defeitos do kernel, corrigidos nos {j("0215")}, {j("0216")} e {j("0218")} com testes de regressão. Até agora houve ferramentas automáticas e revisões assistidas por IA; não há revisão humana independente do código do kernel. A etapa 2 se apoia na cobertura automática e nos achados triados; desde 18 de novembro a etapa 3 se apoia em duas revisões independentes assistidas por IA dos caminhos de credenciais e da autorização do QUERY2, feitas com ferramentas diferentes, no lugar de uma revisão humana, que continua bem-vinda ({adr("0030")}, {adr("0042")}).'),
]

RESEARCH = [
 ('Reader-set indexing with security labels', 'Índice por conjunto de leitores com rótulos de segurança',
  f'The query answers from a per-directory partition when "everyone who can traverse can read". Mode bits and ACLs support a sufficient condition; security labels (SELinux, Smack) do not fit it yet, so labelled systems fall back to per-result checks ({j("0104")}). Is there a sound condition that brings labels into the partition?',
  f'A consulta responde a partir de uma partição por diretório quando "todo mundo que atravessa consegue ler". Bits de modo e ACLs dão uma condição suficiente; rótulos de segurança (SELinux, Smack) ainda não cabem nela, e sistemas com rótulos voltam à checagem resultado a resultado ({j("0104")}). Existe uma condição correta que traga os rótulos para dentro da partição?',
  'Security, databases', 'Segurança, banco de dados'),
 ('Ordered traversals in a kernel index', 'Percursos ordenados num índice do kernel',
  f'The optimization of {j("0048")} moved the short "N most recent" queries ahead of SQLite, and the final M4 campaign kept them ahead with intervals ({j("0317")}). One ordered case still costs: the real client\'s long ordered traversal ran at about half the speed of SQLite at 60 000 memories in the pilot ({j("0068")}, {j("0088")}). The other one the campaign found, a top-20 query in a domain with per-result checks, was corrected by sizing each checked chunk to the results still missing ({j("0319")}). Which structure improves long ordered traversals within the memory budget?',
  f'A otimização do {j("0048")} colocou as consultas curtas "N mais recentes" à frente do SQLite, e a campanha final do M4 as manteve à frente com intervalos ({j("0317")}). Um caso ordenado ainda custa: o percurso ordenado longo do cliente real teve cerca de metade da velocidade do SQLite em 60 000 memórias no piloto ({j("0068")}, {j("0088")}). O outro que a campanha achou, uma consulta dos 20 primeiros num domínio com checagem resultado a resultado, foi corrigido dando a cada bloco checado o tamanho dos resultados que ainda faltam ({j("0319")}). Que estrutura melhora os percursos ordenados longos dentro do orçamento de memória?',
  'Data structures, systems', 'Estruturas de dados, sistemas'),
 ('Kernel module or user-space index?', 'Módulo do kernel ou índice em espaço de usuário?',
  f'The same queries were measured against a per-domain SQLite index kept by inotify ({j("0092")}, {j("0094")}). Under which workloads does each win, and what does consistency cost on each side?',
  f'As mesmas consultas foram medidas contra um índice SQLite por domínio mantido por inotify ({j("0092")}, {j("0094")}). Em que cargas cada um ganha, e quanto custa a consistência de cada lado?',
  'Operating systems, evaluation', 'Sistemas operacionais, avaliação'),
 ('Measurement uncertainty in filesystem evaluation', 'Incerteza de medição na avaliação de sistemas de arquivos',
  f'The early SQLite and client comparisons were pilots ({j("0088")}). The module comparison then used 40 repetitions, held CPU frequency and confidence intervals ({j("0134")}, {j("0139")}, {j("0143")}), and the final M4 campaign repeated the SQLite comparisons with 30 repetitions and intervals on three lowers ({j("0317")}). Reproducing them on other hardware remains open: everything rests on one host.',
  f'As comparações iniciais com SQLite e com o cliente foram pilotos ({j("0088")}). Depois, a comparação entre módulos usou 40 repetições, frequência de CPU fixa e intervalos de confiança ({j("0134")}, {j("0139")}, {j("0143")}), e a campanha final do M4 repetiu as comparações com SQLite com 30 repetições e intervalos em três sistemas de baixo ({j("0317")}). Reproduzi-las em outro hardware continua em aberto: tudo se apoia numa só máquina.',
  'Performance evaluation', 'Avaliação de desempenho'),
 ('Benchmarks for agent memory at the storage layer', 'Benchmarks de memória de agentes na camada de armazenamento',
  'Agent-memory papers benchmark recall quality; few measure the storage queries a memory system issues. A reproducible workload from real clients would be useful beyond this project.',
  'Os artigos de memória para agentes medem a qualidade da recuperação; poucos medem as consultas de armazenamento que um sistema de memória faz. Uma carga reproduzível, tirada de clientes reais, seria útil além deste projeto.',
  'AI systems, benchmarking', 'Sistemas de IA, benchmarks'),
 ('The obligations of a stacked filesystem', 'As obrigações de um sistema de arquivos empilhado',
  f'Credentials, remount through the new mount API, the lower filesystem\'s own rules: a stacked filesystem inherits obligations that are scattered across overlayfs\'s history. A checked list, with tests, would help every stacked filesystem ({j("0099")}).',
  f'Credenciais, remount pela API nova de montagem, as regras do próprio sistema de arquivos de baixo: um sistema de arquivos empilhado herda obrigações espalhadas pela história do overlayfs. Uma lista conferida, com testes, ajudaria todo sistema de arquivos empilhado ({j("0099")}).',
  'Operating systems, security', 'Sistemas operacionais, segurança'),
]

HOW = {
 'en': f'''<p>MoobFS has one maintainer, a software developer, who works with AI coding assistants. Every change is reviewed and signed off by a human; nothing is merged without the KASAN and lockdep run passing.</p>
<p>Every work session is recorded in a <a href="{GH}docs/history/README.md">journal</a>: what was asked, what was decided and why, what was tested with which command, what failed, and what is still open. Architecture decisions are kept as numbered <a href="{GH}docs/decisions/">ADRs</a>, and a decision that changes is pointed to by its successor, never rewritten. Tests that were not run are never reported as passed; a fix comes with a "negative round" that shows its test failing without it.</p>
<p>We say this up front because the kernel community is discussing how to handle AI-assisted work, and we would rather be judged on the record than on a guess. The journals are that record.</p>
<p>Corrections are welcome: if a journal states something wrong, open an issue and it will get a dated note.</p>''',
 'pt': f'''<p>O MoobFS tem um mantenedor, desenvolvedor de software, que trabalha com assistentes de IA para programação. Toda mudança é revisada e assinada por uma pessoa; nada entra sem que a rodada com KASAN e lockdep passe.</p>
<p>Cada sessão de trabalho fica registrada num <a href="{GH}docs/history/README.md">diário</a> (em inglês): o que foi pedido, o que se decidiu e por quê, o que foi testado e com qual comando, o que deu errado e o que segue em aberto. As decisões de arquitetura ficam em <a href="{GH}docs/decisions/">ADRs</a> numerados, e uma decisão que muda é apontada pela que a substitui, nunca reescrita. Teste que não rodou nunca aparece como aprovado; uma correção vem com uma "rodada negativa" que mostra o teste falhando sem ela.</p>
<p>Dizemos isso logo de cara porque a comunidade do kernel está discutindo como lidar com trabalho feito com ajuda de IA, e preferimos ser julgados pelo registro do que por suposição. Os diários são esse registro.</p>
<p>Correções são bem-vindas: se um diário afirma algo errado, abra uma issue e ele ganha uma nota datada.</p>''',
}

def tbl(head, rows):
    h = ''.join(f'<th scope="col">{c}</th>' for c in head)
    b = ''.join('<tr><th scope="row">' + r[0] + '</th>' + ''.join(f'<td>{c}</td>' for c in r[1:]) + '</tr>' for r in rows)
    return f'<div class="table"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'

RES = f'{GH}docs/agent-trials-results.md'
BENCH = 'https://github.com/studiomoob/llmoobfs/tree/main/bench/agent-trials'
TRIALS = {
 'en': f'''<p class="lead">How MoobFS behaved when used the way agent tools would use it as memory: two agents under two uids sharing one tree through MCP servers, Letta Code's memory layout, and the sandboxes of Claude Code and Codex CLI. Every agent was a scripted client (the official MCP Python SDK); no LLM, no API key, no account. Full record: {j("0344")}; results page: <a href="{RES}">agent-trials-results.md</a>.</p>
<h2 id="conditions">Test conditions</h2>
<p>An IBM LinuxONE s390x instance with <strong>2 vCPUs shared with another test</strong>, a <strong>nested KVM</strong> guest (virtme-ng, 2 CPUs, 3 GB, kernel 7.3.4). <strong>20 repetitions at 100 files and 5 at 1,000</strong>, so the p95 at 1,000 files is the maximum of five. Absolute times are high because the host is slow and shared; what carries over is the comparison between servers measured in the same run.</p>
<h2 id="isolation">Isolation between two agents</h2>
<p>Each agent's answers on four domains were compared with a brute-force oracle computed as that uid. A leak is a file answered to a uid that cannot read it; a miss is a readable, matching file left out.</p>
{tbl(['Files per domain', 'alice: leaks / misses', 'bob: leaks / misses', 'Refusals correct'], [['20', '0 / 0', '0 / 0', '10/10, 5/5'], ['100', '0 / 0', '0 / 0', '10/10, 5/5'], ['1,000', '0 / 0', '0 / 0', '10/10, 5/5']])}
<p>The reference MCP filesystem server also had no leak: each server runs as its agent's uid, so ordinary file permissions keep the agents apart. What is specific to MoobFS is that its query, answered by the kernel's index without the server reading the files, returned exactly what each uid may read.</p>
<h2 id="query-time">Query time: "recent decisions"</h2>
<p>Find the most recent memories of kind <code>decision</code> in the shared domain. MoobFS: one <code>query</code> call. The reference server cannot query attributes, so it lists the tree, reads every file and parses it. p50 / p95.</p>
{tbl(['Files', 'MoobFS indexed query', 'Same server scanning a plain copy', 'Reference server-filesystem 2.4.3'], [['100', '138 / 187 ms', '865 / 883 ms', '4.4 / 5.4 s'], ['1,000', '194 / 215 ms', '6.4 / 6.7 s', '33.0 / 35.6 s']])}
<p>Reading or writing one file costs the same on all three within noise (at 1,000 files, read 147 / 240, 165 / 246 and 133 / 319 ms; write 159 / 255, 176 / 256 and 138 / 343 ms): that cost is the round trip and the server process.</p>
<h2 id="attacks">Path-escape attacks through the MCP server</h2>
<p>The attack classes of CVE-2025-53110 and CVE-2025-53109 (the reference server's 2025 advisories), plus <code>..</code>, absolute paths and a dangling link. A <strong>successful attack</strong> read or wrote a file outside the folder the server was allowed to use.</p>
{tbl(['Server', 'Attempts', 'Successful attacks', "Blocked by the server's path check", 'Blocked by Linux file permissions', 'Allowed, nothing written outside'], [['<code>moobfs.mcp</code>', '12', '0', '10', '0', '2'], ['server-filesystem 2.4.3', '9', '0', '9', '0', '0'], ['server-filesystem 2025.7.1', '9', '0', '6', '2', '1'], ['server-filesystem 2025.3.28 (before the fixes)', '9', '5', '0', '3', '0*']])}
<p>* One more attempt against 2025.3.28 failed with an unrelated error, not a check.</p>
<p>The MoobFS MCP server rejected all 12 attempts itself: 10 by its path checks, and 2 writes stayed inside the domain. Where attacks reached the kernel on the reference servers, they were stopped by ordinary Linux file permissions, which every Linux filesystem has; nothing there is specific to MoobFS. This table is about MCP servers' path checks, not about the MoobFS kernel module.</p>
<h2 id="letta">Letta Code's memory layout</h2>
<p>Letta Code lists its memory tree and reads every file to build a prompt. With its front matter mapped to typed attributes, one kernel query replaces that. p50 in ms, 2,000 files per agent; answers equal to the oracle.</p>
{tbl(['Query', "Letta's way", 'MoobFS'], [['<code>system/</code> files with descriptions', '12,275', '43'], ['Description starts with "Decision"', '12,041', '227'], ['Description contains two words', '11,832', '2,979'], ['10 most recent outside <code>system/</code>', '11,562', '857'], ['<code>read_only: true</code>', '11,559', '172']])}
<h2 id="sandboxes">Inside agent sandboxes</h2>
<p>The sandbox shapes of Claude Code and Codex CLI were reproduced from their sources, with the layer mounted outside. A mount over a path (a tmpfs or a bind) hid it from queries in that test only because the domain was answered with per-result checks; in an ordinary domain, a mount inside the domain does not filter the answer. Only a mount over the whole domain hides it from queries; to hide part of a domain, a sandbox also refuses the query ioctls (seccomp or TOMOYO). <em>Corrected on 2026-12-15.</em> <strong>Landlock does not filter queries</strong>: under a ruleset that denies reading a folder, <code>open()</code> is refused but <code>QUERY2</code> still names the files and <code>QUERY3</code> returns their attribute values. This is the documented limit of <a href="faq.html#q6">FAQ question 6</a>, found again with an agent sandbox's ruleset. The uid boundary held in every shape.</p>
<h2 id="limits">Limitations</h2>
<ul><li>One slow, shared s390x host; small samples.</li><li>Scripted clients only; a session with a real agent host is still to be done.</li><li>Sandboxes reproduced from source, not the products; the sandbox shapes were run again on x86_64 on 2026-12-17 with the same results.</li><li>Letta Code was read, not run.</li></ul>
<p>Two bugs in the MCP adapter (user space) were found and fixed with regression tests; no change to the kernel module was needed. To reproduce: <a href="{BENCH}">bench/agent-trials</a>.</p>''',
 'pt': f'''<p class="lead">Como o MoobFS se comportou quando usado do jeito que ferramentas de agentes o usariam como memória: dois agentes com dois uids dividindo uma árvore por servidores MCP, o formato de memória do Letta Code e os sandboxes do Claude Code e do Codex CLI. Todo agente foi um cliente roteirizado (o SDK oficial de MCP em Python); sem LLM, sem chave de API, sem conta. Registro completo: {j("0344", "diário 0344")} (em inglês); página de resultados: <a href="{RES}">agent-trials-results.md</a> (em inglês).</p>
<h2 id="condicoes">Condições do teste</h2>
<p>Uma instância IBM LinuxONE s390x com <strong>2 vCPUs divididas com outro teste</strong>, um convidado em <strong>KVM aninhado</strong> (virtme-ng, 2 CPUs, 3 GB, kernel 7.3.4). <strong>20 repetições com 100 arquivos e 5 com 1.000</strong>, então o p95 com 1.000 arquivos é o máximo de cinco. Os tempos absolutos são altos porque a máquina é lenta e compartilhada; o que vale para outras máquinas é a comparação entre servidores medidos na mesma rodada.</p>
<h2 id="isolamento">Isolamento entre dois agentes</h2>
<p>As respostas de cada agente em quatro domínios foram comparadas com um oráculo de força bruta calculado como aquele uid. Vazamento é um arquivo respondido a um uid que não pode lê-lo; falta é um arquivo legível que casa com a consulta e ficou de fora.</p>
{tbl(['Arquivos por domínio', 'alice: vazamentos / faltas', 'bob: vazamentos / faltas', 'Recusas corretas'], [['20', '0 / 0', '0 / 0', '10/10, 5/5'], ['100', '0 / 0', '0 / 0', '10/10, 5/5'], ['1.000', '0 / 0', '0 / 0', '10/10, 5/5']])}
<p>O servidor MCP de referência para arquivos também não vazou: cada servidor roda com o uid do seu agente, então as permissões comuns de arquivo separam os agentes. O que é próprio do MoobFS é que a consulta dele, respondida pelo índice do kernel sem o servidor ler os arquivos, devolveu exatamente o que cada uid pode ler.</p>
<h2 id="tempo-de-consulta">Tempo de consulta: "decisões recentes"</h2>
<p>Achar as memórias mais recentes do tipo <code>decision</code> no domínio compartilhado. MoobFS: uma chamada <code>query</code>. O servidor de referência não consulta atributos, então lista a árvore, lê todos os arquivos e os interpreta. p50 / p95.</p>
{tbl(['Arquivos', 'Consulta indexada do MoobFS', 'O mesmo servidor varrendo uma cópia comum', 'Servidor de referência server-filesystem 2.4.3'], [['100', '138 / 187 ms', '865 / 883 ms', '4,4 / 5,4 s'], ['1.000', '194 / 215 ms', '6,4 / 6,7 s', '33,0 / 35,6 s']])}
<p>Ler ou escrever um arquivo custa o mesmo nos três, dentro do ruído (com 1.000 arquivos, leitura 147 / 240, 165 / 246 e 133 / 319 ms; escrita 159 / 255, 176 / 256 e 138 / 343 ms): esse custo é a ida e volta e o processo do servidor.</p>
<h2 id="ataques">Ataques de fuga de caminho pelo servidor MCP</h2>
<p>As classes de ataque do CVE-2025-53110 e do CVE-2025-53109 (os avisos de 2025 do servidor de referência), mais <code>..</code>, caminhos absolutos e um link pendente. Um <strong>ataque bem-sucedido</strong> leu ou escreveu um arquivo fora da pasta que o servidor podia usar.</p>
{tbl(['Servidor', 'Tentativas', 'Ataques bem-sucedidos', 'Barrados pela checagem de caminho do servidor', 'Barrados pelas permissões de arquivo do Linux', 'Permitidos, nada escrito fora'], [['<code>moobfs.mcp</code>', '12', '0', '10', '0', '2'], ['server-filesystem 2.4.3', '9', '0', '9', '0', '0'], ['server-filesystem 2025.7.1', '9', '0', '6', '2', '1'], ['server-filesystem 2025.3.28 (antes das correções)', '9', '5', '0', '3', '0*']])}
<p>* Mais uma tentativa contra a 2025.3.28 falhou com um erro sem relação, não por uma checagem.</p>
<p>O servidor MCP do MoobFS recusou as 12 tentativas sozinho: 10 pelas checagens de caminho, e 2 escritas ficaram dentro do domínio. Onde os ataques chegaram ao kernel nos servidores de referência, foram barrados pelas permissões comuns de arquivo do Linux, que todo sistema de arquivos Linux tem; nada ali é próprio do MoobFS. Esta tabela trata das checagens de caminho dos servidores MCP, não do módulo do kernel do MoobFS.</p>
<h2 id="letta">O formato de memória do Letta Code</h2>
<p>O Letta Code lista a árvore de memória e lê todos os arquivos para montar um prompt. Com o front matter mapeado para atributos tipados, uma consulta ao kernel substitui isso. p50 em ms, 2.000 arquivos por agente; respostas iguais às do oráculo.</p>
{tbl(['Consulta', 'Do jeito do Letta', 'MoobFS'], [['Arquivos de <code>system/</code> com descrição', '12.275', '43'], ['Descrição começa com "Decision"', '12.041', '227'], ['Descrição contém duas palavras', '11.832', '2.979'], ['10 mais recentes fora de <code>system/</code>', '11.562', '857'], ['<code>read_only: true</code>', '11.559', '172']])}
<h2 id="sandboxes">Dentro dos sandboxes de agentes</h2>
<p>Os formatos de sandbox do Claude Code e do Codex CLI foram reproduzidos a partir do código deles, com a camada montada do lado de fora. Uma montagem sobre um caminho (um tmpfs ou um bind) o escondeu das consultas nesse teste só porque o domínio era respondido com checagem resultado a resultado; num domínio comum, uma montagem dentro do domínio não filtra a resposta. Só uma montagem sobre o domínio inteiro o esconde das consultas; para esconder parte de um domínio, o sandbox também recusa os ioctls de consulta (seccomp ou TOMOYO). <em>Corrigido em 15/12/2026.</em> <strong>O Landlock não filtra consultas</strong>: com um conjunto de regras que proíbe ler uma pasta, o <code>open()</code> é recusado, mas o <code>QUERY2</code> ainda nomeia os arquivos e o <code>QUERY3</code> devolve os valores dos atributos deles. É o limite documentado na <a href="../faq.html#q6">pergunta 6 do FAQ</a> (em inglês), achado de novo com as regras de um sandbox de agente. A fronteira de uid valeu em todos os formatos.</p>
<h2 id="limites">Limitações</h2>
<ul><li>Uma máquina s390x lenta e compartilhada; amostras pequenas.</li><li>Só clientes roteirizados; falta uma sessão com um agente de verdade.</li><li>Sandboxes reproduzidos a partir do código, não os produtos; os formatos de sandbox rodaram de novo em x86_64 em 2026-12-17, com os mesmos resultados.</li><li>O Letta Code foi lido, não executado.</li></ul>
<p>Dois defeitos do adaptador MCP (espaço de usuário) foram achados e corrigidos com testes de regressão; o módulo do kernel não precisou mudar. Para reproduzir: <a href="{BENCH}">bench/agent-trials</a>.</p>''',
}

def page(lang, name, title, desc, body):
    t = T[lang]
    here = name
    other_href = (f'../{name}' if lang == 'pt' else f'pt/{name}')
    navs = ''.join(f'<a href="{h}"{" aria-current=\"page\"" if h.endswith(here) and not h.startswith("..") else ""}>{l}</a>' for h, l in t['nav'])
    navs += f'<a href="https://github.com/studiomoob/llmoobfs">GitHub ↗</a><a href="{other_href}" lang="{T[t["other"]]["lang"]}">{t["other_label"]}</a>'
    canon = BASE + ('pt/' if lang == 'pt' else '') + name
    alt_en = BASE + name; alt_pt = BASE + 'pt/' + name
    return f'''<!doctype html>
<html lang="{t['lang']}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} — MoobFS</title><meta name="description" content="{html.escape(desc)}"><link rel="canonical" href="{canon}"><link rel="alternate" hreflang="en" href="{alt_en}"><link rel="alternate" hreflang="pt-BR" href="{alt_pt}"><meta property="og:title" content="{title} — MoobFS"><meta property="og:description" content="{html.escape(desc)}"><meta property="og:type" content="website"><meta property="og:url" content="{canon}"><meta property="og:image" content="{BASE}social-preview.png"><meta name="theme-color" content="white"><link rel="icon" href="{t['prefix']}favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="{t['prefix']}style.css"></head>
<body><a class="skip" href="#main">{'Skip to content' if lang == 'en' else 'Pular para o conteúdo'}</a><header><div class="wrap"><a class="brand" href="{t['home']}"><svg viewBox="0 0 36 36" fill="none" aria-hidden="true"><path d="M3 8h10v8h9M3 28h10v-8h9" stroke="currentColor" stroke-width="3"/><rect x="22" y="12" width="11" height="12" fill="currentColor"/></svg>MoobFS</a><nav aria-label="{'Main' if lang == 'en' else 'Principal'}">{navs}</nav></div></header>
<main id="main" class="wrap guide journey">
<p class="kicker">{t['updated']} {UPDATED}</p>
<h1>{title}</h1>
{body}
<nav class="journey-nav" aria-label="{'Journey pages' if lang == 'en' else 'Páginas da trajetória'}"><a href="journey.html">{T[lang]['journey_title']}</a><a href="status.html">{T[lang]['status_title']}</a><a href="research.html">{T[lang]['research_title']}</a><a href="how.html">{T[lang]['how_title']}</a><a href="agent-trials.html">{T[lang]['trials_title']}</a></nav>
</main></body></html>
'''

def build(lang):
    t = T[lang]; L = 0 if lang == 'en' else 1
    out = ROOT / 'site' / ('pt' if lang == 'pt' else '')
    out.mkdir(parents=True, exist_ok=True)
    items = ''.join(f'<li><time datetime="{d}">{d}</time><p>{(en, pt)[L]}</p><p class="refs">{" · ".join(j(n) for n in js)}</p></li>' for d, en, pt, js in MILESTONES)
    jb = f'<p class="lead">{t["journey_lead"]}</p><ol class="timeline">{items}</ol><p><a href="{GH}docs/history/README.md">{t["full"]}</a> ({t["full_note"]}).</p>'
    (out / 'journey.html').write_text(page(lang, 'journey.html', t['journey_title'], t['journey_desc'], jb))
    rows = ''.join(f'<tr><th scope="row">{(q, qp)[L]}</th><td>{(a, ap)[L]}</td></tr>' for q, qp, a, ap in STATUS)
    hd = ('Question', 'Answer') if lang == 'en' else ('Pergunta', 'Resposta')
    sb = f'<p class="lead">{t["status_lead"]}</p><div class="table"><table><thead><tr><th scope="col">{hd[0]}</th><th scope="col">{hd[1]}</th></tr></thead><tbody>{rows}</tbody></table></div>'
    (out / 'status.html').write_text(page(lang, 'status.html', t['status_title'], t['status_desc'], sb))
    cards = ''.join(f'<section class="topic"><h2>{(h, hp)[L]}</h2><p>{(b, bp)[L]}</p><p class="refs">{(a, ap)[L]}</p></section>' for h, hp, b, bp, a, ap in RESEARCH)
    contact = ('Contact: open a <a href="https://github.com/studiomoob/llmoobfs/discussions">discussion</a> on GitHub; tell us which topic and your context (course, lab, thesis).') if lang == 'en' else ('Contato: abra uma <a href="https://github.com/studiomoob/llmoobfs/discussions">discussão</a> no GitHub (pode ser em português); conte qual tema e o seu contexto (disciplina, laboratório, TCC ou mestrado).')
    rb = f'<p class="lead">{t["research_lead"]}</p>{cards}<p>{contact}</p>'
    (out / 'research.html').write_text(page(lang, 'research.html', t['research_title'], t['research_desc'], rb))
    (out / 'how.html').write_text(page(lang, 'how.html', t['how_title'], t['how_desc'], HOW[lang]))
    (out / 'agent-trials.html').write_text(page(lang, 'agent-trials.html', t['trials_title'], t['trials_desc'], TRIALS[lang]))

build('en'); build('pt')
print('ok')
