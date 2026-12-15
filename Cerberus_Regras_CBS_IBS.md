# Cerberus — regras de negócio de CBS e IBS

**Posição normativa em 14 de dezembro de 2026**  
**Revisão 2 — classificação por NCM e compras governamentais detalhadas**  
**Escopo principal:** compra e venda nacional de mercadorias, com NF-e. O documento também define o tratamento de fornecedores do Simples, contratos públicos, operações especiais e a integração com a apuração assistida. As fórmulas gerais servem às operações ad valorem do regime regular.

## 1. Decisão de arquitetura

O imposto deve ser **calculado por item e por operação**. O produto guarda a classificação fiscal e os fatos sobre a mercadoria. O fornecedor guarda seu perfil fiscal por vigência. Uma regra fiscal resolve a tributação usando esses dois cadastros, o perfil do adquirente, o local da operação, a finalidade, o contrato e o momento do fato gerador.

O Cerberus precisa registrar, em campos distintos, o valor estimado na cotação, o valor declarado no XML, o valor recalculado na conferência, o crédito elegível e o crédito efetivamente apropriado. Uma venda do mesmo SKU pode ter o mesmo NCM e tratamento diferente conforme o contrato e o destino. Uma saída tributada pode ter sido precedida de uma entrada sem crédito.

## 2. Calendário e alíquotas

| Período | CBS | IBS | Regra de implementação |
|---|---:|---:|---|
| 2026, padrão de teste | 0,90% | UF 0,10%, município 0% | Destaque conforme a obrigação do documento e do contribuinte. Recolhimento dispensado para quem cumprir as obrigações acessórias. As alíquotas-teste não se aplicam ao Simples Nacional. Valor demonstrativo de operação dispensada não vira crédito nem acréscimo financeiro automático. Preservar PIS/Cofins e os demais tributos vigentes. |
| 2027, padrão do regime regular | **10,40%** | **UF 0,05% + município 0,05%** | A Resolução do Senado nº 61/2026 fixou **10,50% de referência**. O art. 347 reduz 0,10 ponto percentual. CBS substitui PIS/Cofins no cronograma. ICMS e ISS continuam. IPI tem redução a zero com as exceções constitucionais ligadas à ZFM. Compras governamentais elegíveis têm tratamento próprio. |
| 2028 | Referência de 2028 menos 0,10 p.p., na regra geral | UF 0,05% + município 0,05% | Carregar o ato de 2028 quando publicado. |
| 2029–2032 | Conforme ato vigente | Transição com ICMS/ISS | Carregar alíquotas do IBS e manter o motor de ICMS/ISS. As alíquotas de ICMS/ISS passam, em regra, a 90%, 80%, 70% e 60% das alíquotas previstas nas respectivas legislações. Esses fatores são de ICMS/ISS. |
| 2033 em diante | Conforme ato vigente | Regime pleno, conforme os entes e a legislação | IBS substitui ICMS/ISS no cronograma. |

Referência e aplicação devem ser campos separados. O ajuste de 0,10 p.p. é proporcional para operações com alíquotas reduzidas nos regimes diferenciados. Combustíveis e outros regimes específicos exigem regra própria. Os processos ADI 8053 e 8071 questionam o cronograma. A parametrização acima segue os atos publicados consultados e deve ser revalidada antes da virada. A liminar solicitada em processo judicial não é uma ordem concedida. O motor deve aceitar alteração de vigência por ato ou decisão aplicável.

Fontes: [LC 214/2025, arts. 343–349 e regras de transição](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm), [Resolução SF nº 61/2026](https://legis.senado.gov.br/norma/44612226/publicacao/44616287), [ADI 8053](https://portal.stf.jus.br/processos/detalhe.asp?incidente=7761308), [ADI 8071](https://portal.stf.jus.br/processos/detalhe.asp?incidente=7773512) e [CGIBS sobre obrigação e rejeição automática em 2026](https://www.cgibs.gov.br/receita-federal-e-comite-gestor-do-ibs-esclarecem-adiamento-das-regras-de-validacao-dos-documentos-fiscais-eletronicos).

## 3. Cadastro de produtos, NCM e matriz fiscal

| Cadastro | Campos principais | Regra |
|---|---|---|
| Produto | SKU, descrição fiscal detalhada, NCM de oito dígitos, unidade comercial e tributável, fatores de conversão, GTIN quando aplicável | Validar NCM na data pertinente. Um código válido ainda precisa representar corretamente a mercadoria. |
| Evidências da classificação | Composição, aplicação, apresentação, modelo, ficha técnica, ato ou solução de consulta quando aplicável, responsável pela validação | Usar os atributos exigidos pelo enquadramento. Guardar o histórico quando o NCM ou os atributos mudarem. |
| Matriz IBS/CBS | CST e cClassTrib, dispositivo legal e anexo, data inicial e final, regimes elegíveis, natureza da operação, direção, finalidade, destino, condições do cliente e do contrato | O NCM sugere regras candidatas. O motor exige prova das condições e resolve CST e cClassTrib compatíveis com a tabela oficial e o modelo de documento. |
| Efeitos da regra | Tributação integral, alíquota zero, isenção, imunidade, redução, suspensão, diferimento, monofasia, crédito presumido, condições de estorno e grupos esperados no XML | Guardar redução e parâmetros por tributo. Vincular cCredPres somente quando cabível. |
| Tabelas oficiais | NCM, CST/cClassTrib e indicadores, cCredPres, alíquotas, códigos de município e versões de NT/schema | Registrar fonte, versão, vigência e data de importação. Manter o conjunto aplicável a cada operação histórica. |

### 3.1. Quando o produto muda a alíquota

O NCM identifica a mercadoria e localiza regras candidatas. O enquadramento fiscal exige cruzar o código, a descrição do produto no dispositivo legal e as condições da operação. A lei pode listar um código de oito dígitos, uma subposição, uma posição ou outro agrupamento. O motor precisa interpretar o nível previsto na lei e suas exclusões, sem depender de uma igualdade entre dois códigos de oito dígitos.

| Tratamento, regime regular em 2027 | Exemplo de enquadramento | CBS | IBS total |
|---|---|---:|---:|
| Padrão | Venda nacional comum de mercadoria sem tratamento específico | 10,40% | 0,10% |
| Redução de 60% | Sabão de toucador que atende à descrição e ao NCM 3401.11.90, Anexo VIII | 4,16% | 0,04% |
| Alíquota zero | Arroz classificado nas subposições 1006.20 ou 1006.30 ou no código 1006.40.00, Anexo I | 0% | 0% |
| Tratamento condicionado ao adquirente | Dispositivo médico do Anexo IV que atende aos requisitos da Anvisa. Pode ter redução de 60% na operação comum e alíquota zero quando o adquirente se enquadra no art. 144, II | 4,16% ou 0% | 0,04% ou 0% |

Os exemplos isolam CBS e IBS e consideram a carga do item antes de eventual tratamento geral de compras governamentais. Redução de 60% significa aplicar 40% da alíquota correspondente. O art. 144, II, inclui aquisições por administração direta, autarquias, fundações públicas e determinadas entidades de saúde imunes com CEBAS que comprovem prestação ao SUS. O exemplo demonstra por que o mesmo SKU e NCM podem produzir alíquotas diferentes.

### 3.2. Como o motor deve resolver o enquadramento

1. Validar o NCM do SKU e sua vigência. Consultar a classificação técnica, a composição, a apresentação, o uso e o registro do produto conforme o caso.
2. Encontrar as regras candidatas pelo código ou agrupamento previsto na norma. Conferir a descrição do anexo, as exclusões, a vigência e a natureza da operação.
3. Validar condições do emitente, adquirente, destinação e contrato. Usar NBS ou a classificação de serviço exigida no documento aplicável para serviços, conforme a hipótese legal.
4. Selecionar CST e cClassTrib com os indicadores oficiais, calcular as alíquotas efetivas por tributo e gravar regra, justificativa e versão junto ao item.

**Aplicação à STELMAT.** O fato de uma câmera ser usada no monitoramento de uma escola ou comprada por uma prefeitura é insuficiente para conceder a redução setorial de 60% do art. 142. A hipótese exige enquadramento no Anexo XI e atendimento às condições do inciso aplicável. O tratamento geral de compra governamental pode ser aplicável ao contrato mesmo quando a câmera tem tributação padrão como produto. Em contratos com câmeras, instalação, licença e monitoramento, identificar a natureza de cada fornecimento e avaliar se há fornecimentos distintos ou principal com acessórios nos termos do art. 7º.

**Prioridade.** Avaliar a regra específica e as condições legais antes da regra geral. Só combinar reduções quando houver previsão. Se faltarem dados ou duas regras incompatíveis forem elegíveis, encaminhar a linha ao fiscal antes da emissão ou da apropriação. A classificação de estoque é distinta da finalidade efetiva da operação. CFOP, CST/cClassTrib e NCM têm papéis próprios. Receber o NCM de um fornecedor pode gerar uma sugestão ou divergência. A aprovação interna atualiza o cadastro sob nova versão.

Fontes: [RFB — Sistema Classif e download NCM](https://www.gov.br/receitafederal/pt-br/assuntos/aduana-e-comercio-exterior/classificacao-fiscal-de-mercadorias/download-ncm-nomenclatura-comum-do-mercosul), [Portal NF-e — tabelas](https://www.nfe.fazenda.gov.br/portal/listaConteudo.aspx?AspxAutoDetectCookieSupport=1&tipoConteudo=%2FNJarYc9nus%3D), [LC 214/2025, arts. 125, 128, 135 e anexos](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm).

## 4. Fornecedores, clientes e estabelecimento próprio

O cadastro deve identificar CNPJ completo do estabelecimento ou CPF/identificação estrangeira quando aplicável, situação cadastral, IE e UF, município IBGE, endereço, CRT informado, condição de contribuinte de IBS/CBS, regime geral da empresa, forma de apuração de IBS/CBS, vigência da opção, fonte de confirmação e data da consulta. Guardar o vínculo entre matriz e filiais. Confirmar opções fiscais na esfera em que produzem efeito e aplicar o resultado ao estabelecimento envolvido. O mesmo perfil deve existir para a empresa do Cerberus e para clientes B2B, quando relevante.

| Perfil do fornecedor | Como prever e conferir | Efeito para o adquirente no regime regular |
|---|---|---|
| Regime regular | Calcular pela regra da operação e comparar com o XML. Lucro Real e Presumido, isoladamente, não definem a alíquota de IBS/CBS da linha. | Crédito dos tributos elegíveis conforme documento idôneo, valor correto, extinção do débito quando exigida e demais requisitos. |
| Simples Nacional com IBS/CBS no DAS | Aplicar o perfil e o leiaute próprios do Simples na vigência. Na cotação, pedir o valor elegível/documentável. A apuração do Simples usa a LC 123 e regras do CGSN por receita segregada, faixa, repartição e competência. | Crédito limitado ao IBS/CBS devido por meio do Simples, quando legalmente permitido e documentado. O valor não corresponde ao DAS total nem à alíquota-padrão do regime regular. |
| Simples com opção pelo regime regular de IBS/CBS | Confirmar a opção e o semestre de efeito. Aplicar a disciplina regular para ambos os tributos na operação. | Em regra, mesma análise de crédito de um fornecedor regular. |
| MEI ou fornecedor não contribuinte | Tratar cada condição em perfil próprio. Identificar se existe hipótese legal específica e o documento exigido. | Sem crédito ordinário presumido pelo ERP. Habilitar crédito presumido somente nas hipóteses expressas e mediante evidências. |
| Exterior ou regime específico | Roteamento próprio por tipo de operação e responsabilidade. Importação exige apuração específica. | Crédito depende da modalidade e dos requisitos legais. |

O comprador que recolhe IBS/CBS dentro do Simples não apropria créditos desses tributos. Ao importar o XML, preserve o CRT declarado e compare com o perfil vigente. Consulta CNPJ, consulta do Simples e comprovação da opção por apuração regular são verificações distintas. Status de optante e CRT, isoladamente, são insuficientes para presumir a opção semestral. Adote estado “pendente de comprovação” quando não houver evidência suficiente. No cadastro comercial, eventual índice por fornecedor serve para simulação e deve mostrar origem, validade e nível de confirmação.

Fontes: [LC 214/2025, arts. 41, 47–52 e 57](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm), [RFB — Simples Nacional 2027](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/setembro/simples-nacional-2027-entenda-os-novos-prazos-e-faca-sua-escolha-com-consciencia-e-tranquilidade), [Serpro — API Consulta CNPJ](https://apicenter.estaleiro.serpro.gov.br/documentacao/consulta-cnpj/).

## 5. Motor de cálculo por item

1. Identificar a empresa, a filial, o fornecedor, o adquirente e o destinatário. Registrar natureza e finalidade da operação, presencialidade, local de entrega, contratação de transporte, contrato público e evento que determina o fato gerador. Na regra geral, considerar o fornecimento, com disciplina específica para antecipações, operações continuadas e compras governamentais.
2. Resolver o local da operação conforme art. 11. Para bem móvel material, em regra use entrega ou disponibilização ao destinatário. Em operação não presencial, use o destino final indicado ao fornecedor ou ao transportador responsável nos termos legais. Registrar município IBGE e UF. Veículos, imóveis, serviços e outras exceções seguem seus próprios critérios.
3. Resolver a regra vigente e as alíquotas de CBS, IBS estadual e municipal. Separar alíquota padrão de alíquota efetiva, redução, valor diferido, tributo devolvido e ajustes específicos.
4. Calcular a **base de IBS/CBS** pelo valor integral cobrado. Incluir acréscimos, juros, multas, encargos, descontos condicionais que não reduzem a base, frete cobrado como parte da operação pelo fornecedor ou por sua conta e ordem, seguro, taxas e demais parcelas tributáveis. Deduzir descontos incondicionais documentados, o próprio IBS/CBS, IPI e demais exclusões legais. Entre 2026 e 2032, excluir ICMS, ISS, PIS/Pasep e Cofins incidentes na operação quando aplicáveis, observada a disciplina de cada parcela. Deduzir cada componente uma única vez. Frete contratado diretamente pelo comprador e documentado em separado entra no custo da compra e na conferência do seu próprio documento, conforme o caso. Reembolso por conta e ordem exige os requisitos do art. 12.
5. Para a operação ad valorem padrão, calcular cada componente separadamente:

       IBS UF = base × (alíquota efetiva UF ÷ 100)
       IBS Município = base × (alíquota efetiva Município ÷ 100)
       IBS total = IBS UF + IBS Município
       CBS = base × (alíquota efetiva CBS ÷ 100)

   Se a redução for percentual, a regra geral é alíquota efetiva = alíquota aplicável × (1 − redução ÷ 100). Diferimento, suspensão, redução de base quando prevista, monofasia por unidade e demais regimes especiais dependem de fórmulas e grupos específicos.
6. Usar aritmética decimal. Ratear frete, seguro, descontos e despesas de cabeçalho quando necessário, com critério definido e ajuste determinístico de centavos. Na entrada, usar as parcelas por item do XML como evidência primária. Na saída, aplicar precisão, tolerância e arredondamento do schema/NT pertinente e totalizar os valores dos itens conforme o leiaute. Manter memória de cada parcela.

Fonte: [LC 214/2025, arts. 10–16, 27 e 347](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm), [Decreto nº 12.955/2026](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/decreto/d12955.htm), [Regulamento do IBS e alterações](https://cgibs.gov.br/regulamentos).

## 6. Compras, custo e conferência

**Cotação e pedido.** Solicitar preço por unidade, desconto e sua condição, frete e responsável, despesas, tributos incluídos ou acrescidos, local de entrega, perfil e vigência do fornecedor. Exibir em colunas o desembolso estimado, o crédito estimado por tributo e o custo líquido estimado. A origem dos índices deve ser a regra fiscal por operação no regime regular, ou o valor elegível documentado/estimado separadamente nas compras do Simples.

**Recebimento.** Importar XML autorizado e protocolo, verificar emitente, destinatário e status, fazer vínculo com pedido e recebimento físico. Comparar por item quantidade, unidade e conversão, preço, NCM, CFOP, CST/cClassTrib, destino, base, alíquotas nominais e efetivas, redução, valores de CBS/IBS UF/município, exigências de grupos especiais e totais. Separar valor ausente de zero informado. O DANFE auxilia a operação. O XML e os eventos são a evidência fiscal.

**Divergências.** Preservar XML e recálculo. Exibir esperado, informado, diferença, regra e justificativa. Aplicar tolerância documentada para arredondamento. Divergência de enquadramento, ausência indevida de campo ou fornecedor sem perfil comprovado vai ao fiscal. Manter recebimento físico, lançamento financeiro, escrituração e liberação de crédito com estados próprios. Regularizar por procedimento e documento/evento permitido, conforme o caso. Alterar o XML recebido ou aceitar mudança de imposto por simples edição interna compromete a trilha. Um documento autorizado ainda pode conter divergências fiscais.

**Custo líquido.** Valor financeiro da aquisição + custos diretamente atribuíveis pagos fora da nota − tributos recuperáveis, conforme reconhecimento fiscal/contábil. Tributos sem recuperação permanecem no custo quando aplicável. Exibir crédito potencial e crédito apropriado em colunas distintas. Se um frete ou imposto já integra o valor financeiro, não somar de novo. Para a margem prevista pelo comprador, mostrar separadamente a estimativa de crédito pendente. Integrar o custo contábil conforme política de reconhecimento validada pela contabilidade.

**Crédito.** Documento idôneo e destinação elegível. A regra geral exige extinção do débito por modalidade legal. O art. 48 dispensa essa condição quando nenhuma das duas modalidades ali referidas tiver sido implementada, exigindo destaque correto. Modelar essa regra com vigência e evidência, sem equiparar pagamento do boleto comercial à extinção do débito fiscal. Vedar uso/consumo pessoal nos termos do art. 57 e observar outras vedações. Imunidade, isenção, zero, diferimento e suspensão não geram crédito ordinário ao adquirente nas hipóteses do art. 49, ressalvadas previsão de crédito presumido e regras específicas, como exigência posterior de tributo suspenso. Casos de uso empresarial ou imobilizado devem seguir a elegibilidade legal. Devoluções, cancelamentos e perdas exigem ajuste conforme a hipótese. Estados mínimos por tributo: estimado, não elegível, pendente, apropriado e ajustado/estornado.

**Exemplo de compra padrão em 2027.** Mercadoria R$ 1.000,00 + frete cobrado pelo fornecedor R$ 80,00 + seguro R$ 20,00 − desconto incondicional de R$ 100,00. Base R$ 1.000,00, sob a premissa didática de ausência de outros ajustes. CBS R$ 104,00, IBS UF R$ 0,50 e IBS municipal R$ 0,50. Desembolso R$ 1.105,00 se os tributos são cobrados adicionalmente. Custo líquido de R$ 1.000,00 se houver recuperação integral. Se o mesmo desembolso tiver apenas R$ 20,00 de crédito elegível documentado, o custo líquido será R$ 1.085,00. O segundo cenário ilustra a comparação comercial e não representa uma alíquota do Simples.

Fontes: [LC 214/2025, arts. 12, 27, 47–57 e 348](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm), [Portal NF-e — notas técnicas e cronogramas](https://www.nfe.fazenda.gov.br/PORTAL/informe.aspx?AspxAutoDetectCookieSupport=1&ehCTG=false).

## 7. Vendas, preço e faturamento

No orçamento, resolver a tributação esperada por linha e exibir valor-base comercial, tributos e total do cliente. No faturamento, recalcular com dados efetivos, vigência e entrega. Mudança de endereço, estabelecimento, desconto, frete, finalidade ou contrato exige revalidação. Registrar se o preço pactuado é líquido dos novos tributos ou valor final com tributos incluídos. Divergência com a condição contratada exige revisão comercial e fiscal antes da emissão.

**Venda a partir do custo.** Exemplo simplificado em 2027, mercadoria padrão, custo líquido de R$ 1.000,00, sem outros componentes e com margem alvo de 20% sobre o preço líquido de CBS/IBS. Preço-base = 1.000 ÷ (1 − 0,20) = R$ 1.250,00. CBS R$ 130,00. IBS UF e municipal R$ 0,63 cada, se o arredondamento do exemplo for comercial por componente. Total R$ 1.381,26. Aplicar no XML a regra oficial de arredondamento da versão. Markup de 20% sobre o custo produziria R$ 1.200,00 de base. O layout comercial precisa identificar qual métrica está sendo usada.

**Venda com total fechado.** Se R$ 1.105,00 é o preço final e só há CBS e IBS calculados sobre a mesma base, a base é 1.105 ÷ 1,105 = R$ 1.000,00. Havendo ICMS/IPI, descontos, frete, IS, regimes especiais ou bases diferentes, decompor as parcelas e resolver a composição real. O cálculo simplificado serve apenas ao cenário descrito.

**Faturamento e XML.** Gerar os grupos do item de IBS/CBS, seus componentes, CST/cClassTrib e totalizadores conforme o leiaute vigente. Mapear explicitamente vNF, vItem e vNFTot quando aplicáveis. O valor faturado, o boleto, as duplicatas e o contas a receber precisam refletir o total contratual/fiscal correto, evitando somar os tributos duas vezes. O destaque demonstrativo de 2026 segue o tratamento próprio do período. A publicação da NT 2025.002 v1.61 foi anunciada em 09/12/2026. Controlar vigência de schema e de regra de validação em produção separadamente. Exemplo: a exigência automática W60-05 para vNFTot, quando aplicável, está prevista na versão publicada para produção em 26/04/2027. Essa data é de validação técnica.

Fontes: [LC 214/2025, arts. 10–16](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm), [Portal NF-e — avisos técnicos](https://www.nfe.fazenda.gov.br/PORTAL/informe.aspx?AspxAutoDetectCookieSupport=1&ehCTG=false), [NT 2025.002 v1.61 — regra W60-05, cópia pública](https://www.reformatributaria.com/wp-content/uploads/2026/12/NT_2025.002_v1.61_RTC.pdf#page=91).

## 8. Vendas para órgãos públicos

O motor deve resolver separadamente a elegibilidade ao redutor (arts. 370 e 472), a destinação dos tributos (arts. 372 e 473) e o momento do fato gerador (art. 10, § 2º, quando aplicável). A elegibilidade deve ficar no contrato ou na operação, pois o mesmo órgão pode realizar compras com tratamentos diferentes.

### 8.1. Identificar quem contratou e verificar exceções

| Cenário | Tratamento no Cerberus |
|---|---|
| Administração direta federal, estadual, distrital ou municipal | Identificar o ente contratante, o CNPJ do adquirente e a unidade destinatária. Em contrato com secretaria municipal, registrar o município e a unidade que efetivamente recebe. |
| Autarquia ou fundação pública | Validar natureza jurídica e esfera vinculada para enquadramento e destinação. |
| Consórcio público de direito público | Emitir em nome do consórcio. Equiparar ao município da sede para fixação das alíquotas. A destinação da arrecadação considera a participação dos entes no financiamento, nos termos do art. 473, §§ 4º e 5º. |
| Empresa pública ou sociedade de economia mista | Verificar a natureza jurídica e eventual regra específica. A participação estatal, isoladamente, é insuficiente para aplicar os arts. 472 e 473. |
| STELMAT vende para integradora privada que revende à prefeitura | A primeira venda é uma operação entre empresas privadas. Avaliar a elegibilidade separadamente na venda da integradora ao ente público. |
| Aquisição simultaneamente presencial e dispensada de licitação | A combinação afasta o redutor e a destinação especial. Uma compra dispensada, mas não presencial, deve ser analisada pelas demais condições. |
| Operações sujeitas ao Simples no DAS ou MEI, ou a alíquotas nacionalmente uniformes listadas no art. 472 | Avaliar as exceções ao redutor previstas no parágrafo único. Se o emitente do Simples optou pelo regime regular de IBS/CBS, verificar o perfil efetivo da operação antes de decidir. |

**Dados do contrato.** Guardar CNPJ, natureza jurídica, ente, número do contrato e do empenho quando aplicável, adquirente, unidade destinatária, modalidade, presencialidade, dispensa, regime efetivo do emitente, resultado dos testes legais, fundamento e versão da regra. Manter avaliação separada para o redutor e para a destinação. A exclusão de uma regra não deve desabilitar a outra por efeito de um único campo cadastral.

### 8.2. Calcular o redutor e a destinação por tributo

**CBS em 2027.** A Resolução do Senado nº 61/2026 fixa redutor de 39,7% sobre as alíquotas da CBS nas contratações elegíveis. Em produto padrão, a alíquota é 10,40% × (1 − 0,397) = **6,2712%**. Sobre R$ 1.000,00, a CBS ilustrativa é R$ 62,71. Se uma redução própria de 60% e o redutor governamental forem ambos aplicáveis, o cálculo sucessivo é 10,40% × 0,40 × 0,603 = 2,50848%, antes da precisão exigida pelo documento. O motor deve armazenar os dois fundamentos em campos separados e seguir a precisão oficial ao gerar o XML.

| Contratante elegível | Destinação do IBS em 2027, antes de eventual redução própria do item |
|---|---|
| Município | Concentrar o IBS no componente municipal de 0,10%. Componente estadual zero. |
| Estado | Concentrar o IBS no componente estadual de 0,10%. Componente municipal zero. |
| Distrito Federal | Concentrar o IBS no componente distrital conforme o leiaute. |
| União | Zerar os componentes estadual e municipal de IBS e aplicar a regra própria de composição da compra federal, observando os arts. 372 e 473 e o leiaute vigente. |

O percentual de 39,7% da Resolução nº 61/2026 foi fixado sobre a CBS. O IBS deve usar a regra aplicável ao tributo e ao período. A destinação especial do IBS começa em 2027. Para CBS, a destinação especial ao contratante não se aplica em 2027 e 2028. Aplica-se a 10% da CBS em 2029, 20% em 2030, 30% em 2031, 40% em 2032 e integralmente a partir de 2033. Em 2026, a destinação especial não se aplica a nenhum dos dois tributos.

**Exemplo.** Venda de equipamento padrão, base de R$ 100.000,00, em 2027. A comparação isola IBS e CBS e supõe uma compra municipal elegível.

| Componente | Venda comum | Venda à prefeitura |
|---|---:|---:|
| CBS | R$ 10.400,00 | R$ 6.271,20 |
| IBS estadual | R$ 50,00 | R$ 0,00 |
| IBS municipal | R$ 50,00 | R$ 100,00 |
| **Total** | **R$ 10.500,00** | **R$ 6.371,20** |

### 8.3. Vincular fornecimento, documento e recebimento

Nas aquisições abrangidas pelo art. 10, § 2º, sujeitas ao art. 473, o fato gerador ocorre no pagamento. Registrar separadamente entrega ou disponibilização, ateste, emissão, liquidação administrativa e efetivo recebimento. Vincular cada recebimento parcial a contrato, documento, itens e parcelas e controlar o valor já apurado, inclusive quando houver entrega e pagamento em exercícios diferentes. O ateste e a baixa documental não substituem a confirmação do pagamento na hipótese legal. Configurar o momento tributário por tributo e vigência, considerando a transição do art. 372.

| Sequência prevista no leiaute NF-e | tpOperGov | Referência |
|---|---:|---|
| Fornecimento com pagamento posterior | 1 | Documento inicial do fornecimento |
| Recebimento de pagamento após fornecimento | 2 | Referenciar o documento de fornecimento anterior conforme a NT |
| Fornecimento com pagamento já realizado | 3 | Referenciar o documento anterior do pagamento conforme a NT |
| Recebimento antecipado, com fornecimento posterior | 4 | Documento inicial do pagamento |

Na NF-e, mapear o grupo de cabeçalho **gCompraGov** com **tpEnteGov**, **pRedutor**, **tpOperGov** e **refDFeAnt** conforme a hipótese. Mapear **gTribCompraGov** por item quando exigido, preservando a memória de composição anterior à destinação do art. 473. Validar valores por componente e a conciliação com o total fiscal. Em serviços, usar o leiaute de NFS-e aplicável.

A NT 2025.002 v1.61 usa um campo de redutor no cabeçalho com reflexos em validações de componentes de CBS e IBS. O motor deve parametrizar os efeitos legais individualmente. Antes da produção, homologar o preenchimento do XML aplicável ao exercício para a combinação de CBS reduzida, IBS destinado ao ente e eventual redução própria do produto. O exemplo de cálculo acima é referência de negócio e o preenchimento das tags depende do leiaute e das validações vigentes.

### 8.4. Propostas e contratos em andamento

Para propostas de CFTV, licenças, instalação e monitoramento, identificar os fornecimentos antes de calcular preço e documento. Na simulação, guardar a carga anterior e a nova, incluindo créditos de aquisição e efeitos da transição. O art. 374 prevê reequilíbrio econômico-financeiro nos contratos abrangidos quando houver desequilíbrio comprovado. Preservar proposta, planilha de custos, vigência e memória fiscal. Alterações de preço ou faturamento seguem o instrumento contratual aplicável.

Fontes: [LC 214/2025 compilada, arts. 7º, 10, 142, 144, 344, 347, 370, 372, 374 e 472–473](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm), [Resolução do Senado nº 61/2026, arts. 1º e 2º](https://legis.senado.gov.br/norma/44612226/publicacao/44616287), [Portal NF-e — avisos técnicos](https://www.nfe.fazenda.gov.br/PORTAL/informe.aspx?AspxAutoDetectCookieSupport=1&ehCTG=false), [NT 2025.002 v1.61 — cópia pública](https://www.reformatributaria.com/wp-content/uploads/2026/12/NT_2025.002_v1.61_RTC.pdf).

## 9. Integrações e apuração assistida

| Serviço | Uso no Cerberus |
|---|---|
| Classif/Siscomex | Importar a tabela NCM vigente em JSON. Conservar instantâneos e consultar o histórico oficial para vigências anteriores e futuras. |
| Tabelas NF-e/CGIBS/RFB | Alimentar CST, cClassTrib, indicadores, cCredPres, schemas e alíquotas por vigência. Ativar novas versões após validar o impacto. |
| Consulta CNPJ e Simples | Atualizar perfil cadastral e opção pelo Simples conforme o serviço contratado. Verificar separadamente como comprovar o regime regular de IBS/CBS e guardar a evidência. |
| Calculadora oficial | Usar o módulo/API local como referência e, conforme cobertura e homologação, como componente do cálculo. Guardar versão, entrada e saída e verificar cobertura por documento, data e regime. |
| Apuração assistida CBS | Conciliar débitos, créditos, pagamentos e recolhimentos como adquirente. A RFB anunciou em dezembro APIs com consultas e emissão de DARF nos ambientes de produção restrita e produção beta. Verificar disponibilidade de cada operação, autenticação e ambiente antes de liberar efeitos financeiros. |
| Apuração assistida IBS | Usar a documentação própria do CGIBS. Conciliar separadamente posições e pagamentos, com chave do documento, item, evento, competência e estabelecimento. Agregar no contribuinte para fechamento, preservando o detalhe por filial e ente. |

Guardar eventos de autorização, cancelamento, devolução, notas de ajuste, recolhimentos e split payment quando disponível e aplicável. Processar por chave NF-e, número do item, tributo e identificador de evento para evitar duplicidade. Conciliar por período e impedir compensação cruzada entre CBS e IBS. A situação devolvida pelos sistemas oficiais deve ter origem, data e histórico. Ajustes internos precisam indicar responsável, motivo e referência e permanecer auditáveis.

Fontes: [Manual Plataforma CBS e Calculadora](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/manuais/reforma-tributaria-do-consumo/manual-plataforma-cbs-21-maio-2026-07h40.pdf#page=16), [RFB — novas APIs de apuração](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/dezembro/liberadas-novas-apis-para-apuracao-de-cbs), [Documentação técnica CBS](https://docs.receitafederal.gov.br/apuracao-cbs), [API IBS — CGIBS](https://cgibs.gov.br/apuracao-assistida-do-ibs).

## 10. Critérios de aceite para homologação

| Cenário | Resultado esperado |
|---|---|
| Operação padrão 2026 sobre R$ 1.000 em contribuinte dispensado | CBS de teste R$ 9,00, IBS UF R$ 1,00 e IBS municipal zero. Sem incorporar valores demonstrativos ao financeiro ou crédito ordinário. |
| Operação padrão 2027 sobre R$ 1.000 | CBS R$ 104,00, IBS UF R$ 0,50 e IBS municipal R$ 0,50. |
| Operação 2027 com redução de 60% prevista em lei | Na base de R$ 1.000, CBS de R$ 41,60, IBS UF de R$ 0,20 e IBS municipal de R$ 0,20. |
| Compra nacional com fornecedor do Simples no DAS | Crédito limitado aos valores de IBS/CBS legalmente elegíveis, sem gerar crédito estimado pela taxa padrão regular como se estivesse confirmado. |
| Fornecedor muda de regime no segundo semestre | A data aplicável seleciona o perfil vigente. A reconsulta cadastral preserva o histórico de documentos anteriores. |
| NCM divergente entre produto e fornecedor | Divergência visível, XML preservado e cadastro alterado apenas mediante validação. |
| Entrega em município distinto do endereço de cobrança | O motor aplica o local definido pelo art. 11 conforme a operação e registra o município utilizado. |
| Alíquota zero, isenção e suspensão | Cada tratamento usa CST/cClassTrib e condições próprios. Valida efeitos de crédito e estorno em separado. |
| Mesmo NCM com condições diferentes | Produto com descrição ou registro incompatível não recebe o benefício. Dispositivo médico elegível do Anexo IV passa de redução de 60% para zero quando se confirmam as condições da aquisição do art. 144. |
| Compra municipal elegível em 2027, base R$ 100.000 | CBS de R$ 6.271,20 e IBS municipal de R$ 100,00, sem IBS estadual no cenário padrão. Repetir para estado, DF e União conforme a regra de composição. |
| Compra pública presencial dispensada ou venda para intermediário privado | Aplicar os testes de exceção e rastrear quem efetivamente contratou cada venda. |
| Entrega com pagamento posterior e múltiplas parcelas | Vincular documento de fornecimento e documentos de recebimento. Apurar o fato gerador conforme a hipótese e evitar duplicidade. Homologar também adiantamento seguido de entrega. |
| Devolução parcial ou cancelamento, inclusive atravessando anos | Referenciar nota e itens originais. Ajustar valor, crédito e débito conforme a regra da devolução/cancelamento e evitar duplicidade de eventos. |
| Nota com várias linhas, frete, desconto e diferença de centavo | Valores por item, base, total e pagamento conciliam com as regras técnicas vigentes. |
| Conciliação com a apuração assistida | Créditos e débitos pendentes ou confirmados ficam rastreáveis por item e tributo, sem alterar o documento original. |

**Sequência de implementação:** 1) cadastros e tabelas versionadas, 2) cálculo por item e memória, 3) importação/conferência da compra e custo, 4) venda e emissão XML, 5) crédito e apuração assistida. Para homologação, o fiscal deve validar os produtos e contratos reais da operação. Esta especificação não atribui NCMs aos equipamentos da STELMAT nem presume o regime das suas empresas ou dos seus fornecedores.
