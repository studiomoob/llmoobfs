# MoobFS

**A memória de um agente como arquivos comuns que o kernel consegue consultar, com as permissões de arquivo decidindo quem vê o quê.**

[Site do projeto](https://studiomoob.github.io/llmoobfs/) · [Medições](docs/history/0317-m4-final-report.md) · [Experimente numa VM](#experimente-numa-vm) · [Instalar](docs/operations.md) · [Estado](docs/status.pt-BR.md) · [Como ajudar](docs/help-wanted.md) · [Índice da documentação](docs/README.md) · [FAQ](docs/faq.md) · [Roadmap](ROADMAP.md) · [English](README.md)

[![CI](https://github.com/studiomoob/llmoobfs/actions/workflows/ci.yml/badge.svg)](https://github.com/studiomoob/llmoobfs/actions/workflows/ci.yml)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/studiomoob/llmoobfs/badge)](https://scorecard.dev/viewer/?uri=github.com/studiomoob/llmoobfs)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/15408/badge)](https://www.bestpractices.dev/projects/15408)
[![DOI Zenodo: snapshot experimental](https://zenodo.org/badge/DOI/10.5281/zenodo.23514721.svg)](https://doi.org/10.5281/zenodo.23514721)

> Este arquivo é um espelho de cortesia do [README em inglês](README.md), que prevalece em caso
> de diferença ([ADR-0010](docs/decisions/0010-english-everywhere.md)).

> **Experimental. Não é para produção.** Código de kernel ainda não revisado por inteiro por um humano independente,
> testado em VMs em três séries de kernel (6.12; a 7.0 do Ubuntu, e a 7.3 do Debian, do Arch Linux, do Fedora 45 e do openSUSE Tumbleweed, só para o módulo da camada). Use só numa VM descartável ou num host de teste
> dedicado. O estado atual, o que entrou desde a última tag e os defeitos que essa tag ainda tem
> estão na [página de estado](docs/status.pt-BR.md); os limites, em [Limitações](#limitações).

## O problema

Um agente de LLM que lembra entre sessões costuma guardar as memórias como arquivos e, ao lado
deles, um banco ou índice que registra o que cada uma é: o tipo, o projeto, a data. A aplicação
precisa manter os dois em sincronia a cada escrita. E qual usuário ou agente pode ver qual memória
é decidido no código da aplicação, não pelo sistema operacional, que já guarda as permissões dos
arquivos.

## O que é o MoobFS

O MoobFS é um módulo experimental do kernel Linux (GPL-2.0, sem FUSE, sem daemon) que se empilha
sobre um diretório de ext4, btrfs ou XFS e leva essas duas tarefas para o sistema de arquivos. Ele
tem três partes:

1. **Atributos tipados em arquivos comuns.** Uma memória é um arquivo; seus campos são atributos
   estendidos `user.moob.*`, cada um com um tipo que o kernel verifica na escrita. Sem o módulo, o
   diretório continua sendo uma árvore comum que `grep`, `getfattr`, `git` e `rsync` leem.
2. **Um índice no kernel.** O módulo indexa esses atributos em RAM e atualiza o índice quando um
   atributo é escrito. Nada é varrido na montagem: a primeira consulta a um diretório constrói a
   parte do índice daquele diretório, que é liberada de novo quando falta memória.
3. **Uma consulta limitada por diretório e autorizada pelas permissões de arquivo.** Um `ioctl`
   (`QUERY2`) num diretório responde a até quatro comparações unidas por E, opcionalmente
   ordenadas por um atributo. Ele responde só arquivos que quem chama pode ler, como as permissões
   decidem quando a consulta roda ([propriedade de segurança](#propriedade-de-segurança), com suas
   hipóteses).

Ele guarda e encontra memórias. Escolher o que é relevante, embeddings, ranqueamento e montagem do
prompt ficam na aplicação.

Nas consultas em lote, use as saídas somente após sucesso; descarte todos os resultados
e cursores de saída em caso de erro ([contrato do cliente](docs/client-contract.md#6-writing-and-querying),
[escopo do teste](docs/testing.md), diário 0173).

## Propriedade de segurança

Para todo chamador e toda resposta de `QUERY2`, `QUERY2_BATCH` ou `QUERY3` num diretório de
domínio, ou num diretório abaixo dele com `MOOB_QUERY2_F_SCOPED`, cada arquivo nomeado é um que o
chamador poderia, no início da chamada, alcançar listando os diretórios a partir daquele, abrir para leitura e ler com `getxattr` através da camada, e cada
valor projetado é um que o `getxattr` lhe daria. As hipóteses fazem parte da afirmação: nada foi
mudado por trás da camada desde que o domínio foi construído; nenhuma montagem dentro do domínio
esconde parte dele do chamador; LSMs baseados em caminho (AppArmor, Landlock) não são consultados;
a autorização vale quando a chamada roda, não depois; o root e quem monta são confiáveis; a camada é
montada com `CAP_SYS_ADMIN`, e montagens em user namespace e idmapped são recusadas. Ela promete o
que uma resposta pode conter, não que contenha todo resultado legível, e não cobre códigos de erro
nem tempo como canais: um canal de contagem pelo `E2BIG` e a admissão de construção pelo uid real
são exceções registradas. Cada parte está marcada como testada, verificada num modelo limitado ou
argumentada e não testada: [docs/security-property.md](docs/security-property.md) (em inglês).

## É para você?

**Vale experimentar ou avaliar se** você constrói um sistema de memória para agentes, ou qualquer
programa que guarda registros como arquivos com alguns campos, no Linux, e quer que o sistema
operacional (donos, modos, ACLs) decida qual usuário ou agente vê qual registro, e que o kernel
responda "quais arquivos deste diretório têm `kind = decision`" sem um segundo banco mantido em
sincronia.

**Ainda não se** você precisa de garantias de produção, de um kernel diferente do
`6.12.111+deb13-amd64`, do `6.12.113+deb13-amd64`, do `6.12.115+deb13.1-amd64`, do
`6.12.122+deb13-amd64`, do `7.3.3+deb14-amd64` ou do `7.3.4+deb14-amd64` do Debian, da série `7.0.0-*-generic` do Ubuntu 26.04 (testada no
`7.0.0-43-generic`) e da série 7.3 do Arch Linux (`7.3.*-arch1-*`, testada no `7.3.9-arch1-1`), do Fedora 45 (`7.3.*-*.fc45.x86_64`, testada no `7.3.9-300.fc45.x86_64`) e do openSUSE Tumbleweed (`7.3.*-*-default`, testada no `7.3.10-1-default`), de macOS ou Windows, de um container sem root que monte sozinho,
de busca semântica ou vetorial, ou de um lugar para dados que não pode perder. Nesses casos, SQLite
ou arquivos comuns são a melhor escolha ([when-not-to-use.md](docs/when-not-to-use.md)).

## Formas de experimentar

| Caminho | Precisa de | Onde |
| --- | --- | --- |
| Ver funcionando numa VM descartável; nada é instalado na sua máquina | Docker; 7 a 8 minutos num runner x86-64, mais no Apple Silicon | [Experimente numa VM](#experimente-numa-vm) |
| Instalar num host de teste dedicado, montar no boot, dar diretórios aos usuários | Debian 13 com kernel `6.12.113+deb13-amd64` (instalação nova), `6.12.122+deb13-amd64` (instalação atualizada), `6.12.115+deb13.1-amd64` ou `6.12.111+deb13-amd64`, ou o `7.3.4+deb14-amd64` ou o `7.3.3+deb14-amd64` do Debian (sid, só o módulo da camada); ou Ubuntu 26.04 (ou 24.04 com o kernel HWE) num kernel `7.0.0-*-generic`, testado no `7.0.0-43-generic` (só o módulo da camada); ou Arch Linux, Fedora 45 ou openSUSE Tumbleweed num kernel 7.3 da sua linha em [docs/matrix-and-limits.md](docs/matrix-and-limits.md) (só o módulo da camada), root, Secure Boot desligado (ou os pacotes DKMS experimentais do repositório apt assinado do projeto, com o módulo assinado por uma chave que você cadastra) | [docs/operations.md](docs/operations.md) (em inglês) |
| Dar a cada agente num container Docker ou Podman a sua própria memória | Uma montagem no host; o container recebe o seu diretório de domínio com o uid do dono | [docs/container-integration.md](docs/container-integration.md) (em inglês) |
| Consultar pelo terminal ou por um script | O comando `moobfs`, instalado pelo guia do host de teste: `moobfs query <domínio> kind eq string decision` | [docs/tools.md](docs/tools.md#moobfs) (em inglês) |
| Usar a partir do seu programa | Arquivos, `setxattr` e um ioctl, ou a biblioteca Python experimental `moobfs`, no PyPI desde 22/12/2026 (`pip install moobfs`; ADR-0059), que dá as mesmas respostas sem o módulo e acrescenta IN, OR e mais de quatro termos sobre as respostas do kernel (diário 0341) | [python/README.md](python/README.md) (em inglês), [client-contract.md](docs/client-contract.md) |

## Quatro números

Do [relatório final do M4](docs/history/0317-m4-final-report.md) (diário 0317): o módulo atual,
30 repetições por série com intervalos bootstrap de 95 %, ext4, btrfs e XFS abaixo da camada,
dados sintéticos em três perfis, tudo numa só máquina (dedicada, Debian 13, kernel 6.12.111,
frequência de CPU fixa). Salvo indicação: ext4, perfil 8, 60 000 arquivos em oito domínios.

| | O quê | Condição | Fonte |
| --- | --- | --- | --- |
| **0,27 a 0,58** | Tempo do `QUERY2` em relação ao SQLite com cache de 256 MiB, a melhor configuração do SQLite medida, em cinco formatos de consulta num domínio | Mais rápido nas 180 comparações, contra o SQLite em três configurações e um índice por domínio em espaço de usuário, nos três sistemas de baixo e nos perfis 6, 8 e 16; as mesmas contagens em todos os sistemas e em todas as rodadas | [relatório, pergunta 1](docs/history/0317-m4-final-report.md) |
| **+227 a +406 %** | As três consultas sem ordem num domínio que passou à checagem resultado a resultado (um diretório com permissões diferentes das do seu domínio, até a próxima montagem) | Aí mais lento que o SQLite nesses três formatos: 506 contra 271 µs em `namespace AND agent`; os formatos ordenados dos 20 primeiros custam +89 % e +18,5 % e empatam com o SQLite ou ganham dele | [relatório, pergunta 1](docs/history/0317-m4-final-report.md), [0319](docs/history/0319-fallback-chunk.md) |
| **3 µs; 3 a 21 µs** | Mais ou menos o que a camada acrescenta a uma leitura, e a uma mudança de atributo (a atualização do índice), contra o sistema de baixo puro | 10 000 arquivos, 4 processos; uma criação durável não muda no ext4 e no XFS (+1,4 % no btrfs) | [relatório, pergunta 2](docs/history/0317-m4-final-report.md) |
| **2,3 s** | A primeira `QUERY2` num domínio de 7 459 arquivos constrói o índice dele, cache frio (p50, ext4; 1,2 s no XFS, 0,3 s no btrfs; 107 a 192 ms com cache quente) | A montagem em si leva 3,3 ms com cache quente e 275 a 330 ms com cache frio | [relatório, pergunta 2](docs/history/0317-m4-final-report.md) |

Mais dois custos: sob escritas concorrentes, consultas longas da montagem inteira fazem as
mudanças de atributo esperar (4,6 ms com 100 processos desde que a consulta cede a trava do
índice a quem escreve, 11,4 ms antes; diário 0321), e ler os atributos dos resultados, que
o SQL devolve na mesma chamada, levou de 34 a 68 vezes o tempo da própria consulta; o `QUERY3`
agora devolve até quatro deles com os resultados (diário 0318). Mais em
[O que foi medido](#o-que-foi-medido).

## Veja funcionando

Cada diretório de primeiro nível da montagem é um domínio de permissão. O root marca quatro
arquivos de memória; depois a Alice (uid 1001) consulta. Ela vê a própria memória, não consegue
entrar no domínio do Bob e não pode rodar a consulta da montagem inteira, que é para
administradores:

```text
# (prepared on the lower ext4: alice/ uid 1001 0700, bob/ uid 1002 0700, team/ 0755)
# mount -t moobfs_layer -o lower=/lower none /mnt/layer
# moobfs-attr set /mnt/layer/alice/cache.md kind string decision
# moobfs-attr set /mnt/layer/bob/deploy.md kind string decision
# moobfs-attr set /mnt/layer/team/style.md kind string decision
# moobfs-attr set /mnt/layer/team/salary.md kind string decision
# moobfs-attr list /lower/alice/cache.md
kind	string	decision
# stat -c '%A %u %n' /mnt/layer/team/*
-rw------- 1002 /mnt/layer/team/salary.md
-rw-r--r-- 0 /mnt/layer/team/style.md
# query --uid 1001 /mnt/layer/alice q2 kind eq string decision
16	cache.md
# query --uid 1001 /mnt/layer/team q2 kind eq string decision
18	style.md
# query --uid 1001 /mnt/layer/bob q2 kind eq string decision
open: Permission denied
# query --uid 1001 /mnt/layer kind eq string decision
MOOB_IOC_QUERY: Operation not permitted
# query /mnt/layer kind eq string decision
16	alice/cache.md
17	bob/deploy.md
18	team/style.md
19	team/salary.md
```

No domínio compartilhado `team/` ela recebe só o `style.md`. O `salary.md` só o Bob lê, e um
domínio indexa apenas arquivos que todos os que podem entrar nele conseguem ler; por isso ele fica
fora do índice de `team/` para qualquer chamador, inclusive o Bob e o root. Arquivos privados ficam
num domínio próprio ([spec-query-v2](docs/spec-query-v2.md) §3).

Esta é a saída real da etapa de demonstração da suíte de VM do projeto (Debian 6.12.111 no QEMU,
ext4 por baixo): as linhas `DEMO| ` de `build/vm/console.log` sem o prefixo, e sem as duas
chamadas `GET_INFO` do final. Linhas que começam com `#` são comandos executados como root. `query`
é o cliente de teste em [`tests/query.c`](tests/query.c), usado nesta demonstração; a CLI de uso geral é `moobfs` (diário 0198). `--uid 1001`
troca para esse usuário antes da chamada, e a forma `q2` é o `MOOB_IOC_QUERY2` num diretório de
domínio. O script é o bloco de demonstração de [`vm/suite.sh`](vm/suite.sh). Para obter essa saída
na sua própria execução, veja [Experimente numa VM](#experimente-numa-vm).

## Estado

**Experimental. Só tags de pré-lançamento do código-fonte; a mais recente, `v0.8.0-experimental`
(2026-12-25), é a primeira tag da etapa 3, o lançamento público
([ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md); sua campanha de 72 horas de syzkaller passou em 2026-12-25: nenhum relato em aberto, cobertura estabilizada e o replay terminado). A etapa 2, a prévia
técnica, foi aberta pela `v0.6.0-experimental` (2026-11-15) antes de qualquer reprodução independente
([ADR-0039](docs/decisions/0039-stage-2-declared-reproduction-pending.md)), que veio em
2026-11-18: Marcelo Jorge Vieira reproduziu as Partes A, B e C na `v0.6.1-experimental` no seu
próprio host com KVM, com seis achados ([diário 0306](docs/history/0306-first-independent-reproduction.md)). A tag mais recente contém as correções
dos achados F1 a F17 do ADR-0011, inclusive as cotas justas do F2, e dos GHSA-w7w8-m49c-vrvr, GHSA-59qj-q6gj-8p72,
GHSA-vv68-5wvq-3c3q e GHSA-hprj-f5m6-vr5j. Não é para produção.** A `v0.6.2-experimental` e as
tags anteriores têm o GHSA-59qj-q6gj-8p72 (severidade moderada), o GHSA-vv68-5wvq-3c3q e o
GHSA-hprj-f5m6-vr5j (severidade baixa). A `v0.6.0-experimental` tem o GHSA-w7w8-m49c-vrvr (severidade baixa,
[SECURITY.md](SECURITY.md)). A `v0.5.0-experimental` (2026-10-28) não tem as cotas justas do F2 nem as correções
posteriores ([changelog](CHANGELOG.md)). A tag anterior a ela, `v0.4.1-experimental` (2026-10-20),
tinha F1 a F12; achados posteriores a afetam e estão corrigidos a partir da
`v0.5.0-experimental`: flags de estado do arquivo desatualizadas depois de `F_SETFL` e erros de leitura de
atributo tomados como "sem atributo" ao indexar (revisão [0144](docs/history/0144-independent-review.md),
R1 e R2), um chmod durante a primeira construção de um domínio, que podia deixar o arquivo nas
respostas do `QUERY2` para usuários que já não conseguem lê-lo (diários
[0151](docs/history/0151-review-d110d4e.md), [0152](docs/history/0152-chmod-during-build-fixed.md)),
os três relatos privados de 2026-10-27 listados abaixo e uma ACL mínima gravada por fora do VFS
que o índice julgava pelos bits de modo (F17, diário [0222](docs/history/0222-term-padding-admin-test-extended-acl.md)).
Fatos em 2026-12-27:

- **Etapa 3 (pública), cumprida** *(2026-12-25, com a `v0.8.0-experimental`; em andamento desde 2026-12-12)*: os critérios estão fixados pelo
  [ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md) (diário
  [0323](docs/history/0323-stage-3-audit.md)). Feito: uma revisão independente assistida por IA
  do `QUERY3` e do ADR-0048 (um achado corrigido), as quatro exceções reabertas, o item S11 do
  roadmap de segurança ([0324](docs/history/0324-s11-m3-m4-surfaces.md)) e o teste de pacotes com a atualização de kernel pelo DKMS, sob Secure Boot, no Debian 13, no
  sid (a linha do Debian 14, 7.3) e no Ubuntu 26.04 (7.0)
  ([0325](docs/history/0325-b53-merge-and-dkms-upgrade.md)). Feito em 2026-12-17: a campanha contínua
  de 72 horas de syzkaller ([ADR-0051](docs/decisions/0051-continuous-syzkaller-campaign.md)), de
  2026-12-14 a 2026-12-17 na árvore integrada, terminou sem crash e com a cobertura estabilizada
  ([0327](docs/history/0327-stage3-syzkaller-campaign.md)). *Nota, 2026-12-18:* ela não conta
  para uma tag da `main`, cujo `layer/` mudou depois dela (um apelido de tipo para o Linux 7.4 e a
  string de versão); a tag da etapa 3 espera uma nova campanha de 72 horas depois do item E14 do
  roadmap (ADR-0054). *Atualização, 2026-12-21 (diário 0363):* a tag da etapa 3 será a `v0.8.0-experimental`; a campanha roda na `main` depois que a versão `0.8.0` do módulo e as chamadas com escopo da descrição do syzkaller entrarem, e seu replay precisa terminar; não iniciada. *Atualização, 2026-12-21 (diário 0365):* o commit de lançamento da `v0.8.0-experimental` está preparado. *Atualização, 2026-12-25 (diário 0363):* a campanha de syzkaller da etapa 3 (ADR-0051) passou no retrato `main-4a01a26f`, cujo `layer/` e cabeçalho da UAPI são iguais aos da tag: 72 horas de fuzzing de 2026-12-21 20:41 a 2026-12-24 20:41, horário de Brasília, 2.896.341 execuções, nenhum relato em aberto, cobertura 15.949 sem crescimento nas últimas 7 horas e um replay terminado de 1.164 programas.
- **Kernels**, em VM, a cada pull request: Debian 6.12.111, 6.12.113, 6.12.115, 6.12.122, 7.3.3 e 7.3.4, o
  7.0.0-43 do Ubuntu 26.04, o 7.3.9-arch1-1 do Arch, o 7.3.9-300 do Fedora 45 e o 7.3.10-1 do
  Tumbleweed no QEMU (os três últimos desde 2026-12-19, [diário 0360](docs/history/0360-matrix-arch-fedora-tumbleweed.md); o do Tumbleweed no 7.3.10 desde 2026-12-28, [diário 0383](docs/history/0383-tumbleweed-7-3-10.md)), e os upstream 6.12.116, 7.0.14, 7.3.3 e 7.3.4 sob
  KASAN/UBSAN/lockdep; no 7.0 e no 7.3 só o módulo da camada; x86-64; sistemas de arquivos de
  baixo ext4, btrfs e XFS apenas. A matriz em uma página é
  [docs/matrix-and-limits.md](docs/matrix-and-limits.md) (em inglês). Exploratório, sem
  suporte: s390x big-endian no IBM LinuxONE Community Cloud, onde a suíte completa passou sob
  KVM ([diário 0280](docs/history/0280-first-s390x-run.md)), e arm64 com emulação
  ([diário 0137](docs/history/0137-arm64-guest-boots-under-emulation.md)).
- **Testado com** injeção de falhas dentro do módulo, o grupo `quick` do fstests nos três sistemas
  de arquivos de baixo e o grupo `auto` com listas de exclusão justificadas,
  syzkaller (sete rodadas de seis horas, um defeito achado e corrigido, depois duas campanhas de
  72 horas sem relato, a segunda no código da tag: diários 0327, 0363), KCSAN (nenhuma corrida
  no módulo) e SELinux em modo enforcing, inclusive com a montagem feita por um domínio
  confinado (diários 0091, 0096, 0104, 0109, 0112, 0115, 0133, 0138, 0143, 0239, 0248, 0286).
  Todo achado das revisões assistidas por IA tem um teste de regressão que falha sem a correção,
  ou um motivo registrado para não ter ([docs/review-findings.md](docs/review-findings.md), em
  inglês).
- **Ainda sem revisão humana independente do código do kernel.** Foi pedida em 2026-10-13. O
  código do kernel foi verificado por ferramentas automáticas (a suíte sob KASAN, UBSAN e
  lockdep, KCSAN, syzkaller, fstests, fuzzing) e por revisões assistidas por IA, e por nenhum
  revisor humano independente ([ADR-0030](docs/decisions/0030-stage-2-review-criterion.md)). Um
  colaborador de fora revisou scripts, ferramentas e a biblioteca Python com um
  assistente de IA (2026-10-27, pull requests 161 a 163). Duas revisões do
  código, feitas por assistentes de IA ([diário 0111](docs/history/0111-review-5582e06.md),
  [diário 0114](docs/history/0114-second-inspection-of-5582e06.md)) e conferidas contra o kernel,
  acharam quatro defeitos de segurança (achados F9 a F12 do ADR-0011), relatados como avisos de
  segurança privados e corrigidos nos diários 0116 e 0117; nossos próprios testes e revisões
  acharam outros antes. Três relatos privados de um revisor externo (2026-10-27), assistidos por IA e
  triados pelo revisor, que escolheu onde olhar, reproduziu cada defeito e escreveu ou conferiu a
  correção, acharam o `QUERY2`
  nomeando arquivos sob um diretório só de busca (F15, [GHSA-95h9-j7c2-gcw6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-95h9-j7c2-gcw6)),
  registros de domínio e de arquivo respondidos para um número de inode reutilizado
  ([GHSA-756j-cgwq-gvwm](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-756j-cgwq-gvwm)) e um bit set-user-ID mantido depois de uma escrita
  (F16, [GHSA-6xf4-r246-92r6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-6xf4-r246-92r6)), corrigidos na `main` nos diários
  [0215](docs/history/0215-search-only-directories.md),
  [0216](docs/history/0216-domain-record-generation.md) e
  [0218](docs/history/0218-write-credentials-fsetid.md); a correção do F16 é do revisor. São defeitos reais, cada um reproduzido, corrigido e com
  teste de regressão. A `v0.5.0-experimental` tem essas correções; as tags até a `v0.4.1-experimental`
  carregam defeitos corrigidos depois ([changelog](CHANGELOG.md)).
- **As medições vêm de uma só máquina.** O relatório final do M4, o
  [diário 0317](docs/history/0317-m4-final-report.md), tem 30 repetições com intervalos em três
  sistemas de baixo; uma segunda máquina física não o repetiu. Não é uma afirmação geral de
  velocidade, e ele diz onde a camada perde.
- O índice vive **só em RAM** e não pode ir para o swap. Ele é construído por domínio na primeira
  consulta a cada um e liberado de novo sob pressão de memória ou para caber no orçamento, o
  consultado há mais tempo primeiro; uma consulta que precisa de todos os domínios (o `QUERY` da
  montagem inteira) custa o que a varredura da montagem custava.
- Uma construção sem privilégio também é limitada por `index_build_work`
  (padrão de 32.768 unidades acumuladas; quem monta pode escolher de 1.024 a
  65.536), por um prazo cooperativo de dez segundos de CPU de quem constrói,
  com um limite de 120 s de tempo decorrido, e por limites de frequência de
  reconstrução. O tempo de espera por um disco inferior lento não conta para
  os dez segundos
  ([ADR-0031](docs/decisions/0031-build-deadline-counts-cpu-time.md), aceito;
  o prazo anterior, de tempo decorrido, recusava builds num disco lento, diários
  0210 e 0238). O padrão recusa o domínio medido de 17 mil arquivos; os domínios
  de 25 mil arquivos do G5 se constroem com 65.536
  ([ADR-0020](docs/decisions/0020-configurable-query-build-work-per-mount.md)).
- Montar exige **`CAP_SYS_ADMIN` no namespace de usuário inicial**.
- **A interface pode mudar**, sem promessa de compatibilidade.

Para qualquer coisa além de uma VM descartável, SQLite ou arquivos comuns continuam sendo a
recomendação ([when-not-to-use.md](docs/when-not-to-use.md)). A lista completa está em
[Limitações](#limitações).

## Como ajudar

O projeto tem um mantenedor e ainda nenhuma revisão humana independente do código do
kernel; os relatos privados de um revisor externo, assistidos por IA, acharam três defeitos do
kernel, e o revisor escreveu a correção de um deles (F16), e um colaborador de fora revisou scripts, ferramentas e a biblioteca Python (pull
requests 161 a 163). O que mais ajudaria, organizado por
quanto conhecimento de kernel exige, está em **[docs/help-wanted.md](docs/help-wanted.md)**: uma
revisão do modelo de credenciais ou das travas do índice, se você conhece o VFS; uma verificação
de se o seu sistema de memória se encaixa, se você constrói um; uma rodada dos testes na sua
máquina ou em outro kernel (a chamada [#195](https://github.com/studiomoob/llmoobfs/issues/195) teve a primeira
reprodução independente das evidências da etapa 2 em 2026-11-18; mais hosts e kernels ainda ajudam); e correções de documentação ou de reprodutibilidade que não exigem
conhecimento de kernel. As regras para
mudanças estão em [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Como funciona

```text
client (git, sqlite3, a script, an agent)
   │ write tmp, setxattr user.moob.*, fsync, rename        │ QUERY2 ioctl on a domain directory
   ▼                                                        ▼
Linux VFS ──► moobfs_layer.ko: validates typed attributes, keeps an in-RAM index
              partitioned by domain, checks the caller's permission on the directory,
              delegates I/O through fs/backing-file.c
   ▼
lower filesystem (ext4, btrfs or XFS): real files, real xattrs, journal, reflink
```

Escrever uma memória é uma escrita POSIX comum mais `setxattr`; a camada valida a codificação
(byte de tipo mais conteúdo) antes que o xattr chegue ao sistema de arquivos de baixo e atualiza
o índice. Encontrar memórias é uma chamada `QUERY2` num diretório de domínio: até quatro
predicados de atributo unidos por E, respondidos pela partição daquele domínio no índice depois de
uma verificação de permissão no diretório. Um arquivo que nem todos que entram no domínio podem
ler fica fora da partição ([spec-query-v2](docs/spec-query-v2.md) §3). O cliente então abre o
arquivo normalmente. Para listas IN, OR, ordenação e contagens há uma extensão opcional do SQLite
([sqlite/](sqlite/README.md), protótipo): SQL sobre um domínio sem banco de dados, e cada linha
continua sendo uma resposta do `QUERY2`. Desmonte a camada e o diretório de baixo é uma árvore comum que `grep`,
`getfattr`, `git` e `rsync` leem sem o módulo. Detalhes com citações do código:
[visão de arquitetura](docs/architecture-overview.md); o mesmo fluxo como diagrama:
[site/plan.html](https://studiomoob.github.io/llmoobfs/plan.html#flow).

**O que é.** Um módulo nativo do kernel Linux, `moobfs_layer.ko`, montado como camada empilhada
sobre um diretório de um sistema de arquivos maduro (ext4, btrfs ou XFS). Memórias são arquivos
comuns; seus metadados são atributos estendidos tipados (`user.moob.*`) que o módulo valida na
escrita e indexa em RAM, particionados por domínio de permissão (por padrão, cada diretório de
primeiro nível). Um ioctl `QUERY2` num diretório de domínio responde a predicados de atributo em
conjunção a partir do kernel, devolvendo só arquivos que quem chama pode ler
([propriedade de segurança](#propriedade-de-segurança)); o `QUERY` antigo, da montagem inteira, verifica cada resultado contra as permissões
POSIX e as ACLs e, com domínios ligados (o padrão desde a fase Q2a), é só para administradores.
Tudo continua legível com ferramentas Unix comuns sem a camada. Um formato de imagem somente
leitura do M1, com conteúdo físico compartilhado, é mantido como regressão.

**O que não é.** Não é FUSE nem daemon: não há servidor em espaço de usuário, socket nem processo
em segundo plano. Não há busca semântica ou vetorial no kernel: ranqueamento, embeddings e
montagem de contexto são do cliente. Não substitui um banco de dados; hoje, para qualquer coisa
além de uma VM descartável, SQLite ou arquivos comuns continuam sendo a recomendação
([value assessment](docs/value-assessment.md)). Não há persistência do índice, nem snapshots, nem
transações próprias; durabilidade, reflink e dedupe são do sistema de arquivos de baixo.

**O objetivo.** O MoobFS quer oferecer uma base de armazenamento, no nível do sistema de arquivos,
para a memória e o contexto persistentes consumidos por agentes baseados em LLM: reter memórias
como observações, decisões e registros de tarefas entre sessões, compartilhar conteúdo repetido e,
no futuro, preservar revisões que os agentes possam recuperar como contexto. O sistema de arquivos
guarda e expõe a memória como arquivos. A aplicação do agente é responsável por selecionar o
material relevante e montar o contexto do LLM. A recuperação semântica e a montagem de contexto
ainda precisam ser desenhadas e integradas; o MoobFS hoje não as oferece nem amplia a janela de
contexto de um modelo.

**O que um sistema de memória precisa para usá-lo.** Um arquivo por memória, campos como
atributos tipados, e cada escopo que ele isola como um diretório numa profundidade fixa:
[client-contract.md](docs/client-contract.md). Os riscos que ele assume ao fazer isso, e o que
responde a cada um: [adoption-risks.md](docs/adoption-risks.md).

**Como conferir qualquer afirmação daqui.** Rode `make vm-test` e leia `build/vm/console.log`
([guia de testes](docs/testing.md)); prepare o ambiente com
[docs/development.md](docs/development.md).
Exija os marcadores finais e ausência de `MOOBFS_VM_FAIL`; QEMU sair com código 0 não basta.
`CASEFOLD_SKIPPED`, `STALL_SKIPPED` e um lower idmapped marcado `not tested`
continuam sendo lacunas de cobertura. `ipc` é compilado, mas não invocado pela suíte.

Para conferir permissões e casos fixos de codificação com expectativas independentes,
use `MOOB_ONLY=permgaps make vm-test` ([diário 0172](docs/history/0172-permission-test-gaps.md)).
O passo de liberação também consulta como uid 1001. O passo de falhas sob KASAN
testa consultas sem privilégios com falhas de alocação injetadas. As rodadas
KASAN direcionada e completa e a suíte nativa `make vm-test` passaram
localmente, seguidas pelas verificações e pelo merge da PR 127
([diário 0178](docs/history/0178-unprivileged-allocation-fault-queries.md)).
O acompanhamento da corrida de orçamento foi reproduzido antes da correção
local e passou nas suítes completas de VM Docker, KVM na máquina dedicada e
KASAN depois dela ([diário 0179](docs/history/0179-kvm-overbudget-race-followup.md)).


## O que foi medido

O [relatório final do M4](docs/history/0317-m4-final-report.md) (diário 0317, aceito em
2026-12-02) responde às quatro perguntas do [plano de medição](docs/benchmark-plan.md) no módulo
atual (`main` em `6c8f24f`): um carregamento novo do módulo por repetição, um aquecimento
descartado, condições alternadas entre repetições, 30 repetições, intervalos bootstrap de 95 % e
Mann-Whitney U ("difere" quer dizer que o intervalo exclui o zero e p < 0,05). Os sistemas de
baixo são ext4, btrfs e XFS; os dados são sintéticos (`bench/gen`, semente 1, perfis 6, 8 e 16,
de 1 000 a 60 000 arquivos em oito domínios). Tudo se apoia numa só máquina (Debian 13, kernel
6.12.111, frequência de CPU fixa); uma segunda máquina física não repetiu essas séries. O
relatório também remete a uma verificação exploratória da ordem em outros kernels, em
convidados KVM na mesma máquina. O instrumental e as tabelas de cada série estão no
[diário 0316](docs/history/0316-m4-harness.md). O relatório piloto, o
[diário 0088](docs/history/0088-m4-report.md), fica como histórico.

Onde a camada vence:

- **Consultas num domínio.** O `QUERY2` foi mais rápido que o SQLite em três configurações e
  que um índice por domínio em espaço de usuário (`udx`) nas 180 comparações, nos três sistemas
  de baixo e nos três perfis. No perfil 8, em ext4 (domínio de 7 459 arquivos):

  | Formato | `QUERY2` | SQLite, cache de 256 MiB | `udx` |
  | --- | --- | --- | --- |
  | `namespace AND agent`, 253 resultados | 156 µs | 271 µs | 9 417 µs |
  | `agent` no domínio, 253 resultados | 96 µs | 248 µs | 345 µs |
  | `kind = note`, 3 030 resultados | 1 040 µs | 3 283 µs | 3 197 µs |
  | 20 notas mais recentes | 29 µs | 59 µs | 5 842 µs |
  | 20 mais recentes de um agente | 142 µs | 383 µs | 647 µs |

  btrfs, XFS e os perfis 6 e 16 dão a mesma ordem; o SQLite com o cache padrão foi mais lento
  ainda. Todos os sistemas devolveram as mesmas contagens; nos formatos ordenados, a ordem em
  si não foi comparada.
- **`QUERY2_BATCH`**: três pedidos numa chamada levaram 0,4 % menos que os mesmos três um a um
  (intervalo de −0,6 a −0,0 %), por isso o lote fica.
- **Um cliente real**: o cliente de referência `BaseStore` do LangGraph rodou o seu protocolo
  sobre a camada dentro de todos os limites fixados antes das rodadas (G6,
  [diário 0314](docs/history/0314-g6-launcher-and-gate-gaps.md)); o mesmo cliente sobre arquivos
  comuns foi tão rápido ou mais, e nenhuma vantagem de velocidade é afirmada.

Onde perde ou custa:

- **Domínios em checagem por resultado.** Um diretório com permissões diferentes das do seu
  domínio passa o domínio à checagem resultado a resultado até a próxima montagem
  ([spec-query-v2](docs/spec-query-v2.md)). Os mesmos 253 resultados custam então +227 %
  (155 → 506 µs) e `kind = note` +406 % (1,0 → 5,2 ms), cerca de 1,3 a 1,4 µs por resultado.
  **Nesses três formatos sem ordem, um domínio em checagem por resultado é mais lento que o
  SQLite** (506 contra 271 µs, 371 contra 248 µs, 5,2 contra 3,3 ms). Os formatos ordenados dos
  20 primeiros, desde que o bloco checado tem o tamanho dos resultados que ainda faltam, custam
  +89 % e +18,5 % (31 → 59 µs, 146 → 173 µs; eram 29 → 547 µs e 138 → 2 418 µs): empatam com o
  SQLite no primeiro (59 contra 59 µs) e ganham no segundo (173 contra 383 µs)
  ([diário 0319](docs/history/0319-fallback-chunk.md)).
- **Consultas longas ao lado de quem escreve.** As leituras escalam como as do sistema de baixo
  puro de 1 a 100 processos. As mudanças de atributo não, quando consultas longas da montagem
  inteira rodam ao lado. Desde que a consulta cede a trava do índice a quem escreve e espera
  ([ADR-0048](docs/decisions/0048-query-yields-the-index-lock.md),
  [diário 0321](docs/history/0321-index-lock-under-mixed-load.md)), gravar um atributo leva
  18,5 µs com 1 processo, 197 µs com 10 e 4,6 ms com 100 (p99 de 22,7 ms), contra 506 µs e
  11,4 ms antes da mudança na mesma sessão, e 14 µs no sistema de baixo puro com 100. Sem essas
  consultas (exploratório, 10 repetições, diário 0317) ficaram em 11 a 20 µs. As consultas pagam
  por isso com 100 processos: as seletivas levaram de 2 a 5,3 vezes o tempo (Q4, 15,8 → 84,2 ms),
  as da montagem inteira de 9 a 14 % a mais. Com 1 processo nada mudou mais que 1 %. O `QUERY2`
  num domínio não foi medido com essa mistura.
- **Por operação**, contra o sistema de baixo puro (10 000 arquivos, 4 processos; "sem
  diferença" quer dizer que o intervalo inclui o zero):

  | Operação | ext4 | btrfs | XFS |
  | --- | --- | --- | --- |
  | Criação durável (escrita, atributos, `fsync`, rename, `fsync` do diretório) | sem diferença (12,7 ms) | +1,4 % (14,1 → 14,3 ms) | sem diferença (11,1 ms) |
  | Leitura | +29,5 % (10,9 → 14,1 µs) | sem diferença (16 µs) | +27,4 % (12,3 → 15,7 µs) |
  | Gravar atributo | +25,6 % (11,7 → 14,7 µs) | +56,2 % (14,5 → 22,6 µs) | +35,2 % (7,7 → 10,5 µs) |
  | Remover atributo | +37,4 % (16,5 → 22,6 µs) | +64,1 % (33,0 → 54,1 µs) | +55,5 % (12,6 → 19,6 µs) |

- **Bytes gravados no dispositivo**, camada contra sistema de baixo puro: sem diferença no ext4
  e no XFS; no btrfs, **+5,2 %** nas criações duráveis (1,052, intervalo de 1,049 a 1,055), sem
  explicação nesta campanha, e 0,967 nas mudanças de atributo. O índice fica em memória e não
  grava nada.
- **Montagem e primeira consulta.** A montagem leva 3,3 ms com cache quente e 275 a 330 ms com
  cache frio, em todas as escalas. A primeira `QUERY2` num domínio constrói o índice dele, em
  tempo linear nos arquivos do domínio: para 7 459 arquivos, p50 / p95 com cache frio de
  2 274 / 2 403 ms no ext4, 1 228 / 1 280 ms no XFS e 308 / 335 ms no btrfs; com cache quente,
  107 a 192 ms (14 a 25 µs por arquivo).
- **Memória.** O índice inteiro de 60 000 arquivos (437 882 entradas) usou 37,4 MB, cerca de 620
  bytes por arquivo e 28 % do orçamento padrão de 128 MiB; ele não vai para o swap. Com o
  orçamento reduzido para que o índice ocupasse 110 % dele, cada construção liberou outro
  domínio e levou 188,7 ms, contra 131,5 a 131,7 ms de 50 a 100 %. Os buffers de consulta são
  adicionais: até cerca de 1,1 MB fica retido por arquivo aberto que consultou com o limite
  máximo de resultados, até fechar (diário 0139).
- **Campos dos resultados.** O `QUERY2` devolve números de inode e caminhos. Ler os atributos
  dos resultados de `namespace AND agent` levou de 34 a 68 vezes o tempo da consulta nos três
  sistemas de baixo; o SQL devolve as colunas na mesma chamada, e nenhuma comparação acima conta
  isso. O `MOOB_IOC_QUERY3` (projeção, [ADR-0014](docs/decisions/0014-query-value-projection.md),
  [diário 0318](docs/history/0318-projection.md)) agora devolve com os resultados os valores, no
  índice, de até quatro atributos nomeados. Na máquina de teste (perfil 8, S6, 253 resultados,
  30 repetições, três sistemas de baixo) a consulta com quatro valores levou de 1,57 a 1,75 vez
  o tempo da consulta sozinha, e a consulta seguida de `getxattr` dos mesmos quatro valores
  levou de 16,8 a 21,5 vezes o tempo da consulta com valores. Os valores são os do índice: uma
  mudança feita por trás da camada chega a eles no próximo build. A extensão SQLite, o
  `moobfs query --values` e o `Domain.query(values=...)` da biblioteca Python o usam (diário
  0322).
- **Reflink e dedupe** não foram medidos de novo: funcionam pela camada, mas a economia é do
  sistema de arquivos de baixo e é pequena para arquivos pequenos: 6,7 % no btrfs e 13,6 % no
  XFS num conjunto em que 15 % dos arquivos são cópias, nenhuma no ext4
  ([diário 0085](docs/history/0085-m4-question-3-space.md)).

Medições anteriores, mantidas como histórico e não repetidas no módulo atual:

- **Módulo contra módulo.** Uma comparação com 40 repetições, frequência de CPU fixa e
  intervalos bootstrap de 95 % ([método](docs/history/0134-measurement-method-review.md),
  [diário 0139](docs/history/0139-query-buffer-regression.md),
  [confirmação](docs/history/0143-syzkaller-fifth-run-threshold-met.md)) encontrou e corrigiu
  uma regressão de aproximadamente 2x nas consultas. *Atualização, 2026-11-19
  ([diário 0313](docs/history/0313-query2-slower-since-0-3-0.md), issue #68):* uma segunda
  máquina, medida por um colaborador de fora, mostrou a `main` 15 a 76 % mais lenta que o módulo
  0.3.0 em regime estável; a máquina de referência confirmou e localizou a causa em dois merges
  posteriores. Com as correções, a `main` fica 14 a 25 % mais rápida que a 0.3.0 no p50 das três
  formas com filtro; no p99, a forma de duas igualdades segue 38 % acima da 0.3.0.
- **O piloto, o [diário 0088](docs/history/0088-m4-report.md)** (uma semente de dados, no
  máximo três repetições, muitas vezes uma só rodada, ruído de cerca de 20 a 25 %): com o
  cliente ai-memory, o `QUERY2` deu respostas iguais às do SQLite do cliente de 150 a 60 000
  memórias, foi 5 a 6,5 vezes mais rápido num dos seus seis formatos e teve 0,71 a 0,51 da
  velocidade do SQLite no percurso ordenado longo
  ([diário 0068](docs/history/0068-client-stage2-scale.md)); os 1 147 testes do cliente passaram
  sobre a camada ([diário 0057](docs/history/0057-rename-over-deleted-name.md)). Um SQLite ao
  lado, no modo habitual, quase não acrescentou nada a uma escrita durável (6,6 a 8,5 ms só com o
  arquivo, 6,6 a 8,7 ms com uma linha; 7,0 a 9,8 ms pela camada com oito atributos): a camada não
  deixa as escritas mais baratas; o que ela remove é a segunda cópia dos campos. A primeira
  interface (`QUERY` v1, na raiz da montagem) foi 18 vezes mais lenta que o SQLite com 60 000
  memórias numa campanha ([diário 0029](docs/history/0029-query-scale-series.md)).
- **Testes com ferramentas de agentes, [resultados](docs/agent-trials-results.md)** (em inglês;
  diário [0344](docs/history/0344-agent-tool-trials.md); clientes MCP roteirizados, sem LLM; uma
  máquina s390x lenta, com 2 vCPUs divididas com outro teste, KVM aninhado, 20 repetições com 100
  arquivos e 5 com 1.000): dois agentes com dois uids não tiveram vazamento nem falta na consulta
  indexada; "decisões recentes" levou 138 / 194 ms (p50, 100 / 1.000 arquivos) pelo
  `moobfs.mcp`, contra 4,4 / 33,0 s pelo servidor MCP de arquivos de referência. Os ataques de
  fuga de caminho foram barrados pelas checagens dos próprios servidores MCP e pelas permissões
  comuns do Linux, não pelo módulo; com Landlock, as consultas ainda nomeiam arquivos que o
  sandbox proíbe (FAQ 6).

Ainda faltam: uma repetição numa segunda máquina física, CPU por consulta, uma comparação da
ordem das respostas ordenadas, o `QUERY2` num domínio sob escritas concorrentes e qualquer
comparação com FUSE. Resultados brutos: [bench/results/](bench/results/README.md) e os releases `bench-evidence`,
listados em [bench/evidence-release.md](bench/evidence-release.md).

## Experimente numa VM

Início rápido. Com o Docker rodando, a partir da raiz do repositório. A execução completa leva de 7
a 8 minutos num runner x86-64 do GitHub (o job "Native Linux VM" do CI roda exatamente este
comando); no Apple Silicon a VM roda com emulação de CPU e demora mais:

```sh
git clone https://github.com/studiomoob/llmoobfs.git
cd llmoobfs
make vm-test                          # builds the tools and modules, boots a disposable QEMU VM
grep '^DEMO| ' build/vm/console.log   # the demonstration above, from your own run
```

Só para a demonstração, que é mais curta:

```sh
MOOB_ONLY=demo make vm-test           # ends in MOOBFS_ONLY_PASS, which is not a complete run
grep '^DEMO| ' build/vm/console.log
```

A execução completa compila as ferramentas Linux e os dois módulos e depois sobe uma VM QEMU
x86-64 dedicada com o kernel Debian **6.12.111+deb13-amd64**. Não precisa de contêiner
privilegiado nem de carregar módulos no host; nunca carregue os módulos numa máquina usada para
qualquer outra coisa (um host de teste dedicado está em [docs/operations.md](docs/operations.md)). No Apple
Silicon usa emulação de CPU; a primeira compilação baixa pacotes do kernel e demora mais. A
preparação do ambiente está em [docs/development.md](docs/development.md); o que cada marcador
prova e não prova está em [docs/testing.md](docs/testing.md). Uma execução bem-sucedida termina
com:

```text
SHARED: inode=2/3 physical=12288 length=16384
MOUNTED_READ_TESTS_PASS
WRITABLE_MOUNT_REJECTED
MOOBFS_VM_PASS: shared extents, independent inodes, reads, readonly, remount, 15 malformed images
LAYER_LOWER_PASS: ext4 reflink=no
LAYER_LOWER_PASS: btrfs reflink=yes
LAYER_LOWER_PASS: xfs reflink=yes
DEMO_PASS: QUERY2 per domain, v1 refused to a user, heterogeneous file left out
MOOBFS_ACCEPTANCE_PASS: git, sqlite wal, memory client, dm-log-writes replay, dm-flakey
MOOBFS_LAYER_PASS: pass-through over ext4, btrfs and xfs; layer tests; typed attributes and tools; index and QUERY equal to the oracle; fsx 9000 ops each; reflink on btrfs/xfs; nolinks; unload
```

### As ferramentas de imagem do M1 (regressão)

O marco M1, somente leitura, validou que arquivos separados podem referenciar os mesmos bytes
imutáveis: uma ferramenta offline cria a imagem e um módulo nativo serve as leituras pelo VFS. Ele
demonstra compartilhamento físico, não um fluxo de memória de agente. As ferramentas precisam de
um compilador C11, Make e Python 3 no Linux ou no macOS:

```sh
make test
printf 'A memory shared by two files.\n' > build/memory.txt
build/host/mkfs.moobfs build/demo.img alpha.txt=build/memory.txt beta.txt=build/memory.txt
build/host/fsck.moobfs build/demo.img
```

O relatório JSON mostra dois números de inode referenciando o mesmo objeto e o mesmo deslocamento
físico. O criador se recusa a sobrescrever uma imagem existente; o `fsck.moobfs` verifica imagens
e não as repara. O fixture da VM contém 12.562 bytes lógicos referenciados por cada arquivo,
gravados uma vez; o FIEMAP mostra a mesma alocação de 16.384 bytes e a marca de compartilhado
para os dois inodes. Metadados e alinhamento ainda contam no tamanho total da imagem.

| Componente | Comportamento no M1 |
| --- | --- |
| Módulo nativo | Montagem pelo VFS, diretório plano, leituras com buffer via iomap, FIEMAP |
| Criador de imagem | Criação offline determinística, deduplicação de bytes exatos, sem sobrescrita |
| Verificador | Verificações estruturais, limites, CRC32C dos metadados, SHA-256 do conteúdo |
| Limites | 128 arquivos/objetos, 64 KiB por objeto, nomes ASCII imprimíveis de até 63 bytes |
| Validação | 9 testes das ferramentas, sanitizers nas ferramentas, montagens reais no QEMU e 15 imagens malformadas |

As imagens são imutáveis enquanto montadas. Os arquivos têm inodes independentes e contagem de
links 1; isso não é hard link. O módulo valida todo o conteúdo na montagem, o que acrescenta uma
varredura completa. Compartilhar disco não garante compartilhar page cache. O módulo M1 não rodou
sob KASAN (o arnês KASAN roda a suíte da camada), e não existe benchmark dele.

## Limitações

- **O lote de revisão passou na suíte completa integrada em VM e na KASAN/UBSAN/lockdep local.**
  A `v0.4.1-experimental` contém ambos os defeitos da
  [revisão 0144](docs/history/0144-independent-review.md): flags desatualizadas no arquivo de baixo
  após `F_SETFL` e erros de `getxattr` ignorados silenciosamente durante a indexação. R1
  sincroniza flags mutáveis antes de delegar a E/S ([0149](docs/history/0149-sync-backing-file-flags.md));
  limpar e ativar append passaram em ext4, btrfs e XFS na rodada integrada do commit `49098aa`.
  R2 propaga erros operacionais de leitura e preserva as exclusões existentes de atributos
  ausentes, grandes demais ou malformados ([0150](docs/history/0150-propagate-index-xattr-read-errors.md));
  uma terceira revisão ([0151](docs/history/0151-review-d110d4e.md)) achou que um chmod durante a
  primeira construção de um domínio podia deixar o arquivo nas respostas do `QUERY2` para quem já não
  consegue lê-lo, corrigido no [0152](docs/history/0152-chmod-during-build-fixed.md);
  a mesma rodada completa em VM passou na regressão com erros injetados e nas suítes de
  aceitação e da camada. As negativas detectaram ambos os defeitos originais. Injetar o
  resultado de leitura não reproduz uma falha real de E/S do sistema de baixo. A rodada local
  completa sob sanitizers no commit `49098aa` registrou `XATTRREAD_PASS`,
  `MOOBFS_ACCEPTANCE_PASS`,   `MOOBFS_LAYER_PASS` e `MOOBFS_KASAN_PASS` no Linux 6.12.112.
  Essas correções estão na `main`; as verificações obrigatórias do pull
  request passaram antes do merge desse lote. A `v0.4.1-experimental` ainda
  contém os dois defeitos; a `v0.5.0-experimental` tem as correções.

- Três séries de kernel testadas, x86-64, em VM: 6.12 (Debian 6.12.111, 6.12.113, 6.12.115 e 6.12.122,
  6.12.116 e 6.12.122 upstream sob KASAN), 7.0 (7.0.0-43-generic do Ubuntu 26.04, 7.0.14 upstream sob KASAN;
  `make install` e o DKMS aceitam toda a série `7.0.0-*-generic` do Ubuntu, ADR-0036) e 7.3
  (Debian 7.3.3 e 7.3.4, 7.3.9-arch1-1 do Arch, 7.3.9-300.fc45 do Fedora 45 e 7.3.10-1-default do
  Tumbleweed, 7.3.3 e 7.3.4 upstream sob KASAN; `make install` e o DKMS aceitam a série 7.3
  dessas três distribuições, ADR-0060); no 7.0 e no 7.3 só o módulo da camada, o módulo M1
  continua só no 6.12; as
  APIs do kernel dependem da versão, e o alvo de teste fixado não é promessa de compatibilidade. Em
  outra arquitetura, o módulo rodou no job exploratório de arm64 (com emulação, três sistemas de
  arquivos de baixo, diário 0137) e num kernel big-endian, de forma exploratória e sem ser kernel
  suportado (diário 0280): num convidado s390x sob KVM a suíte completa passou no 6.12.111 do
  Debian, os passos de ext4, btrfs e XFS passaram sob KASAN (a rodada KASAN completa parou num
  limite de tempo de construção que o kernel de depuração não alcançou), e árvores escritas numa
  máquina little-endian foram lidas igual; os testes da codificação, em espaço de usuário, também
  rodam em big-endian.
- O índice é só em RAM, não vai para o swap e é limitado por `index_budget` (padrão 128 MiB). Cada
  domínio é construído por uma varredura linear na primeira consulta depois da montagem, e de novo
  depois de ser liberado ou de ter um diretório renomeado dentro dele; o orçamento e o shrinker só
  foram testados em árvores pequenas (diário 0101).
- `index_budget` não limita CPU nem E/S no sistema de arquivos inferior durante uma construção.
  Uma medição delimitada em KVM nativo do módulo atual observou 160 KiB e 1,90 MiB de leituras
  nas primeiras consultas de domínios ext4 com 1.000 e 7.500 arquivos
  ([diário 0182](docs/history/0182-query-build-resource-cost-investigation.md)).
  Uma prova posterior no host impede que uma consulta libere um domínio
  construído por outro uid de sistema de arquivos. Se o restante livre do
  orçamento compartilhado for pequeno demais, a consulta devolve `ENOMEM` e
  deixa o outro domínio construído
  ([ADR-0021](docs/decisions/0021-budget-release-keeps-the-builders-domain.md),
  [diário 0192](docs/history/0192-same-fsuid-budget-release.md)).
  Desde a [ADR-0027](docs/decisions/0027-fair-shares-of-the-index-budget.md) um uid pode usar o
  orçamento inteiro enquanto ninguém mais precisa, mas um uid acima da sua cota (o orçamento
  dividido pelos uids com domínio construído) devolve o espaço a um uid abaixo da dele; um uid
  dentro da cota mantém os seus domínios ([diário 0228](docs/history/0228-security-batch-5-fair-shares.md)).
  São observações delimitadas, não uma garantia de latência. A `main` contém
  limites experimentais de trabalho e frequência de reconstrução
  ([ADR-0019](docs/decisions/0019-bound-query-build-work-and-frequency.md));
  eles não são um teto estrito de tempo de CPU ou bytes de E/S. As suítes locais
  de VM e KASAN e os onze checks do PR passaram para esse limite anterior.
  A regressão de host da ADR-0021 passou, e a prova nativa de KVM desse passo
  também passou no host dedicado. Os passos `release`, `overbudget` e
  `buildcostevict` também passaram lá sob KASAN, UBSAN e lockdep. A suíte
  completa de KASAN, UBSAN e lockdep desta mudança depois saiu 0
  (`MOOBFS_KASAN_PASS`). A suíte nativa de KVM completa desta mudança não
  rodou. Uma VM KVM separada no Mac
  mini repetiu a carga bulk de 60 mil páginas do estágio 2 do cliente em dez domínios com este limite;
  as 60 comparações de resposta entre SQLite e QUERY2 concordaram. Essa
  rodada não mediu escrita via MCP, espelhamento em tempo real nem latência.
  Um domínio válido de 17 mil arquivos foi recusado com `E2BIG` sob o
  padrão de 32.768 unidades. A opção `index_build_work` já integrada
  permite ao responsável pela montagem escolher de 1.024 a 65.536, mantendo
  o padrão; o domínio medido completou com 65.536 em VM dedicada
  ([ADR-0020](docs/decisions/0020-configurable-query-build-work-per-mount.md),
  [diário 0193](docs/history/0193-merged-per-mount-build-work-policy.md)).
  A issue 118 foi fechada depois de um teste com disco inferior lento e dos
  domínios maiores do G5 (diário 0210); os limites ainda não são um teto
  estrito de CPU ou de E/S. Não exponha uma montagem multiusuário a
  consultas não confiáveis.
- `QUERY2` pode manter um buffer de resultados de até 1.114.112 bytes por descritor aberto.
  Esse buffer e as alocações de índice/consulta acionadas pelo usuário são cobrados
  do cgroup de memória da tarefa que os alocou, quando disponível (issue 116, diário 0180).
  Sem `memory.max` no cgroup de um usuário, nada mais limita esses buffers por usuário: o
  kvmalloc pode tomar 2 MiB para cada um, então defina `MemoryMax=` para os usuários de uma
  montagem compartilhada: a receita em `docs/operations.md` §5 faz isso com um drop-in para as
  fatias de usuário, e `moobfs diagnose` mostra o limite que vale para quem chama (diário 0243;
  verificado em VM dedicada). O passo `limits` da suíte mostra o limite de um cgroup atingido como
  `ENOMEM`, com os outros usuários respondidos, e `mountscale` mediu uma montagem que não lê
  nada do disco inferior, de 0,4 a 1,5 ms de 100 a 200.100 arquivos (diário 0235,
  [ADR-0029](docs/decisions/0029-s9-limits-met-by-existing-bounds.md), aceita).
- Montar exige `CAP_SYS_ADMIN` no namespace de usuário inicial; montagens em namespace de usuário
  e idmapped são recusadas, assim como uma montagem idmapped como `lower=`. Um contêiner sem root não
  monta o layer; pode usar um que o host montou (Podman `--userns=keep-id`,
  [container-integration.md](docs/container-integration.md)).
- As UAPIs v1, v2 e v3 (`QUERY3`) podem mudar, sem promessa de compatibilidade ([compatibility.md](docs/compatibility.md)). As tags `-experimental` são instantâneos do código-fonte; os pacotes do repositório apt assinado são gerados de `v0.8.0-experimental` para o Debian 13 (com, pela primeira vez, `python3-moobfs` e os pacotes dos gerenciadores de arquivos; publicados em 28/12/2026, diário 0380), com os de `v0.7.0-experimental` e `v0.6.2-experimental` mantidos para voltar de versão (ADR-0041; assinados na publicação desde 18/12/2026, ADR-0055, e a chave de 17/11/2026 foi aposentada: [operations.md](docs/operations.md)), e têm suporte a tag mais recente da etapa 3, `v0.8.0-experimental`, e a `main`, sem backports ([SECURITY.md](SECURITY.md)).
- O relatório final do M4 (diário 0317) tem 30 repetições com intervalos, três sistemas de
  baixo e três perfis de dados, numa só máquina e com dados sintéticos; os números iniciais
  contra SQLite e com o cliente são pilotos (diários 0025 a 0088). Nenhuma afirmação de
  velocidade ou eficiência além das condições descritas em [O que foi medido](#o-que-foi-medido)
  pode ser feita a partir deles, e não existe comparação com FUSE. Escala acima da medida,
  60 000 arquivos numa montagem em oito domínios, não está validada.
- Sem revisão humana independente do código do kernel. Duas revisões do código, feitas por assistentes de IA
  (diários [0111](docs/history/0111-review-5582e06.md) e [0114](docs/history/0114-second-inspection-of-5582e06.md)),
  relatos privados de um revisor externo, assistidos por IA e triados e reproduzidos por ele (diários 0215, 0216, 0218; a correção do F16 é dele) e os testes do próprio projeto acharam e corrigiram defeitos do lado do kernel, alguns de
  segurança; os achados estão no [ADR-0011](docs/decisions/0011-threat-and-credential-model.md)
  (F1 a F17), e os defeitos anteriores nos diários [0015](docs/history/0015-phase-2e-investigation.md),
  [0016](docs/history/0016-kasan-lockdep-harness.md),
  [0035](docs/history/0035-phase-q2a-domain-query.md),
  [0082](docs/history/0082-index-lock-and-reclaim.md) e
  [0083](docs/history/0083-index-inspection-fixes.md). As tags até a `v0.4.1-experimental` carregam
  defeitos corrigidos depois; a `v0.8.0-experimental` tem todas as correções até 2026-12-25, e as posteriores entram na `main`. O grupo `quick` do fstests
  passa com uma lista de exclusões. A primeira rodada do grupo `auto` teve 1 a 4 falhas por
  sistema de arquivos de baixo, nenhuma delas defeito da camada; a repetição com exclusões
  justificadas passou nos três, sem falhas ([vm/fstests/](vm/fstests/README.md), diários
  0239 e 0248). Casos pulados não são contados como testes executados. O syzkaller rodou sete rodadas de seis horas, sem relato em aberto. As duas últimas cobrem todas
  as funções dos handlers, inclusive o `moobl_xattr_get`, e os handlers chegam a 88,1 % dos seus
  pontos de chamada do KCOV, acima do limiar de 85 % do item S3 do
  [roteiro de segurança](docs/security-roadmap.md), que conta pontos de chamada desde o ADR-0032
  (diários 0239 e 0245); o S3 está concluído. Depois vieram duas campanhas contínuas de 72 horas, sem relato, a segunda no código da tag (diários 0327 e 0363). O SELinux em
  modo enforcing foi exercitado uma vez (diário 0104), o AppArmor uma vez (diário 0290: um processo
  é verificado pelo caminho da camada, o montador pelo caminho de baixo), o Smack em duas rodadas (diário
  0294: os rótulos e as decisões de baixo valem pela camada; quem chama o `QUERY2` precisa de
  acesso de escrita ao rótulo do domínio). O diário 0298 acrescentou mapeamentos, escrita de
  atributos, links, renomeações, exec e montadores sob SELinux e Smack.
- A autorização do `QUERY` vale só no momento da consulta (contrato TOCTOU). Renomear um
  diretório pela camada torna o domínio desatualizado e a próxima consulta o reconstrói;
  mudanças diretas na árvore de baixo continuam sem rastreamento
  ([spec-m3](docs/spec-m3.md) §3.1 e sua nota de correção).
- A atomicidade entre arquivo e metadados é uma convenção do cliente; durabilidade, reflink e
  dedupe são do sistema de arquivos de baixo. A aceitação rodou só sobre ext4.
- Os números de inode são os do sistema de baixo, e um arquivo é identificado por esse número. Um
  subvolume ou snapshot btrfs **dentro** da árvore de baixo numera os arquivos do zero de novo,
  então a camada não entra nele (`EXDEV`) e o deixa fora do índice. Mantenha os snapshots fora do
  diretório que a camada cobre. Um diretório de baixo com casefold aparece na listagem mas é
  recusado do mesmo jeito, com `EREMOTE` (`ESTALE` se ganhou casefold por trás da camada depois
  que ela entrou nele; diário [0221](docs/history/0221-lookup-errnos-and-m8.md)).
- Os dados são escritos com as credenciais de quem montou, sem `CAP_SYS_RESOURCE`, então os
  limites de cota valem, e com o fsuid e os grupos de quem escreve, então os blocos reservados do
  ext4 só vão para quem o ext4 os daria num acesso direto (achado F4, diário 0132).
- `noatime`, `relatime` e `strictatime` na montagem da camada não têm efeito; os tempos de acesso
  seguem as opções de montagem do sistema de arquivos de baixo.
- `sync_file_range(2)` pela camada dá sucesso e não grava nada: as páginas ficam no cache do arquivo
  de baixo, que ele não alcança (V2 do diário 0155; o overlayfs tem a mesma lacuna). Use `fsync` ou
  `fdatasync`. Pelo mesmo motivo, `cachestat(2)` num descritor da camada mostra o cache vazio da
  camada; `posix_fadvise`, `readahead`, os campos de `statx` do sistema de baixo e o `O_NOATIME`
  ligado por `F_SETFL` chegam ao arquivo de baixo (diário 0224).
- Com domínios ligados, nada a mais de 64 componentes abaixo da raiz da montagem é indexado nem
  respondido pelo `QUERY2`: os caminhos de escrita não conseguem localizar nomes mais fundos
  (achado F14, diário 0156). Os arquivos continuam sendo lidos e gravados normalmente.

## O que está implementado, com evidência

"Testado em" indica o kernel e os sistemas de arquivos de baixo que realmente rodaram; nada aqui
significa prontidão para produção. Desde o [ADR-0007](docs/decisions/0007-stacked-memory-layer.md)
o MoobFS é construído como camada empilhada nativa sobre um sistema de arquivos maduro; o
experimento M1 está congelado e roda como regressão na mesma VM.

| Item | Diário | Testado em |
| --- | --- | --- |
| Imagem somente leitura do M1: criador offline, verificador, módulo nativo, dois inodes compartilhando um conteúdo (FIEMAP), 15 imagens malformadas rejeitadas | [0002](docs/history/0002-native-read-milestone.md), [formato](docs/format-m1.md) | Debian 6.12.111 (QEMU), dispositivo loop |
| Fases 2a–2b: pass-through empilhado (`mount -t moobfs_layer -o lower=<dir>[,nolinks]`): arquivos, diretórios, rename, links, xattr, mmap, fsync; reflink/dedupe/`copy_file_range` delegados, FIEMAP; `fsx` | [0011](docs/history/0011-phase-2a-stacked-passthrough.md), [0012](docs/history/0012-phase-2b-full-passthrough.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Fase 2c: atributos tipados `user.moob.*` validados no kernel; `moobfs-attr`, `moobfs-check`; testes unitários no host; alvo libFuzzer | [0013](docs/history/0013-phase-2c-typed-attributes.md) | Testes no host (Linux/macOS), VM sobre os três sistemas |
| Fase 2d: índice em memória, `QUERY` e `GET_INFO` (UAPI v1), respostas idênticas ao oráculo `moobfs-index`, também depois de rename, unlink, removexattr e remontagem; `noindex`, `index_budget` | [0014](docs/history/0014-phase-2d-index-query.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Fase 2e: aceitação com git, SQLite em modo WAL concorrente, cliente de memória próprio; replay de queda de energia com `dm-log-writes`; erros de I/O com `dm-flakey`; dois bugs da camada achados e corrigidos | [0015](docs/history/0015-phase-2e-investigation.md) | Debian 6.12.111; só ext4 |
| Arnês KASAN/UBSAN/lockdep rodando a mesma suíte; um terceiro defeito achado e corrigido | [0016](docs/history/0016-kasan-lockdep-harness.md) | 6.12.112 upstream, virtme-ng |
| M3 fase 3b: autorização POSIX por resultado no `QUERY`; dois uids, dois namespaces, chmod e ACLs, remontagem, montagens idmapped e em namespace de usuário recusadas, corrida de 5 segundos de chmod/rename/unlink contra o `QUERY` | [0020](docs/history/0020-phase-3b-query-authorization.md), [spec-m3](docs/spec-m3.md) §3 | Debian 6.12.111 e KASAN 6.12.112; ext4, btrfs, XFS |
| Fase Q2a: `QUERY2` limitado por domínio (UAPI v2) num diretório de domínio, índice particionado por domínio e uma regra de homogeneidade, v1 restrita a administradores enquanto `domain_depth` estiver ligado, `EXDEV` para diretórios entre domínios; igual a `moobfs-index --domain` (medido: diários [0043](docs/history/0043-timing-channel-query2.md), [0044](docs/history/0044-q2-measured-equality-plan.md), [0047](docs/history/0047-sqlite-baseline-macmini.md)) | [0035](docs/history/0035-phase-q2a-domain-query.md), [spec-query-v2](docs/spec-query-v2.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Fase Q2b: `QUERY2` ordenado por um atributo, crescente ou decrescente, e paginado por um cursor autenticado; igual a `moobfs-index --domain --order`; "N mais recentes" medido e otimizado ([0048](docs/history/0048-recent-optimization.md)) | [0036](docs/history/0036-phase-q2b-order-cursor.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Fase Q2c: interseção leapfrog de termos de igualdade no `QUERY2`; igual ao oráculo, plano verificado pela ordem dos resultados, medido no [0044](docs/history/0044-q2-measured-equality-plan.md) | [0037](docs/history/0037-phase-q2c-leapfrog.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Fase Q2d: termos "ausente ou ..." e lotes de até 8 requisições `QUERY2` por chamada; igual ao oráculo | [0038](docs/history/0038-phase-q2d-missing-batch.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Testes sob o módulo: grupo `quick` do fstests com lista de exclusões, injeção sistemática de falhas de alocação dentro do módulo; repetição do grupo `auto` com exclusões justificadas, sem falhas nos três sistemas | [0091](docs/history/0091-s2-fstests-clean-with-exclusions.md), [0096](docs/history/0096-fault-injection.md), [0239](docs/history/0239-s2-auto-and-s3-round.md), [0248](docs/history/0248-nightly-fuzzing-replay-tool-fstests-auto.md) | Debian 6.12.111 e 6.12.113; KASAN 6.12.112; ext4, btrfs, XFS |
| Índice construído por domínio na primeira consulta, liberado sob pressão de memória ou acima do orçamento (shrinker); tracepoints | [0098](docs/history/0098-index-on-demand.md), [0101](docs/history/0101-domains-released.md), [0102](docs/history/0102-index-tracepoints.md), [ADR-0012](docs/decisions/0012-index-on-demand-and-reclaimable.md) | KASAN 6.12.112; ext4, btrfs, XFS |
| SELinux em modo enforcing; checagem por resultado quando um LSM rotula os inodes da camada | [0104](docs/history/0104-selinux-investigation.md) | 6.12.112 com a política de referência do Debian |
| SQL sobre um domínio por uma tabela virtual do SQLite (protótipo) | [0108](docs/history/0108-sqlite-virtual-table-prototype.md), [ADR-0013](docs/decisions/0013-user-space-query-library.md) | KASAN 6.12.112; ext4 |
| Descrições do syzkaller para a montagem, as ioctls e os atributos; sete rodadas de seis horas | [0109](docs/history/0109-syzkaller-first-runs.md), [0112](docs/history/0112-mount-leak-and-sql-omit.md), [0133](docs/history/0133-syzkaller-third-run.md), [0138](docs/history/0138-syzkaller-fourth-run.md), [0143](docs/history/0143-syzkaller-fifth-run-threshold-met.md), [0239](docs/history/0239-s2-auto-and-s3-round.md) | 6.12.112 upstream com KCOV |
| Correções de segurança dos achados F9 a F12 (regra de homogeneidade, checagens sem o semáforo de consulta, acesso de escrita na montagem de baixo, lower idmapped recusado), cada uma com teste e rodada negativa | [0116](docs/history/0116-homogeneity-classes-and-checks-without-query-sem.md), [0117](docs/history/0117-lower-mount-write-access.md) | KASAN 6.12.112; ext4, btrfs, XFS |
| Correções de segurança de F15, GHSA-756j-cgwq-gvwm e F16 (diretórios só de busca, registros de um número de inode reutilizado, set-user-ID mantido numa escrita), cada uma com teste e rodada negativa | [0215](docs/history/0215-search-only-directories.md), [0216](docs/history/0216-domain-record-generation.md), [0218](docs/history/0218-write-credentials-fsetid.md) | Debian 6.12.111; KASAN 6.12.112 ([0219](docs/history/0219-security-batch-checks.md)); ext4, btrfs, XFS |
| Lote 3: errnos do lookup para um diretório com casefold e um subvolume btrfs, o byte reservado de um termo de consulta (`EINVAL`), um só teste de privilégio, ACLs estendidas julgadas como o kernel julga (F17), sem trava do índice na criação ou despejo de inodes sem registro, e `fadvise`, `readahead`, campos de `statx`, `drop_inode` e `O_NOATIME` repassados ao sistema de baixo; passos `casefold`, `minacl` e `ixlock`, marcadores `LAYER_SUBVOLUME_PASS` e `PASSTHROUGH_PASS`, cada um com rodada negativa | [0221](docs/history/0221-lookup-errnos-and-m8.md), [0222](docs/history/0222-term-padding-admin-test-extended-acl.md), [0223](docs/history/0223-index-lock-instantiation-eviction.md), [0224](docs/history/0224-passthrough-gaps-issue-115.md), [ADR-0026](docs/decisions/0026-ioctl-magic-term-padding-and-admin-test.md) | Debian 6.12.111; KASAN 6.12.112, suíte completa ([0225](docs/history/0225-security-batch-3.md)); ext4, btrfs, XFS (`minacl` e `ixlock` em ext4) |
| `MOOB_IOC_QUERY3`: os resultados do `QUERY2` mais os valores, no índice, de até quatro atributos nomeados (projeção, ADR-0014; letra do ioctl e escopo pela [ADR-0047](docs/decisions/0047-projection-ioctl-letter-and-scope.md), sem lote da versão 3); versões 1 e 2 e `QUERY2_BATCH` inalterados; a extensão SQLite pede até quatro colunas que o comando usa (`colUsed`); marcador `QUERY3_PROJ_PASS`, com rodada negativa | [0318](docs/history/0318-projection.md), [spec-query-v2 §4.6](docs/spec-query-v2.md) | Debian 6.12.111; KASAN 6.12.116 (local), suíte completa; ext4, btrfs, XFS |
| Blocos de consulta com checagem por resultado (um domínio em checagem por resultado) do tamanho dos resultados que ainda faltam mais um, dobrando depois de um bloco em que as checagens recusaram um candidato, até 256; respostas, ordem e cursores inalterados; tracepoint `moobfs_query_chunk`; passo `fbchunk`, marcador `FALLBACK_CHUNK_PASS`, com rodada negativa; os 20 mais recentes num domínio em checagem por resultado, 562 → 59 µs | [0319](docs/history/0319-fallback-chunk.md) | Debian 6.12.111; KASAN 6.12.116 (local), suíte completa; ext4 (`fbchunk`) |
| `MOOB_QUERY2_F_SCOPED` (item E14 do roadmap, [ADR-0054](docs/decisions/0054-query-scoped-to-an-opened-directory.md)): `QUERY2`, `QUERY2_BATCH` e `QUERY3` num diretório abaixo do diretório do domínio, respondendo só pelos arquivos abaixo dele, com caminhos relativos a ele, cada um provado por uma busca a partir dele; leitura e busca exigidas no escopo e em cada diretório entre ele e o diretório do domínio; flag `MOOB_FLAG_QUERY_SCOPED` no `GET_INFO`; nenhuma estrutura ou comando mudou; o `moobfs.Scope`, o `--scope` do servidor MCP e o `moobfs query --scoped` usam a flag; passo `scopedquery`, marcador `SCOPEDQUERY_PASS`, com rodadas negativas | [0354](docs/history/0354-e14-scoped-query.md), [0361](docs/history/0361-e14-library-and-mcp.md), [0362](docs/history/0362-e14-cli-scoped-query.md), [spec-query-v2 §4.7](docs/spec-query-v2.md) | CI do PR 245: Debian 6.12.111, 6.12.113, 6.12.115, 7.3.3, 7.3.4, Ubuntu 7.0.0-43; KASAN 6.12.116, 7.0.14, 7.3.3, 7.3.4; ext4, btrfs, XFS |
| `MOOB_QUERY2_F_REPORT` (item E16 do roadmap, [ADR-0063](docs/decisions/0063-heterogeneous-files-in-query-answers.md), funcionalidade 1; num branch, ainda não integrado): `QUERY2`, `QUERY2_BATCH` e `QUERY3` dizem, por `MOOB_QUERY2_OUT_UNEVALUATED` em `out_flags` (antes `reserved[0]`), que o domínio tem arquivos que não satisfazem a regra de homogeneidade, que nenhuma resposta avalia; O(1), sem depender dos termos, do escopo ou de quem chama; flag `MOOB_FLAG_QUERY_REPORT` no `GET_INFO`; nenhum tamanho, deslocamento ou comando mudou; o `moobfs.Domain` informa o sinal ou, com `unevaluated="walk"`, responde por uma varredura com as permissões de quem chama, e o servidor MCP diz `"unevaluated"` (`--complete` varre); passo `queryreport`, marcador `QUERYREPORT_PASS`, com rodadas negativas | [0393](docs/history/0393-adr0063-feature1-unevaluated-signal.md), [spec-query-v2 §4.8](docs/spec-query-v2.md) | Host de teste (diário 0393): Debian 6.12.111, 6.12.122, 7.3.4; KASAN 6.12.116, 7.3.4; ext4, btrfs, XFS |

Não implementado: índice persistente, montagens em namespace de usuário ou idmapped, leituras em
lote, cursor de mudanças, revisões, empacotamento, UAPI estável e a suíte xfstests completa.
O bloco do modo de checagem resultado a resultado foi corrigido no
[diário 0319](docs/history/0319-fallback-chunk.md), e a consulta agora cede a trava do índice a
quem escreve e espera ([diário 0321](docs/history/0321-index-lock-under-mixed-load.md)); gravar um
atributo ainda espera 4,6 ms com 100 processos, e montar os caminhos dos resultados fora da
trava (ADR-0048, alternativa G) é a opção guardada para o resto, com ADR própria se for adiante. Veja o
[ROADMAP.md](ROADMAP.md) para os itens planejados e os que dependem de validação.

## Comparado com arquivos comuns, SQLite e frameworks de memória

Cada comparação medida, as condições dela, o que ainda não foi comparado e o arcabouço que vem aí: [comparisons.md](docs/comparisons.md) (em inglês; [no site, em português](https://studiomoob.github.io/llmoobfs/pt/comparisons.html)).

**Arquivos comuns.** Mesmo modelo de dados (arquivos mais xattrs), sem módulo, sem root,
portabilidade total; as consultas são `find` mais `getfattr`, uma varredura linear sem chamada de
consulta. Se consultas por atributo são raras, arquivos comuns vencem.

**SQLite ao lado dos arquivos.** SQL completo, índices compostos, décadas de maturidade, falhas
contidas num processo, transações atômicas de dados e metadados dentro do banco; a aplicação
implementa a autorização e mantém arquivos e linhas coerentes. Hoje esta é a recomendação para
qualquer coisa fora de um laboratório.

**Frameworks de memória (mem0, Letta, ai-memory).** Eles decidem o que lembrar e como montar um
prompt; o MoobFS guarda arquivos e responde a predicados de atributo. São clientes possíveis em
cima da camada, não concorrentes; o plano M4 os usa como cargas de trabalho.

**MoobFS.** Um só armazenamento, autorização por resultado feita pelo SO, sem daemon, dados
legíveis sem o módulo; em troca, um módulo de kernel escrito quase todo por um autor, kernels testados em três séries, um índice só
em RAM e uma vantagem de consulta medida numa só máquina, que some num domínio que passa à
checagem resultado a resultado ([O que foi medido](#o-que-foi-medido)). Tabela de comparação completa e as condições em que pode
valer a pena avaliar: [when-not-to-use.md](docs/when-not-to-use.md).

## Mapa da documentação

Todos os documentos em `docs/`, com o idioma, estão listados no [índice da documentação](docs/README.md).
Os documentos estão em inglês (ADR-0010).

| Pergunta | Documento |
| --- | --- |
| Como a camada é construída, com citações do código? | [architecture-overview.md](docs/architecture-overview.md) |
| Devo usar, comparado com arquivos, SQLite, FUSE e frameworks de memória? | [when-not-to-use.md](docs/when-not-to-use.md), [value-assessment.md](docs/value-assessment.md) |
| Respostas curtas | [faq.md](docs/faq.md) |
| Como compilo, testo e leio os logs? | [development.md](docs/development.md), [testing.md](docs/testing.md) |
| Como uso as ferramentas de linha de comando? | [tools.md](docs/tools.md), páginas de manual em [man/](man/) (`man ./man/moobfs-attr.1`) |
| O que a camada M2 especifica? | [spec-m2.md](docs/spec-m2.md), [kernel-infrastructure.md](docs/kernel-infrastructure.md), [ADR-0007](docs/decisions/0007-stacked-memory-layer.md) |
| O que o M3 especifica (identidade, isolamento, proveniência, cursor de mudanças, leituras em lote)? | [spec-m3.md](docs/spec-m3.md) |
| Como o desempenho será medido? | [benchmark-plan.md](docs/benchmark-plan.md), [benchmark-harness.md](docs/benchmark-harness.md) |
| Do que um sistema de memória precisa para usar a camada, e o que ele arrisca? | [client-contract.md](docs/client-contract.md), [adoption-risks.md](docs/adoption-risks.md) |
| O que foi medido? | [Relatório final do M4](docs/history/0317-m4-final-report.md) (o piloto, [0088](docs/history/0088-m4-report.md), é histórico); [bench/results/](bench/results/README.md); arquivos brutos nos releases `bench-evidence` ([manifesto](bench/evidence-release.md)) |
| O que o `QUERY2` limitado por domínio (UAPI v2) especifica? | [spec-query-v2.md](docs/spec-query-v2.md) |
| Qual é o formato de imagem do M1? | [format-m1.md](docs/format-m1.md) |
| Qual era a proposta original completa do MVP? | [native-mvp.md](docs/native-mvp.md) (interface de escrita substituída pelo ADR-0007) |
| Por que cada decisão foi tomada? | [docs/decisions/](docs/decisions/), [diário técnico](docs/history/) |
| Que software livre é relevante em volta do projeto? | [ecosystem.md](docs/ecosystem.md) |
| Como o desenvolvimento assistido por IA é governado? | [ai-workflow.md](docs/ai-workflow.md) (compartilhado por `AGENTS.md`, `CLAUDE.md` e regras do Cursor) |
| Trabalhos anteriores, o que pode e o que não pode ser afirmado | [research-originality.md](docs/research-originality.md) |
| Que kernels são suportados, e o que pode mudar entre versões? | [compatibility.md](docs/compatibility.md) |
| A matriz de kernels e as limitações conhecidas, numa página | [matrix-and-limits.md](docs/matrix-and-limits.md) |
| Como posso ajudar? | [help-wanted.md](docs/help-wanted.md) |
| Mudanças, governança, conduta, segurança | [CHANGELOG.md](CHANGELOG.md), [GOVERNANCE.md](GOVERNANCE.md) (papéis, continuidade de acesso), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SECURITY.md](SECURITY.md), [caso de garantia](docs/assurance-case.md) (em inglês) |

O Git registra as mudanças exatas; os diários registram justificativas concisas, experimentos e
resultados. O trabalho futuro precisa distinguir propostas de comportamento implementado e
testado.

## Trabalhos anteriores e posicionamento

O MoobFS se apoia em trabalhos que reconhece: o Semantic File System (1991) e o Be File System
(1997), pelas consultas por atributo; o overlayfs e o ecryptfs, pelo modelo de sistema de arquivos
empilhado; e o YoloFS (2026), que já demonstra um módulo de kernel empilhado voltado a agentes. O
`QUERY2` limitado por domínio segue a pesquisa sobre busca com controle de acesso: particionar o
índice pelo conjunto de leitores (Singh et al. 2007; GUFI, SC22) fecha os vazamentos que filtrar
depois da busca deixa abertos (Büttcher e Clarke, FAST 2005; Wang et al., S&P 2017). O projeto não
reivindica nenhuma dessas ideias como nova; o que ele explora é a combinação delas numa camada
empilhada no kernel, e se isso tem valor mensurável
([research-originality.md](docs/research-originality.md) §4, §5, §9). Cada trabalho, projeto e
ferramenta usado está listado com fontes verificadas em [references.md](docs/references.md).

Obrigado a todos cujo trabalho publicado sustenta este projeto: os autores desses artigos e os
mantenedores do kernel, dos sistemas de arquivos e das ferramentas de teste citados ali.

## Contribuição e segurança

Relatos de bugs, revisão do formato, revisão de kernel e melhorias de reprodutibilidade são
bem-vindos. Leia o [CONTRIBUTING.md](CONTRIBUTING.md) (assinatura DCO, requisitos de teste, regras de
revisão). Perguntas vão para o GitHub Discussions ou para uma issue. Contribuições assistidas por
IA são bem-vindas com revisão humana e evidência de teste precisa. Não coloque detalhes privados
de vulnerabilidade em issues públicas; use o [contato de segurança](SECURITY.md).

## Registros externos do projeto

Registros conferidos em 20/10/2026. Os links descrevem acompanhamento de versões e descoberta
do código; veja [Estado](#estado) para o comportamento testado e as limitações.

| Serviço | Registro |
| --- | --- |
| [Anitya](https://release-monitoring.org/project/392843/) | Acompanha as pré-releases experimentais; sem mapeamento para pacote de distribuição. |
| [Open Hub](https://openhub.net/p/moobfs) | Ficha pública do projeto; a análise de código ainda não foi concluída. |
| [XERJ Corpus Hub](https://hub.xerj.org/corpus/studiomoob--llmoobfs) | Snapshot do código selecionado; a revisão de licença está pendente, portanto o corpus ainda não pode ser instalado. |
| [TeleAI — Awesome Agent Memory](https://github.com/TeleAI-UAGI/Awesome-Agent-Memory) | Incluído em **Emerging projects** como projeto experimental de armazenamento de memória para agentes. |

## Como citar

Para citar o snapshot experimental de código-fonte arquivado no commit
[`02381fba`](https://github.com/studiomoob/llmoobfs/commit/02381fba3f0a908623cac52180a39f24e02e98a6), use:

> Studio Moob. (2026). *MoobFS: experimental Linux filesystem layer for LLM-agent memory — source snapshot 02381fba*
> (Version `0.4.1-experimental+git.02381fba`) [Computer software]. Zenodo.
> [https://doi.org/10.5281/zenodo.23514721](https://doi.org/10.5281/zenodo.23514721)

Esse arquivo é posterior à tag `v0.4.1-experimental`. O DOI identifica esse
snapshot fixo; o `main` pode conter mudanças posteriores. Os metadados de citação
da tag permanecem em [CITATION.cff](CITATION.cff).

## Licença

O projeto inteiro é licenciado sob **GPL-2.0-only**. Veja [LICENSE](LICENSE).
