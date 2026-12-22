# Roteiro de capturas de tela dos Manuais

Cada manual em `liber_site/static/docs/` marca os pontos de ilustração com um quadro
tracejado **"📷 Tela a inserir"** que diz o nome exato do arquivo esperado. Para preencher:

1. Capture a tela no Odoo (banco com dados de demonstração, interface em **pt-BR**, janela ~1440 px de largura, sem abas/bookmarks do navegador).
2. Salve o PNG em **`liber_site/static/docs/img/`** com o nome exato listado abaixo.
3. Recarregue a página do manual — a imagem entra no lugar do quadro sozinha, com zoom ao clique. Nada mais a editar.

URLs das páginas (site publicado ou instância local):

- Local: `http://localhost:8069/liber_site/static/docs/<página>`
- Índice: `http://localhost:8069/liber_site/static/docs/index.html`

Total de capturas: 72 · Feitas: marque a caixa ao concluir.

> As capturas saem sem humano na frente: `scripts/capturar_manual.py` autentica por
> JSON-RPC, empresta o cookie da sessão a um Chrome headless e fotografa a URL no
> tamanho certo. Ele precisa de `websocket-client` e `requests`, que não existem no
> Python do sistema — o cabeçalho do script traz a receita do venv descartável.


## Acordos de consignação — `liber_soc_agreements.html`

Página: `/liber_site/static/docs/liber_soc_agreements.html`

- [x] **`doc-liber_soc_agreements-form.png`**
  - O que capturar: Formulário de um contrato de consignação ativo, com os botões Ativar/Suspender/Encerrar no topo e o contador 'Na prateleira'
  - Legenda no manual: O contrato de consignação: dados comerciais à esquerda, frequência do acerto e prateleira à direita, e o botão inteligente Na prateleira mostrando o saldo atual no cliente.
- [x] **`doc-liber_soc_agreements-shelf.png`**
  - O que capturar: Lista do estoque na prateleira de um cliente, agrupada por produto, aberta pelo botão 'Na prateleira'
  - Legenda no manual: O saldo da prateleira: cada linha é um título que está fisicamente na livraria, mas ainda pertence à editora.


## Remessas e retornos — `liber_soc_moves.html`

Página: `/liber_site/static/docs/liber_soc_moves.html`

- [x] **`doc-liber_soc_moves-pedido-c.png`**
  - O que capturar: Pedido C confirmado, mostrando o campo Tipo de Consignação, o contrato resolvido e a entrega COM/ no botão inteligente
  - Legenda no manual: O Pedido C: mesmo formulário do pedido de venda, mas com código C, contrato resolvido automaticamente e entrega na série COM/.
- [x] **`doc-liber_soc_moves-cr.png`**
  - O que capturar: Documento CR em estado Aguardando, com os botões Confirmar e Liberar para Logística e a aba Produtos com linhas de devolução
  - Legenda no manual: O CR: confirmado, ele espera o combinado com a livraria; liberado, vira uma transferência RET/ para o armazém processar.
- [x] **`doc-liber_soc_moves-razao.png`**
  - O que capturar: Relatório Razão em pivô, clientes nas linhas e meses nas colunas, com a quantidade consignada líquida
  - Legenda no manual: O Razão: a evolução da consignação de cada cliente, mês a mês, somando remessas e subtraindo retornos e vendas acertadas.


## Acerto de consignação — `liber_soc_settlement.html`

Página: `/liber_site/static/docs/liber_soc_settlement.html`

- [x] **`doc-liber_soc_settlement-kanban.png`**
  - O que capturar: Quadro kanban das operações de consignação com colunas A Fazer, Fazendo e Feito, cartões por cliente com valor e responsável
  - Legenda no manual: O quadro de operações: cada cartão é a rodada de acerto de um cliente, andando pelas colunas A Fazer → Fazendo → Feito.
- [x] **`doc-liber_soc_settlement-linhas.png`**
  - O que capturar: Linhas da operação de consignação com as colunas Em mãos, Vendas, Mapa, Acerto, Alvo, Reposição, Devolução e a etiqueta de Situação
  - Legenda no manual: A tela do acerto: contexto à esquerda (Em mãos, Vendas, Mapa), decisão à direita (Acerto, Reposição, Devolução) e a saúde de cada título na ponta.
- [x] **`doc-liber_soc_settlement-ruptura.png`**
  - O que capturar: Relatório Ruptura em pivô, agrupado por natureza (Estoque, Manual, Falta, Tempo) e cliente, com a soma de exemplares faltantes
  - Legenda no manual: Ruptura com causa: quantos exemplares faltaram, onde, e — o que importa para agir — por quê.


## Fiscal da consignação — `liber_soc_fiscal_br.html`

Página: `/liber_site/static/docs/liber_soc_fiscal_br.html`

- [x] **`doc-liber_soc_fiscal_br-gerar-nota.png`**
  - O que capturar: Pedido C confirmado com o botão Criar nota no lugar do Criar fatura, e o botão inteligente Nota mostrando 'A emitir'
  - Legenda no manual: O Pedido C confirmado: em vez de "Criar fatura", o botão Criar nota — e o indicador Nota dizendo se a remessa já foi emitida.


## Auditoria pelo XML — `liber_soc_audit.html`

Página: `/liber_site/static/docs/liber_soc_audit.html`

- [x] **`doc-liber_soc_audit-linhas.png`**
  - O que capturar: Auditoria calculada com linhas divergentes destacadas, colunas Esperado, Mapa e Diferença, e a coluna Resolução por linha
  - Legenda no manual: A reconciliação: o que o fiscal diz (Esperado) contra o que a prateleira mostra (Mapa), com a Diferença destacada e a Resolução a decidir por linha.
- [x] **`doc-liber_soc_audit-ajuste.png`**
  - O que capturar: Movimento de ajuste gerado pela auditoria, com deltas positivos e negativos por título e o lançamento contábil de valor vinculado
  - Legenda no manual: O ajuste materializado: cada delta corrige a prateleira pelo estoque, e a diferença de valor vira um lançamento contábil rastreável.


## Contratos de direitos autorais — `liber_copyright_contracts.html`

Página: `/liber_site/static/docs/liber_copyright_contracts.html`

- [x] **`doc-liber_copyright_contracts-form.png`**
  - O que capturar: Formulário de um contrato de direitos autorais, com datas, prazo de renovação e a aba de direitos autorais
  - Legenda no manual: O formulário do contrato: datas e renovação à esquerda, responsável e arquivo à direita, e as linhas de royalty na aba abaixo.
- [x] **`doc-liber_copyright_contracts-partner.png`**
  - O que capturar: Cadastro de um contato com o botão inteligente Contratos e a aba listando os contratos em que ele é favorecido
  - Legenda no manual: No contato do autor, o botão Contratos abre tudo em que ele é favorecido.


## Cálculo de royalties — `liber_copyright_contracts_analytics.html`

Página: `/liber_site/static/docs/liber_copyright_contracts_analytics.html`

- [x] **`doc-liber_copyright_contracts_analytics-wizard.png`**
  - O que capturar: Assistente Criar Contas Analíticas listando os favorecidos do contrato com o nome sugerido de cada conta
  - Legenda no manual: O assistente de criação: uma linha por favorecido × obra, com o nome padrão já montado.
- [x] **`doc-liber_copyright_contracts_analytics-debts.png`**
  - O que capturar: Relatório Dívidas de Royalties em visão pivô, com Provisionado, Pago e Saldo por favorecido e ano
  - Legenda no manual: Dívidas de Royalties: o provisionado, o pago e o saldo de cada favorecido, ano a ano.


## IRRF sobre direitos — `liber_copyright_contracts_taxes.html`

Página: `/liber_site/static/docs/liber_copyright_contracts_taxes.html`

- [x] **`doc-liber_copyright_contracts_taxes-mode.png`**
  - O que capturar: Aba Favorecido do contato com o Modo de IRRF em botões de opção: Tabela Progressiva, Percentual Manual e Isento
  - Legenda no manual: O modo de IRRF no cadastro do favorecido: tabela, percentual fixo ou isenção.
- [x] **`doc-liber_copyright_contracts_taxes-batch.png`**
  - O que capturar: Fatura acumuladora do IRRF com uma linha por obra e a referência Impostos de Direitos Autorais/001
  - Legenda no manual: O lote do imposto: uma linha por obra, referência com o número do lote e as origens listadas na referência de pagamento.


## Pagamento de royalties — `liber_copyright_contracts_payments.html`

Página: `/liber_site/static/docs/liber_copyright_contracts_payments.html`

- [x] **`doc-liber_copyright_contracts_payments-bill.png`**
  - O que capturar: Fatura de fornecedor gerada para um autor, com uma linha por obra e a referência contrato · favorecido
  - Legenda no manual: A fatura do autor: uma linha por obra com saldo, vencimento pelo prazo configurado e o contrato de origem no cabeçalho.


## Prestação de contas — `liber_copyright_contracts_reports.html`

Página: `/liber_site/static/docs/liber_copyright_contracts_reports.html`

- [x] **`doc-liber_copyright_contracts_reports-author.png`**
  - O que capturar: Aba Favorecido do contato: identificação, IRRF, contas bancárias e as linhas de royalty com saldo
  - Legenda no manual: A página do autor: tudo o que o extrato usa, num lugar só.
- [x] **`doc-liber_copyright_contracts_reports-pdf.png`**
  - O que capturar: PDF da prestação de contas: resumo com período, valor total, IRRF e valor a receber, seguido da tabela de obras
  - Legenda no manual: O extrato do autor: resumo no topo, depois obra por obra, faturas, vendas especiais e adiantamentos.


## Emissão de NF-e — `liber_nfe_focus.html`

Página: `/liber_site/static/docs/liber_nfe_focus.html`

- [ ] **`doc-liber_nfe_focus-fatura.png`**
  - O que capturar: Fatura de cliente com a faixa verde 'NFe autorizada' e, no cabeçalho, os botões Emitir NFe, Consultar SEFAZ, Carta de Correção e Cancelar NFe
  - Legenda no manual: A fatura com a nota autorizada: a faixa verde no topo e, no cabeçalho, os verbos da nota — emitir, consultar, corrigir e cancelar.
- [ ] **`doc-liber_nfe_focus-empresa.png`**
  - O que capturar: Ficha da empresa, grupo 'NFe — Focus NFe': credenciais (ambiente, tokens mascarados, prefixo da referência, botão Testar conexão) e dados fiscais/padrões com o botão Gerar impostos por CFOP
  - Legenda no manual: A configuração da empresa: credenciais à esquerda, padrões fiscais à direita, e os dois botões que evitam surpresa — testar a conexão e gerar os impostos por CFOP.
- [ ] **`doc-liber_nfe_focus-aba.png`**
  - O que capturar: Aba 'NFe (Focus)' de uma fatura autorizada, com chave de acesso, número, série, protocolo à esquerda e CFOP, referência e ambiente à direita
  - Legenda no manual: A aba NFe (Focus): à esquerda o que a SEFAZ devolveu, à direita a operação fiscal que gerou a nota.


## Importação de XML de NF-e — `liber_nfe_xml.html`

Página: `/liber_site/static/docs/liber_nfe_xml.html`

- [x] **`doc-liber_nfe_xml-lista.png`**
  - O que capturar: Lista do painel NFe XML com colunas de direção, chave de acesso, cliente, número e valor da DANFE e situação
- [x] **`doc-liber_nfe_xml-form.png`**
  - O que capturar: Formulário de uma nota no painel NFe XML, com dados fiscais do emitente e destinatário, chave de acesso e a lista de itens extraída do XML
- [x] **`doc-liber_nfe_xml-sefaz.png`**
  - O que capturar: Lista de varreduras SEFAZ com data, empresa, situação e contadores de documentos, NF-e importadas e cancelamentos


## Notas de remessa — `liber_nfe_remessa.html`

Página: `/liber_site/static/docs/liber_nfe_remessa.html`

- [x] **`doc-liber_nfe_remessa-lista.png`**
  - O que capturar: Lista de remessas com número REM, data, destinatário, origem da remessa, documento de origem e total
- [x] **`doc-liber_nfe_remessa-form.png`**
  - O que capturar: Formulário de uma nota de remessa confirmada, com a faixa Simples remessa e o botão que abre a baixa automática


## Integração Metabooks — `liber_metabooks_integration.html`

Página: `/liber_site/static/docs/liber_metabooks_integration.html`

- [x] **`doc-liber_metabooks_integration-settings.png`**
  - O que capturar: Página de configurações do Metabooks com usuário, senha, código de autorização e o botão Testar conexão
- [x] **`doc-liber_metabooks_integration-job.png`**
  - O que capturar: Registro de importação de catálogo com progresso, total de livros, páginas e situação Em execução
- [x] **`doc-liber_metabooks_integration-envio.png`**
  - O que capturar: Formulário de um envio para a Metabooks com os botões Buscar alterações, Verificar e Gerar planilha, e a aba de alterações com colunas Antes e Depois


## Orçamento — `liber_budget.html`

Página: `/liber_site/static/docs/liber_budget.html`

- [x] **`doc-liber_budget-lines.png`**
  - O que capturar: Formulário do orçamento com as linhas: Planned, Theoretical e Practical lado a lado, linhas em vermelho abaixo do planejado.
  - Legenda no manual: As linhas do orçamento: planejado, teórico e realizado lado a lado, com drill-down por linha.


## Arquivos no Dropbox — `liber_dropbox.html`

Página: `/liber_site/static/docs/liber_dropbox.html`

- [x] **`doc-liber_dropbox-files.png`**
  - O que capturar: Lista de Arquivos com o painel de pastas à esquerda, colunas de tags, contatos e produto, e os botões de baixar e compartilhar por linha
  - Legenda no manual: A tela de Arquivos: pastas no painel à esquerda — cada pessoa só vê as suas —, vínculos nas colunas e as ações em cada linha.
- [x] **`doc-liber_dropbox-folder.png`**
  - O que capturar: Formulário de uma pasta com caminho, a opção Incluir subpastas e os grupos de Leitura e Escrita preenchidos
  - Legenda no manual: O mapeamento da pasta: o caminho no Dropbox à esquerda, e à direita a decisão que importa — quem lê, quem escreve.
- [x] **`doc-liber_dropbox-share.png`**
  - O que capturar: Ficha de um arquivo compartilhado, com Link compartilhado, Compartilhado por, Compartilhado em e Link expira em preenchidos
  - Legenda no manual: O razão do compartilhamento: o link, quem pediu, quando — e a data em que ele morre.
- [x] **`doc-liber_dropbox-partner.png`**
  - O que capturar: Ficha de um contato com o botão inteligente do Dropbox mostrando a contagem de arquivos vinculados
  - Legenda no manual: No contato do autor: os contratos dele no Dropbox, a um clique — contados conforme a permissão de quem olha.


## Arquivos no Google Drive — `liber_gdrive.html`

Página: `/liber_site/static/docs/liber_gdrive.html`

- [ ] **`doc-liber_gdrive-files.png`**
  - O que capturar: Lista de Arquivos do app Drive com o painel de pastas à esquerda e as colunas de tags, contatos e produto (precisa de uma conta Drive configurada e uma pasta sincronizada)
  - Legenda no manual: A mesma tela de Arquivos do Dropbox, agora sobre o Drive: quem usa um aprendeu o outro.
- [ ] **`doc-liber_gdrive-folder.png`**
  - O que capturar: Formulário de uma pasta do Drive com o campo ID externo preenchido e os grupos de Leitura e Escrita
  - Legenda no manual: O mapeamento no Drive: o ID no lugar do caminho, e a mesma decisão de sempre — quem lê, quem escreve.


## Arquivos no GitHub — `liber_github.html`

Página: `/liber_site/static/docs/liber_github.html`

- [x] **`doc-liber_github-home.png`**
  - O que capturar: Tela inicial do Odoo com as tiles dos aplicativos, mostrando a do GitHub
  - Legenda no manual: A tela inicial do Odoo: o GitHub é uma tile como as outras, com o gato preto do serviço no lugar do ícone colorido.
  - Capturada em 20/08/2026 no `dev`. Existe porque a dúvida recorrente não é como preencher o formulário, e sim **onde fica o app** — o menu "Repositórios" só existe dentro da tile GitHub.
- [x] **`doc-liber_github-folder.png`**
  - O que capturar: Formulário de um repositório mapeado, com dono/repositório no ID externo, a branch e os grupos de Leitura e Escrita
  - Legenda no manual: O repositório como pasta: dono/repositório no ID externo, a branch, e a mesma decisão de sempre — quem lê, quem escreve.
  - Capturada em 20/08/2026 no `dev`, na pasta `capela-liber/liber-erp`.
- [x] **`doc-liber_github-files.png`**
  - O que capturar: Ficha de um arquivo espelhado, com o campo Revisão preenchido com o SHA do blob
  - Legenda no manual: A ficha do arquivo: a Revisão é o SHA do blob — mudou o conteúdo, mudou o SHA, e o sync denuncia.
  - Capturada em 20/08/2026 no `dev`. **Mudou de alvo**: o roteiro pedia a lista de arquivos "com a coluna de revisão", mas a lista de `liber.cloud.file` não traz o campo `rev` — nem como coluna opcional. O SHA só aparece na ficha, e é ela que está no manual.


## Papéis de acesso — `liber_roles.html`

Página: `/liber_site/static/docs/liber_roles.html`

- [x] **`doc-liber_roles-user.png`**
  - O que capturar: Ficha do usuário com a seção Liber / Funções: um seletor por departamento, com os níveis Assistente e Gerente.
  - Legenda no manual: A ficha do usuário: uma função por departamento, e o resto se deriva.


## Impressão sob demanda (Metabrasil) — `liber_metabrasil.html`

Página: `/liber_site/static/docs/liber_metabrasil.html`

- [ ] **`doc-liber_metabrasil-dropship.png`**
  - O que capturar: Pedido de compra da Metabrasil com a faixa laranja **Dropship** no canto superior direito, mostrando o cliente no campo "Entregar para"
  - Legenda no manual: A faixa no canto diz o destino da tiragem antes de qualquer confirmação: laranja quando vai direto ao cliente.
- [ ] **`doc-liber_metabrasil-precos.png`**
  - O que capturar: Compras ‣ Produtos ‣ Listas de preço de fornecedor, filtrado por fornecedor Metabrasil, com as colunas Tiragem e Custo do produto visíveis e pelo menos uma linha em vermelho (acima do custo)
  - Legenda no manual: A escada de preços: uma linha por tiragem, o custo do título ao lado e, em vermelho, as faixas em que imprimir custa mais do que o livro vale.
- [ ] **`doc-liber_metabrasil-frete.png`**
  - O que capturar: Janela "Adicionar envio" com a forma de entrega Dropship, depois de "Obter preço": o campo Transportadora preenchido e, abaixo, a lista das transportadoras cotadas com preço e prazo
  - Legenda no manual: Tudo que a gráfica cotou para aquele CEP, numa lista: a regra da forma de entrega pré-seleciona uma, e a escolha é sua.


## Canal de vendas do cliente — `liber_partner_commercial.html`

Página: `/liber_site/static/docs/liber_partner_commercial.html`

- [x] **`doc-liber_partner_commercial-cliente-canal-de-vendas.png`**
  - O que capturar: Ficha de uma distribuidora, aba Vendas e Compras, com o campo Canal de Vendas preenchido logo abaixo do Vendedor
  - Legenda no manual: A ficha do cliente, aba Vendas e Compras: o Canal de Vendas logo abaixo do Vendedor — é aqui que se diz que a Catavento é atendida pelo canal Livrarias.
- [x] **`doc-liber_partner_commercial-canais-de-vendas.png`**
  - O que capturar: Menu Vendas ‣ Configuração aberto mostrando o item Canais de Vendas, com a lista editável de canais atrás (colunas Empresa e Vendedores)
  - Legenda no manual: O caminho renomeado — Vendas › Configuração › Canais de Vendas — e, atrás do menu, a lista editável: um canal por linha, a coluna Empresa vazia de propósito e os vendedores de cada um.
- [x] **`doc-liber_partner_commercial-pedido-com-desconto.png`**
  - O que capturar: Pedido de venda com linhas mostrando o preço de tabela na coluna Preço unitário e a coluna de desconto com 30%
  - Legenda no manual: O pedido com a opção ligada: o preço de tabela na coluna Preço unitário e os 30% na coluna própria — o número que o royalty, a venda especial e o vDesc da NF-e leem.


## Atendimento ao cliente — `liber_support.html`

Página: `/liber_site/static/docs/liber_support.html`

- [x] **`doc-liber_support-kanban-chamados.png`**
  - O que capturar: Quadro de chamados com as colunas Novo, Em andamento, Aguardando cliente e Aguardando interno, cartões com as etiquetas de SLA nas três cores
  - Legenda no manual: O quadro de triagem: cada cartão diz quem escreveu, o tipo do assunto e a cor do prazo — No prazo, Perto do prazo ou Atrasado.
- [x] **`doc-liber_support-chamado-com-sla.png`**
  - O que capturar: Chamado urgente atrasado, com o grupo SLA mostrando os prazos de primeira resposta e resolução e a etiqueta Atrasado
  - Legenda no manual: O grupo SLA do chamado: os dois prazos, o que já foi cumprido — e a etiqueta Atrasado quando algum estourou.
- [x] **`doc-liber_support-resposta-no-chatter.png`**
  - O que capturar: Chamado resolvido com a pergunta do cliente e a resposta da equipe no histórico, e a Primeira resposta em preenchida
  - Legenda no manual: A conversa inteira mora no chamado: a pergunta que chegou por e-mail, a resposta da equipe — e a Primeira resposta em carimbada no SLA.


## Atendimento e consignação — `liber_support_soc.html`

Página: `/liber_site/static/docs/liber_support_soc.html`

- [x] **`doc-liber_support_soc-chamado-vinculado-ao-acerto.png`**
  - O que capturar: Ficha do chamado com os campos Consignação (CO) e Acordo preenchidos, o botão Consignment no topo e o histórico registrando os vínculos
  - Legenda no manual: O chamado sabe de qual CO e de qual acordo a conversa trata — e o histórico registra quando o vínculo foi feito.
- [x] **`doc-liber_support_soc-responder-com-o-mapa.png`**
  - O que capturar: Janela de resposta do chamado com o destinatário preenchido e o PDF Mapa de consignação já anexado
  - Legenda no manual: A resposta nasce com o mapa anexado; falta só o texto.
- [x] **`doc-liber_support_soc-importar-da-conversa.png`**
  - O que capturar: A tela Abrir CO desta conversa: opção Aplicar como, grade de linhas propostas com a confiança em cores, o botão Reler e o texto da conversa embaixo
  - Legenda no manual: A conversa lida e conferível: quatro títulos exatos, e a assinatura da Marta denunciada como "Não achado".


## Transportadora e coleta — `liber_transport.html`

Página: `/liber_site/static/docs/liber_transport.html`

- [x] **`doc-liber_transport-metodo-de-entrega.png`**
  - O que capturar: Método de entrega Transpo com o campo Empresa transportadora preenchido
  - Legenda no manual: O método de entrega leva o nome curto das telas; a Empresa transportadora aponta para o contato completo.
- [x] **`doc-liber_transport-entrega-com-transportadora.png`**
  - O que capturar: Transferência com transportadora, caixas, peso e o link da solicitação de coleta
  - Legenda no manual: A entrega nasceu com a Transpo; na mesma aba estão as Caixas, o Peso e, depois do pedido, o link da solicitação de coleta.
- [x] **`doc-liber_transport-pdf-da-entrega.png`**
  - O que capturar: PDF do Picking com transportadora e caixas no cabeçalho
  - Legenda no manual: O PDF da entrega (Imprimir ‣ Picking) declara a transportadora e as caixas no cabeçalho — é a folha que viaja com os volumes.
- [x] **`doc-liber_transport-solicitar-coleta.png`**
  - O que capturar: Janela Solicitar coleta com uma linha por transportadora e o aviso de entrega sem transportadora
  - Legenda no manual: Uma linha por transportadora, com caixas e peso somados — e o aviso amarelo para a entrega que ficou sem transportadora, fora do envio sem travar as demais.
- [x] **`doc-liber_transport-lote-de-coleta.png`**
  - O que capturar: Solicitação COL/ com as entregas da Transpo e o e-mail enviado no histórico
  - Legenda no manual: O lote COL/ com as entregas de uma transportadora: o e-mail enviado mora no histórico, e a Data combinada e o Protocolo guardam a resposta.


## Prateleiras e transferências internas — `liber_stock_shelves.html`

Página: `/liber_site/static/docs/liber_stock_shelves.html`

- [x] **`doc-liber_stock_shelves-prateleira.png`**
  - O que capturar: Ficha do local EL-VG/Stock/EL-000196 (Inventário ‣ Configuração ‣ Locais), tipo Interno, local principal EL-VG/Stock
  - Legenda no manual: A prateleira é um local comum do Odoo: o nome é o código, e o Local principal é o estoque do armazém.
- [x] **`doc-liber_stock_shelves-em-maos.png`**
  - O que capturar: Ficha de um livro que está em duas prateleiras ‣ botão Em mãos: lista por Local com a quantidade de cada prateleira
  - Legenda no manual: O mesmo título em duas prateleiras. O total é a soma; quem separa precisa da linha.
- [x] **`doc-liber_stock_shelves-transferencia-interna.png`**
  - O que capturar: Transferência interna (EL-VG/INT/) em Pronto, com Local de origem e Local de destino em prateleiras e uma linha de produto
  - Legenda no manual: Uma transferência interna pronta para validar: origem e destino são prateleiras, e a linha diz quantos vão.
- [x] **`doc-liber_stock_shelves-realocar.png`**
  - O que capturar: Inventário físico com duas linhas marcadas e a janela Realocar aberta (Para local, Motivo da realocação)
  - Legenda no manual: Duas linhas marcadas, um destino, um motivo. O movimento é imediato — não há transferência para validar depois.
- [x] **`doc-liber_stock_shelves-visao-geral.png`**
  - O que capturar: Inventário ‣ Visão geral com o cartão Transferências internas ao lado de Recebimentos
  - Legenda no manual: O cartão existe porque o ajuste "Locais de armazenamento" está ligado; sem ele o Odoo o esconde e arquiva o tipo de operação.

## Inventário físico: contar e ajustar — `liber_stock_count.html`

Página: `/liber_site/static/docs/liber_stock_count.html`

Cena: `scripts/seed_stock_count_demo.py` no `testing` (prateleiras EL-000101 e
EL-000102 sob WH/Stock; contagem pedida a `video_logistica`, duas linhas contadas).
O assistente fotografa como `video_logistica`; o gerente, como `admin`.

- [x] **`doc-liber_stock_count-assistente.png`**
  - O que capturar: Inventário físico logado como Logística/Assistente, filtro Minhas contagens: as três linhas de EL-000101, duas com Contado e Diferença, nenhum botão Aplicar
  - Legenda no manual: A tela de quem conta: Contado preenchido, Diferença calculada, e nenhum Aplicar à vista. O estoque ainda não mudou.
- [x] **`doc-liber_stock_count-solicitar.png`**
  - O que capturar: Inventário físico como admin agrupado por Local, grupo WH/Stock/EL-000102 aberto e suas linhas marcadas, janela Solicitar uma contagem aberta (Atribuir a, Scheduled at) — capturar_manual.py --clicar (o link Em mãos da ficha abre o relatório de Locais, que não tem o botão)
  - Legenda no manual: Uma prateleira marcada, uma pessoa, uma data. A contagem pedida aparece no Minhas contagens dela.
- [x] **`doc-liber_stock_count-gerente.png`**
  - O que capturar: Inventário físico como admin, filtro A ser aplicado: as linhas contadas com Diferença, botão Aplicar em cada uma e Aplicar tudo no cabeçalho
  - Legenda no manual: A mesma lista, vista pelo gerente: Aplicar em cada linha e Aplicar tudo no cabeçalho.
- [x] **`doc-liber_stock_count-motivo.png`**
  - O que capturar: Depois de Aplicar tudo: a janela Inventário físico com Motivo do inventário e a data, botão Atualizar quantidades
  - Legenda no manual: O motivo vira o nome do movimento. Seis meses depois, é ele que explica por que o número mudou.

## Bipagem entre prateleiras — `liber_stock_scan.html`

Página: `/liber_site/static/docs/liber_stock_scan.html`

- [x] **`doc-liber_stock_scan-tela.png`**
  - O que capturar: Inventário ‣ Operações ‣ Bipagem, vazia: o campo em foco e os três passos
  - Legenda no manual: Um campo e três passos. O passo aceso é o que o próximo bipe preenche.
- [x] **`doc-liber_stock_scan-livros.png`**
  - O que capturar: A tela depois de bipar a origem e duas vezes o mesmo livro, com a recusa de um livro que está em outra prateleira (capturar_manual.py --digitar)
  - Legenda no manual: Origem aberta, dois bipes do mesmo título, e a recusa em vermelho: o livro bipado por engano está na EL-000043 e na raiz, não aqui.

## Painel de Vendas — `liber_sales_dashboard.html`

Página: `/liber_site/static/docs/liber_sales_dashboard.html`

- [x] **`doc-liber_sales_dashboard-painel.png`**
  - O que capturar: O painel de Vendas aberto no perfil de Gerente de Vendas: os cinco cartões com a comparação, a linha do Faturamento e o gráfico por canal
  - Legenda no manual: Em cima, os cinco cartões e o Faturamento; embaixo, o vendido pelos pedidos e o vendido com nota, por canal.
- [x] **`doc-liber_sales_dashboard-notas-sem-pedido.png`**
  - O que capturar: A lista Vendas ‣ Notas fiscais ‣ Notas sem pedido, agrupada por mês, com a coluna Valor líquido somada no rodapé
  - Legenda no manual: Notas sem pedido: cada linha é uma venda que saiu com nota sem passar por pedido — venda direta, ou uma fatura que perdeu o vínculo.


## Capa e miolo para a Metabrasil — `liber_metabrasil_onix.html`

Página: `/liber_site/static/docs/liber_metabrasil_onix.html`

- [x] **`doc-liber_metabrasil_onix-secao.png`**
  - O que capturar: Aba Compras de um livro completo, com a seção Arquivos para a Metabrasil (Capa, Miolo e a etiqueta Completos) abaixo das tiragens
  - Legenda no manual: A seção na aba Compras: Capa e Miolo à esquerda, a situação do livro à direita.
