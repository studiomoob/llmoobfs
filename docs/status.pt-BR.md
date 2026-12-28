# Estado

> Espelho de cortesia de [status.md](status.md), que prevalece em caso de diferença
> ([ADR-0010](decisions/0010-english-everywhere.md)).

O estado atual do MoobFS com mais detalhe que o aviso do README. Até 2026-10-25 o texto abaixo
abria o README; ele veio para cá com o item C1 do roadmap (diário 0197), para que quem chega
encontre primeiro o que o projeto é e só depois o histórico de estado. Os fatos não mudaram. A
seção [Estado](../README.pt-BR.md#estado) do README mantém a lista-resumo, e
[Limitações](../README.pt-BR.md#limitações), os limites.

## Última tag e correções posteriores

**Experimental. Não é para produção.** Três séries de kernel (6.12; o 7.0 do Ubuntu, e o 7.3 do Debian, do Arch Linux, do Fedora 45 e do openSUSE Tumbleweed, só para o módulo da camada), testadas só em VM; ainda sem
revisão humana independente do código do kernel, só ferramentas automáticas e revisões assistidas por IA ([ADR-0030](decisions/0030-stage-2-review-criterion.md)): duas revisões do código, feitas por
assistentes de IA, diários 0111 e 0114; as duas revisões da etapa 3 dos caminhos de credenciais e da autorização da `QUERY2`, pelo Claude Code e pelo Codex, cujos achados estão corrigidos com testes de regressão ou registrados como exceções, diário 0312; os relatos privados de um revisor externo, assistidos por IA e triados e reproduzidos por ele, acharam três defeitos do kernel, e o revisor
escreveu a correção de um deles, F16, diários 0215, 0216 e 0218; um colaborador de fora revisou scripts,
ferramentas e a biblioteca Python com um assistente de IA, pull requests 161 a 163. A tag mais recente, `v0.8.0-experimental` (2026-12-25), a primeira tag da etapa 3
([ADR-0049](decisions/0049-stage-3-criteria-defined.md); sua campanha de 72 horas de syzkaller passou em 2026-12-25: nenhum relato em aberto, cobertura estabilizada e o replay terminado), contém as correções anteriores à tag; as mudanças posteriores abaixo indicam seu próprio estado de publicação. Tags anteriores:
`v0.7.0-experimental` (2026-12-18), a última da etapa 2 (prévia técnica,
[ADR-0039](decisions/0039-stage-2-declared-reproduction-pending.md)), `v0.6.2-experimental` (2026-11-17), `v0.6.1-experimental` (2026-11-17), `v0.6.0-experimental` (2026-11-15), a primeira da etapa 2, `v0.5.0-experimental` (2026-10-28) e `v0.4.1-experimental` (2026-10-20), um retrato do
código anterior a elas. Os dois achados da
[revisão independente](history/0144-independent-review.md) têm correções na
`main`. Esse lote passou na suíte completa integrada em VM e na
KASAN/UBSAN/lockdep local; as verificações obrigatórias do PR passaram antes do merge.
A `v0.4.1-experimental` ainda contém
ambos os defeitos. Uma revisão posterior (diário 0151) achou um terceiro, um chmod durante a
construção do índice que deixava o arquivo nas respostas do `QUERY2`; corrigido no diário 0152.
Veja [Limitações](../README.pt-BR.md#limitações).

As correções posteriores para renomeação de domínio e orçamento do índice
foram integradas pela [PR 126](https://github.com/studiomoob/llmoobfs/pull/126)
após suas 11 verificações passarem; as issues 110 e 111 foram fechadas. Uma
rodada KVM nativa posterior encontrou outra recusa concorrente de orçamento.
A tentativa de liberar outro domínio elegível quando o mais antigo está em
construção, junto com o teste restante de falha de alocação sem privilégios
(T9), entrou pela [PR 127](https://github.com/studiomoob/llmoobfs/pull/127)
após as onze verificações passarem, inclusive KASAN/lockdep ([diários 0178](history/0178-unprivileged-allocation-fault-queries.md)
e [0179](history/0179-kvm-overbudget-race-followup.md)). A issue 114 foi
fechada. A correção da cobrança ao cgroup de memória entrou pela
[PR 129](https://github.com/studiomoob/llmoobfs/pull/129) após as onze
verificações passarem, e a issue 116 foi fechada. A proteção experimental
de custo da issue 118 entrou pela [PR 135](https://github.com/studiomoob/llmoobfs/pull/135)
após onze verificações verdes; a issue e a divisão justa S9 continuam
abertas ([diário 0182](history/0182-query-build-resource-cost-investigation.md),
[roadmap](../ROADMAP.md)). Ainda não houve comparação controlada de desempenho
antes e depois da cobrança ao cgroup de memória ([diário 0180](history/0180-memcg-accounting-investigation.md)).
A opção de limite de trabalho por montagem entrou depois pela
[PR 138](https://github.com/studiomoob/llmoobfs/pull/138), com as doze
verificações aprovadas ([diário 0193](history/0193-merged-per-mount-build-work-policy.md));
a issue 118 continua aberta para ampliar as evidências.
*Atualização, 27/10/2026 ([diário 0210](history/0210-security-batch-1-domain-records-and-slow-lower.md)):*
a issue 118 foi fechada. Com um disco inferior ext4 atrasado por `dm-delay`, o primeiro build de um
domínio de 5.000 arquivos levou 0,3 s sem atraso e 9,8 s com 200 ms por E/S; com 400 ms parou no
prazo com `ETIMEDOUT`, sem resposta parcial, e a consulta seguinte respondeu completa. Os domínios
de cerca de 25 mil memórias reais do G5 se construíram com `index_build_work=65536`. A issue 113
(registros de domínio mantidos até o umount) foi corrigida no mesmo lote.
*Atualização, 29/10/2026 ([diário 0241](history/0241-build-deadline-cpu-time.md)):* aquele prazo
contava tempo decorrido, então só um disco inferior lento já podia recusar um build que cabe em
`index_build_work` (também diário 0238). O ADR-0031 (aceito em 30/10/2026) conta o tempo de CPU de quem
constrói contra os dez segundos, com um limite de 120 s de tempo decorrido; o passo na VM, a rodada
negativa e a rodada sob KASAN/lockdep passaram em 30/10/2026, e o mantenedor aceitou o ADR em 30/10/2026.
*Atualização, 28/10/2026 ([diário 0219](history/0219-security-batch-checks.md)):* um segundo lote
de segurança corrige três relatos privados de um revisor externo, cada um com teste e rodada
negativa: o `QUERY2` nomeando arquivos sob um diretório só de busca (F15 do ADR-0011,
[GHSA-95h9-j7c2-gcw6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-95h9-j7c2-gcw6), [diário 0215](history/0215-search-only-directories.md)),
registros de domínio e de arquivo respondidos para um número de inode reutilizado
([GHSA-756j-cgwq-gvwm](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-756j-cgwq-gvwm), [diário 0216](history/0216-domain-record-generation.md))
e um bit set-user-ID mantido depois de uma escrita (F16, [GHSA-6xf4-r246-92r6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-6xf4-r246-92r6),
[diário 0218](history/0218-write-credentials-fsetid.md)). A `v0.4.1-experimental` contém os três.
*Atualização, 28/10/2026 (diários 0221 a 0224):* um terceiro lote corrige o achado F17
([GHSA-82w5-ph62-47wf](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-82w5-ph62-47wf), [diário 0222](history/0222-term-padding-admin-test-extended-acl.md)) e
fecha as issues 119 e 115. Issue 119: um diretório de baixo com casefold é recusado com `EREMOTE`
(`ESTALE` se ganhou casefold por trás da camada) e um subvolume btrfs com `EXDEV`, e as recusas
são registradas no log uma vez só ([diário 0221](history/0221-lookup-errnos-and-m8.md)); o byte
reservado de um termo de consulta tem de ser zero (`EINVAL`) e um só teste de privilégio guarda o
índice ([ADR-0026](decisions/0026-ioctl-magic-term-padding-and-admin-test.md)). Issue 115:
`posix_fadvise`, `readahead`, os campos de `statx` do sistema de baixo, o espaço de um arquivo
apagado por trás da camada e o `O_NOATIME` ligado por `F_SETFL` agora chegam ao sistema de baixo;
`cachestat(2)` continua uma limitação ([diário 0224](history/0224-passthrough-gaps-issue-115.md)). A
issue 117 foi corrigida: criar e despejar um inode sem registro no índice deixou de tomar a trava
do índice da montagem inteira no [diário 0223](history/0223-index-lock-instantiation-eviction.md),
e um inode com registro no [diário 0295](history/0295-index-keeps-no-inode-pointer.md) (14/11/2026,
uma exceção ao congelamento, [ADR-0038](decisions/0038-index-keeps-no-inode-pointer.md)), o que
encerra o limite documentado do [diário 0283](history/0283-stage-2-decisions.md).
A `v0.4.1-experimental`
contém todos esses defeitos.
*Atualização, 28/10/2026 ([diário 0227](history/0227-mcp-and-store-confinement.md)):* dois relatos
privados do mesmo revisor externo, em espaço de usuário, estão corrigidos: o adaptador MCP seguia
um diretório trocado por um link simbólico por um membro de um domínio compartilhado ([GHSA-4gr9-rvgr-44qj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-4gr9-rvgr-44qj)), e o
`batch()` do store do LangGraph deixava rótulos `..` saírem da raiz ([GHSA-3wx4-fh9w-2v66](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-3wx4-fh9w-2v66)). A `v0.5.0-experimental` tem as duas correções; nenhuma tag anterior tem os defeitos.
*Atualização, 29/10/2026 ([diário 0231](history/0231-scan-walk-by-descriptor.md)):* a varredura
de reserva da biblioteca Python percorria o domínio por caminho, a mesma classe de defeito
corrigida no adaptador MCP acima, como o revisor externo apontou: um membro de um domínio
compartilhado que trocasse um diretório ou um arquivo por um link simbólico durante a varredura
podia fazê-la relatar um arquivo de fora do domínio. Agora ela percorre por descritores de
diretório e nunca segue um link; a `v0.5.0-experimental` tem o defeito ([GHSA-f769-xjf5-54wc](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-f769-xjf5-54wc)).
*Atualização, 28/10/2026 ([diário 0226](history/0226-sixth-prerelease-tag.md)):* a `v0.5.0-experimental`
foi marcada na `main` depois do terceiro lote e dessas duas correções e tem todas as correções acima; o arquivo de
código-fonte é assinado com Sigstore e tem proveniência SLSA.
*Atualização, 28/10/2026 ([diário 0228](history/0228-security-batch-5-fair-shares.md)):* o achado
F2 está corrigido na `main`: um uid acima da sua cota do orçamento do índice devolve o espaço a um
uid abaixo da dele, e um uid dentro da cota mantém os seus domínios
([ADR-0027](decisions/0027-fair-shares-of-the-index-budget.md)). O teto de latência do G2 (seção
14 do protocolo) foi registrado e cumprido no host dedicado em três rodadas. Não está na `v0.5.0-experimental`.
*Atualização, 29/10/2026 ([diário 0229](history/0229-dkms-and-debian-packages.md)):* item C6 do
roadmap: pacotes Debian `moobfs-dkms` e `moobfs-tools`, gerados com `make deb`, com o DKMS restrito
aos kernels da lista e o módulo assinado pela chave DKMS do próprio host. Testados numa VM
descartável Debian 13 com Secure Boot (`make package-test`); publicados desde 17/11/2026 num
repositório apt assinado (atualização abaixo).
*Atualização, 29/10/2026 ([diário 0235](history/0235-s9-remaining-limits.md)):* o restante do S9
foi testado e medido sem mecanismo novo: um domínio maior que `index_budget`, buffers retidos do
`QUERY2` e uma construção num cgroup de memória limitado são recusados com `ENOMEM` enquanto outro
uid é respondido (passo `limits` da suíte), e a montagem não lê nada do disco inferior, de 0,4 a
1,5 ms a frio de 100 a 200.100 arquivos (`mountscale`). Com a
[ADR-0029](decisions/0029-s9-limits-met-by-existing-bounds.md), aceita em 29/10/2026, o S9 está
concluído; uma montagem compartilhada precisa de `memory.max` nos cgroups dos seus usuários
(`docs/operations.md` §5).
*Atualização, 29/10/2026 ([diário 0236](history/0236-reproducible-module-build.md)):* o módulo
sem assinatura é reprodutível: `make repro-test` o compila duas vezes para cada kernel da lista em
contêineres limpos e obtém arquivos idênticos byte a byte, cujos hashes o diário registra; os dois
pacotes também são reprodutíveis.
*Atualização, 29/10/2026 ([diário 0243](history/0243-g2-diagnostics-and-deployment-recipe.md)):*
os diagnósticos visíveis ao usuário e a receita de implantação do G2 estão escritos, em espaço de
usuário: `moobfs diagnose` mostra os limites que valem para quem chama (orçamento do índice, o
limite do cgroup de memória acima do processo e quantas vezes foi atingido, descritores,
parâmetros de módulo só de teste e, para o root, os contadores e os tracepoints), `moobfs query`
diz se um `ENOMEM` veio do orçamento do índice ou do `memory.max` de um cgroup de memória, e
`docs/operations.md` §5 define `MemoryMax=` para toda fatia de usuário com um drop-in do systemd.
Testados em unidade fora da VM; as rodadas em VM (passo `diag` da suíte, `make install-test`) e
suas rodadas negativas passaram em 30/10/2026, e o mantenedor as aceitou no mesmo dia: o G2 está concluído.
*Atualização, 11/11/2026 ([diário 0283](history/0283-stage-2-decisions.md)):* a etapa 2 (prévia
técnica) não foi atingida. O mantenedor decidiu quatro das suas condições (o resto da issue 117 é
um limite documentado, o passo 5 de aceitação foi reescrito para o `QUERY2`, a
GHSA-756j-cgwq-gvwm não é um vazamento conhecido em aberto, a Parte B de
`docs/review-findings.md` fica fora do critério de revisão), e a issue
[#195](https://github.com/studiomoob/llmoobfs/issues/195) pede a linha "um terceiro reproduz
tudo": uma rodada independente das evidências de teste da etapa 2 em outro host com KVM, fixada
em `d96b0db`. Ninguém a reproduziu ainda.
*Atualização, 15/11/2026 ([diário 0297](history/0297-stage-2-declared-v0-6-0.md),
[ADR-0039](decisions/0039-stage-2-declared-reproduction-pending.md)):* a etapa 2 (prévia técnica)
está declarada, com a reprodução por terceiros ainda pendente: o mantenedor a tornou um item em
aberto conhecido da prévia, e não mais uma condição. A tag `v0.6.0-experimental` a marca, e a rota
da issue #195 passa a ser fixada nessa tag, no lugar de `d96b0db`. Ninguém a reproduziu ainda.
*Atualização, 18/11/2026 ([diário 0306](history/0306-first-independent-reproduction.md)):* a primeira reprodução independente: Marcelo Jorge
Vieira rodou as Partes A, B e C da rota da issue #195 na `v0.6.1-experimental` no seu próprio host
com KVM (ThinkPad X1 Carbon, Debian 13). A Parte A passou, exceto o `buildrace` no Debian 7.3 sob
KVM (`E2BIG`; explicado e corrigido no mesmo dia, [diário 0310](history/0310-e2big-under-renames.md)) e dois passos que falharam só por arquivos de build com dono root;
toda falha do fstests na Parte B está nas listas de exclusão, com um diagnóstico de kernel vindo do
kernel 6.12.117 do próprio host, não da camada; a Parte C não achou nenhum crash em seis horas e
chegou a 89,0 % dos pontos de chamada. O mantenedor a conta como a reprodução que o ADR-0039
deixou pendente.
*Atualização, 17/11/2026 ([diário 0299](history/0299-getattr-asks-the-lower-as-the-caller.md),
[ADR-0040](decisions/0040-getattr-asks-the-lower-as-the-caller.md)):* uma quinta exceção ao
congelamento do kernel corrige [GHSA-w7w8-m49c-vrvr](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-w7w8-m49c-vrvr) (severidade baixa): numa
camada montada por um montador com rótulo Smack e sem `CAP_MAC_ADMIN`, quem tinha acesso ao
rótulo do montador conseguia fazer `stat` de um arquivo que o sistema de baixo lhe recusa. Agora
o `stat` consulta o gancho de segurança do sistema de baixo com as credenciais de quem chama. A
`v0.6.0-experimental` e as tags anteriores têm o defeito.
*Atualização, 17/11/2026 ([diário 0300](history/0300-v0-6-1-tagged.md)):* a `v0.6.1-experimental`,
uma versão de correção, traz essa correção, e a rota da issue #195 passa a ser fixada nela.
*Atualização, 17/11/2026 ([diário 0301](history/0301-signed-apt-repository.md),
[ADR-0041](decisions/0041-signed-apt-repository-on-pages.md)):* a `v0.6.2-experimental`, versão de
correção com o código do kernel da `v0.6.1-experimental`, traz o empacotamento e os scripts de um
repositório apt assinado no site do projeto; seus pacotes foram os primeiros publicados nele (diário 0302). A
rota da issue #195 continua fixada na `v0.6.1-experimental`, cujo `layer/` só difere na versão do
módulo.
*Atualização, 17/11/2026 ([diário 0302](history/0302-apt-repository-published.md)):* os pacotes da
`0.6.2` estão publicados em `https://studiomoob.github.io/llmoobfs/apt/`, assinados até 18/12/2026
por uma chave que o mantenedor guardava offline (ADR-0041; substituída, veja a atualização de 18/12/2026 abaixo); o site os recompila a partir da tag a cada
publicação e só os serve se forem iguais aos hashes assinados. O apt como cliente só foi testado no
Debian 13 amd64.

*Atualização, 2026-12-12 (diários [0317](history/0317-m4-final-report.md) a
[0325](history/0325-b53-merge-and-dkms-upgrade.md)), na `main`, depois da `v0.6.2-experimental`:* o
relatório final do M4 foi aceito (diário 0317) e a projeção `MOOB_IOC_QUERY3` está implementada
(diário 0318, ADR-0047) e é usada por `moobfs query --values` e pela biblioteca Python (diário
0322); o chunk de fallback (diário 0319) e a trava do índice sob consultas longas (ADR-0048)
foram corrigidos. Os critérios da etapa 3 estão fixados pelo
[ADR-0049](decisions/0049-stage-3-criteria-defined.md). Feito para ela: uma revisão independente
assistida por IA do `QUERY3` e do ADR-0048, cujo único achado está corrigido (diário 0323), as
quatro exceções reabertas, o item S11 do roadmap de segurança (diário 0324) e o teste de pacotes com a atualização de kernel pelo DKMS, sob Secure Boot, no Debian 13, no sid
(a linha do Debian 14) e no Ubuntu 26.04 (diário 0325). Feito em 2026-12-17: a campanha contínua de 72 horas de syzkaller (ADR-0051, que trocou as
quatro rodadas semanais em 2026-12-12), de 2026-12-14 a 2026-12-17 na árvore integrada, terminou
sem crash e com a cobertura estabilizada (diário 0327); *nota, 2026-12-18 (diário 0353):* ela não
conta para uma tag da `main`, cujo `layer/` mudou depois dela (o apelido de tipo do porte para o
Linux 7.4 e a string de versão, o mesmo código no 6.12, no 7.0 e no 7.3), e a tag da etapa 3 espera
uma nova campanha de 72 horas depois do item E14 do roadmap (ADR-0054), que muda o `layer/` de
qualquer forma. Nada disso estava numa tag nessa data; tudo isso está na `v0.7.0-experimental` (atualização de
2026-12-18 abaixo). *Atualização, 2026-12-21 (diário 0363):* a tag da etapa 3 será a `v0.8.0-experimental`; a campanha roda na `main` depois que a versão `0.8.0` do módulo e as chamadas com escopo da descrição do syzkaller entrarem, e seu replay precisa terminar; não iniciada.

*Atualização, 2026-12-15 ([diário 0344](history/0344-agent-tool-trials.md)), depois da
`v0.6.2-experimental`, na `v0.7.0-experimental`:* testes com ferramentas de agentes, com clientes MCP roteirizados, numa máquina s390x
lenta (2 vCPUs divididas com outro teste, KVM aninhado; 20 repetições com 100 arquivos, 5 com
1.000): nenhum vazamento nem falta entre dois agentes com dois uids; "decisões recentes" no domínio
compartilhado levou 138 / 194 ms (p50, 100 / 1.000 arquivos) pela consulta indexada e 4,4 /
33,0 s pelo servidor MCP de arquivos de referência; os ataques
foram barrados pelas checagens dos servidores MCP e pelas permissões comuns do Linux, não pelo
módulo; com Landlock, as consultas ainda nomeiam arquivos proibidos. Dois defeitos do
`moobfs.mcp` corrigidos; nenhuma mudança no `layer/`. Resultados (em inglês):
[agent-trials-results.md](agent-trials-results.md).

*Atualização, 2026-12-18 ([diário 0351](history/0351-v0-7-0-release-preparation.md)):* a
`v0.7.0-experimental`, a tag de 2026-12-18, uma versão da etapa 2 e não a tag da etapa 3, traz
todas as mudanças da `main` até o diário 0350: as correções dos GHSA-59qj-q6gj-8p72 (diário
0312), GHSA-vv68-5wvq-3c3q e GHSA-hprj-f5m6-vr5j (ambos de severidade baixa, diário 0334), o ponto
de escalonamento do índice dentro de um mesmo nome e os nomes maiores que uma página (diário 0335),
o tamanho do `stat` tirado do `getattr` do sistema de baixo (diário 0331), o build no Linux 7.4
(diário 0338) e o `QUERY3` (diário 0318). O ADR-0054 não está implementado nela. Só a `main` tem
suporte (`SECURITY.md`); os pacotes desta versão são uma decisão à parte (tomada no mesmo dia, na
atualização seguinte).

*Atualização, 2026-12-18 ([diário 0352](history/0352-apt-key-as-environment-secret.md),
[ADR-0055](decisions/0055-apt-index-signed-at-deploy.md)):* os pacotes da `0.7.0`, gerados da
`v0.7.0-experimental`, se juntam aos da `0.6.2` (mantidos para voltar de versão) no repositório
apt a partir da primeira publicação do site depois do merge deste diário. A chave de 17/11/2026
foi aposentada, com a senha perdida (não se sabe de comprometimento): o índice agora é assinado a
cada publicação por uma chave nova, guardada só como segredo do ambiente `github-pages`, depois
que cada pacote é recompilado da sua tag e confere com os hashes esperados que estão no
repositório. Quem instalou a chave antiga precisa trocá-la (`docs/operations.md`); o fingerprint
novo está no `SECURITY.md`.

*Atualização, 2026-12-21 ([diário 0364](history/0364-e14-merged-surfaces-and-access-table.md)):*
o item E14 do roadmap ([ADR-0054](decisions/0054-query-scoped-to-an-opened-directory.md)) está na
`main`, sem tag nessa data; está na `v0.8.0-experimental` (próxima atualização). Uma flag de pedido, `MOOB_QUERY2_F_SCOPED`, deixa `QUERY2`, `QUERY2_BATCH`
e `QUERY3` rodarem num diretório abaixo do diretório do domínio e responderem só pelos arquivos
abaixo dele, cada um provado por uma busca a partir dele (spec-query-v2 §4.7; PR 245, diário
0354). O passo `scopedquery` passou no CI desse pull request em todos os kernels da matriz e com
KASAN/lockdep no 6.12.116, 7.0.14, 7.3.3 e 7.3.4. O `moobfs.Scope` da biblioteca Python e o
`--scope` do servidor MCP (PR 246, diário 0361) e o `moobfs query --scoped` da ferramenta em C
(PR 248, diário 0362) usam a flag, sem nunca cair numa resposta sem escopo. A tag da etapa 3
espera uma nova campanha de 72 horas num `layer/` com a E14; a medição da E10 contra o FUSE roda
depois dessa campanha, porque a máquina de benchmark precisa estar ociosa.

*Atualização, 22/12/2026 ([diário 0359](history/0359-python-library-pypi.md)):* a biblioteca
Python está no PyPI: `moobfs` 0.1.0 (<https://pypi.org/project/moobfs/>), instalada com `pip
install moobfs`, publicada a partir da tag `py-v0.1.0` por Trusted Publishing, com atestados PEP
740 ([ADR-0059](decisions/0059-python-library-on-pypi.md)). A biblioteca tem numeração de
versão própria; foi testada com os módulos `0.7.0` e
`0.8.0` (diário 0382) e funciona sem o módulo, pelo percurso do
diretório. Foi instalada a partir do PyPI num contêiner limpo em 22/12/2026 (hashes iguais aos da
publicação, atestados verificados, diário 0359); uma reconstrução a partir da tag comparada com
os arquivos do PyPI não foi feita.

*Atualização, 28/12/2026 ([diário 0387](history/0387-moobstore-put-keeps-narrower-permissions.md)):*
`moobfs` 0.1.1 está no PyPI, a partir da tag `py-v0.1.1`. Corrige
[GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj) (média, sem CVE): na 0.1.0, substituir um arquivo com
`moobfs.publish.publish(replace=True)`, que o `MoobStore.put` e a ferramenta de escrita do
servidor MCP usam, dava ao arquivo novo o modo do espaço e o dono de quem chamou, e um arquivo
deixado mais restrito que o seu espaço voltava a ser legível. A 0.1.1 mantém o dono, o grupo, a
ACL de acesso e um modo não mais largo que o do arquivo antigo; `widen=True` pede o comportamento
da 0.1.0, e uma substituição que não consegue manter o dono falha com `PermissionError`. Quem usa
a 0.1.0 deve atualizar com `pip install -U moobfs`.

*Atualização, 2026-12-25 ([diário 0365](history/0365-v0-8-0-release-preparation.md)):*
a `v0.8.0-experimental`, a primeira tag da etapa 3 (ADR-0049), traz todas as mudanças da `main`
até o diário 0364: o item E14 do roadmap (`MOOB_QUERY2_F_SCOPED`, ADR-0054) no kernel, na
biblioteca Python, no servidor MCP e na ferramenta em C, e o Arch Linux, o Fedora 45 e o openSUSE
Tumbleweed no 7.3 na matriz (ADR-0060). A versão do módulo é `0.8.0`. Critério de syzkaller da
etapa 3 (ADR-0051, diário 0363): cumprido. A campanha no retrato `main-4a01a26f` (a `main` em `4a01a26f`, cujo `layer/` e cabeçalho da UAPI são iguais aos da tag) fez fuzzing por 72 horas, de 2026-12-21 20:41 a 2026-12-24 20:41, horário de Brasília, sem interrupção: 2.896.341 execuções, um corpus de 1.145 programas e cobertura 15.949, que cresceu pela última vez 7 horas antes do fim do fuzzing (0,0 % de crescimento nas últimas 24 horas, abaixo do limite de 1 % do ADR-0051). Nenhum diretório de crash e nenhum relato em aberto. O replay (ADR-0032) rodou de 2026-12-24 20:41 a 2026-12-25 00:55 e terminou: 1.164 de 1.164 programas reexecutados, nenhum falhou. Suíte completa em VM e suíte local de KASAN/lockdep no
commit da tag: as duas passaram no commit da release `f71b543b` (`MOOB_VM_KVM=1 make vm-test` completa, rc 0, 2026-12-22, 1.347 s; `sh vm/kasan-local.sh` completa, rc 0, terminou em 2026-12-23, 13.532 s, sem diagnóstico do kernel), que difere do commit da tag só em documentos (decisão do mantenedor de 2026-12-22, diário 0365). Têm suporte a tag mais recente da etapa 3 e a `main` (`SECURITY.md`); os
pacotes desta versão são uma decisão à parte (para o apt, aprovada em 2026-12-28, na atualização
seguinte).

*Atualização, 2026-12-28 ([diário 0380](history/0380-apt-0-8-0.md)):* os pacotes da `0.8.0`,
gerados da `v0.8.0-experimental` no retrato do Debian de 2026-12-25, entram no índice do
repositório apt ao lado dos da `0.7.0` e da `0.6.2`; a publicação depois do
merge do pull request do diário 0380 os gerou de novo e assinou o índice em 28/12/2026, e o
`make apt-live-test` instalou dele o `moobfs-dkms` e o `moobfs-tools` 0.8.0 (publicados). Pela primeira vez o
repositório recebe `python3-moobfs`, `moobfs-file-manager`, `nautilus-moobfs`, `nemo-moobfs` e
`dolphin-moobfs` (ADR-0058, emenda de 2026-12-19), sete pacotes nesta versão. O build da CI e o
do host de testes deram os mesmos sete hashes.
