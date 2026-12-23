# Prompt Consolidado — Regras Fiscais e Cálculos de Kits (`LOCACAO` e `COMODATO`)

Atue como Arquiteto de Sistemas e Especialista Tributário. Precisamos consolidar e implementar as regras de negócio, composição de impostos e cálculos financeiros **exclusivamente para Kits do tipo LOCAÇÃO (`LOCACAO`) e COMODATO (`COMODATO`)** (não incluir regras de venda direta de equipamentos).

Implemente seguindo rigorosamente as especificações abaixo:

---

## 1. Diferença Estrutural entre `LOCACAO` e `COMODATO`

### 1.1 Natureza Tributária da Saída
- **ICMS na saída:** `0%` (não incide ICMS na locação nem no comodato de bens móveis).
- **`LOCACAO`:** **NÃO incide ISS (`aliq_iss = 0%`)** sobre a locação dos equipamentos (Súmula Vinculante nº 31 do STF).
- **`COMODATO`:** aplica-se **`aliq_iss`** (ex.: `5,00%`) conforme parametrização, respeitando o modo de faturamento:
  - **Faturamento Unificado (`faturamento_servico_separado = false`):** toda a mensalidade sofre a soma integral das alíquotas (`PIS + COFINS + CSLL + IRPJ + ISS`).
  - **Faturamento Separado (`faturamento_servico_separado = true`):**
    - *Grupo 1 (Locação/Equipamentos + instalação diluída):* tributa **apenas** `PIS + COFINS + CSLL + IRPJ` (**sem ISS**).
    - *Grupo 2 (Serviços: Manutenção + Monitoramento + Instalação avulsa):* tributa `PIS + COFINS + CSLL + IRPJ + ISS`.

### 1.2 Entrada dos Equipamentos (Aquisição para Ativo / Uso e Consumo)
- Cada equipamento do kit entra pelo seu **custo de aquisição** (`produto + frete + IPI + DIFAL` ou `ST` conforme flag `considerar_st_ou_difal`: padrão `DIFAL` para uso/consumo/ativo em compras interestaduais).
- Na entrada de `LOCACAO` / `COMODATO` com `DIFAL`, `credito_icms_compra = 0` (salvo regra específica de ativo imobilizado).

---

## 2. Como Criar e Parametrizar os `%` de Impostos

Crie uma tabela/estrutura de parâmetros por empresa e operação (`locacao` e `comodato`), permitindo override no próprio Kit:

### 2.1 Regime Atual (até 2026 — Tributos Por Dentro sobre a Mensalidade)
- **`aliq_pis`**: `0,65%` (Lucro Presumido — cumulativo) ou `1,65%` (Lucro Real — não cumulativo).
- **`aliq_cofins`**: `3,00%` (Lucro Presumido) ou `7,60%` (Lucro Real).
- **`aliq_iss`**: `0,00%` para `LOCACAO` pura | `% municipal` (padrão `5,00%`) para `COMODATO` / serviços vinculados.
- **`aliq_icms`**: `0,00%` (sempre zerado na saída de Locação e Comodato).
- **`aliq_irpj` e `aliq_csll` (Premissas Lucro Presumido — base de presunção 32%):**
  - **IRPJ:** alíquota `15%` + `10%` adicional (quando atinge o limite) = **`25%`** sobre base `32%` &rarr; **`8,00%`** sobre o faturamento bruto (ou `4,80%` sem adicional).
  - **CSLL:** alíquota `9%` ou **`8%`** com Bônus de Adimplência Fiscal (Lei nº 10.637/2002, art. 38) sobre base `32%` &rarr; **`2,56%`** sobre o faturamento bruto (ou `2,88%` sem bônus).
  - **Total IRPJ + CSLL (Presumido c/ Adicional + Bônus):** **`10,56%`** sobre a receita bruta.
  - *(Se Lucro Real: `25% IRPJ + 8% CSLL = 33%` incidentes sobre o Lucro/LAIR, e não sobre o faturamento).*

### 2.2 Reforma Tributária (2027+ — LC 214/2025 e Resolução SF nº 61/2026)
- **PIS e COFINS:** extintos a partir de 2027 (`0,00%`).
- **Locação de Bens Móveis (Art. 4º LC 214/2025):** passa a ter incidência de **CBS (`10,40%` em 2027)** e **IBS (`0,10%` em 2027)** calculados **por fora** (somados ao total faturado, sem reduzir a receita líquida).
- **Base de Cálculo CBS/IBS (2026–2032):** excluir ISS/PIS/COFINS remanescentes da base.
- **Compras Governamentais (Art. 472 LC 214/2025):** para clientes Órgão Público em 2027+, aplicar redutor uniforme de **`39,7%`** sobre CBS (`6,27%`) e IBS (`0,06%`).

---

## 3. Fórmulas de Cálculo do Kit (`LOCACAO` e `COMODATO`)

1. **Custo Total de Aquisição do Kit (`custo_aquisicao_kit`):**
   $$\text{custo\_aquisicao\_kit} = \sum (\text{custo\_unitário\_equip} + \text{frete} + \text{IPI} + \text{DIFAL/ST}) \times \text{qtd\_no\_kit}$$

2. **Taxa Financeira de Locação (`tx_locacao` — Tabela Price):**
   - Sendo $i = \frac{\text{taxa\_juros\_mensal}}{100}$ e $n = \text{prazo\_contrato\_meses}$:
     - Se $i > 0$ e $n > 0$:
       $$\text{tx\_locacao} = \frac{i}{1 - (1 + i)^{-n}}$$
     - Se $i = 0$ e $n > 0$:
       $$\text{tx\_locacao} = \frac{1}{n}$$

3. **Valor Mensal Base dos Equipamentos:**
   $$\text{locacao\_equip\_mensal} = (\text{custo\_aquisicao\_kit} \times \text{fator\_margem\_locacao}) \times \text{tx\_locacao}$$
   - Se **instalação inclusa (`instalacao_inclusa = true`)**: diluir $(\text{custo\_instalacao} \times \text{fator\_margem\_instalacao}) \times \text{tx\_locacao}$ na mensalidade.
   - Se **instalação avulsa (`instalacao_inclusa = false`)**: cobrar *upfront* (`valor_venda_instalacao = custo_instalacao × fator_margem_instalacao`).

4. **Serviços Recorrentes Mensais:**
   $$\text{mensal\_servicos} = (\text{custo\_manutencao\_mensal} \times \text{fator\_manutencao}) + \text{venda\_monitoramento\_mensal}$$

5. **Mensalidade Total do Kit (`valor_mensal_kit`):**
   $$\text{valor\_mensal\_kit} = \text{locacao\_equip\_mensal} + \text{instalacao\_diluida} + \text{mensal\_servicos}$$

6. **Tributos Mensais (`valor_impostos`) e Receita Líquida (`receita_liquida_mensal`):**
   - Calcular `valor_impostos` conforme regra unificada ou separada (seção 1.1).
   - $$\text{receita\_liquida\_mensal} = \text{valor\_mensal\_kit} - \text{valor\_impostos}$$

7. **Despesas, Lucro Mensal, Margem e ROI (Payback em Meses):**
   - Comissão e despesa operacional são tratadas como **investimento inicial (*upfront*)** e não se repetem mensalmente no lucro mensal de `LOCACAO`/`COMODATO`:
     $$\text{lucro\_mensal} = \text{receita\_liquida\_mensal} - \text{custo\_operacional\_mensal} - (\text{frete\_venda} + \text{despesas\_adm})$$
     $$\text{margem\_perc} = \left(\frac{\text{lucro\_mensal}}{\text{receita\_liquida\_mensal}}\right) \times 100$$
   - **Investimento Inicial e ROI (Payback):**
     - Em `LOCACAO`: $\text{investimento\_total} = \text{custo\_aquisicao\_kit} + \text{imposto\_instalacao\_upfront} + \text{comissao\_total}$
     - Em `COMODATO`: soma-se também a **despesa operacional** ($\text{investimento\_total} += \text{despesa\_operacional}$).
     - $$\text{ROI (meses)} = \frac{\text{investimento\_total}}{\text{lucro\_mensal}}$$

Entregue a modelagem de parâmetros tributários (`LOCACAO` vs `COMODATO`), o motor de cálculo com todas as fórmulas acima e testes unitários validando ambos os cenários (2026 e 2027+).
