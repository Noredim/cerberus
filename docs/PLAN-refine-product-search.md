# Plano: Refinamento da Busca de Produtos no Catálogo e Correlação de Kits

> **Status:** Em Planejamento / Implementação  
> **Data:** 15/10/2026  
> **Módulos Afetados:** Backend (`ProductService`, `src/core/search.py`) e Frontend (`ProductSearchModal.tsx`)  

---

## 1. Contexto e Problema Identificado

Na tela de correlação de KITs com o ERP Inside (modal **Selecionar Produto do Catálogo — Empresa 01 / Empresa 02**), ao digitar um termo como `"mini"`, a listagem exibia produtos como:
1. `NOBREAK MINI III 1000VA...` (correspondência real com a palavra "MINI")
2. `CANALETA MINICANAL...` (correspondência real com prefixo de palavra "MINICANAL")
3. `CAIXA DE PASSAGEM SOBREPOR ALUMINIO...` (ruído: capturado por conter `"mini"` dentro de `"aluMINIo"`)
4. `CONDULETE ALUMINIO 1` (ruído: capturado por conter `"mini"` dentro de `"aluMINIo"`)

### Causas Raiz:
1. **Frontend:** `ProductSearchModal.tsx` executava `searchTerm.trim()`, descartando espaços digitados pelo usuário (ex: `"mini "` virava `"mini"`).
2. **Backend:** O filtro no PostgreSQL utilizava apenas `unaccent_ilike('%mini%')`, sem distinção de fronteira de palavra, casando no meio de outras palavras como `"ALUMINIO"`.
3. **Ordenação:** O `order_by` priorizava apenas saldo de estoque e custo na empresa (`stock_pos.desc(), cost_pos.desc()`), sem qualquer pontuação de **relevância textual**. Produtos com estoque contendo `"aluminio"` competiam em pé de igualdade ou acima de produtos com `"MINI"`.

---

## 2. Requisito Alinhado com o Usuário

O usuário definiu a regra de negócio exata:
> *"que ele traga primariamente o texto completo conforme escrito pelo usuário, inclusive levando em considerações espaços no final da palavra, para depois trazer referência com o texto escrito sem espaços. Ex.: usuário digita 'mini ', primeiro ele busca as correspondências como 'mini rack' etc... depois de trazer ele traz as palavras contendo o texto digitado sem o espaço 'mini', então ele traz por ex.: 'aluminio'..."*

---

## 3. Arquitetura da Solução

### 3.1 Frontend (`ProductSearchModal.tsx`):
- Modificar o envio de `q`: usar `searchTerm.trimStart()` em vez de `searchTerm.trim()`.
- Espaços finais intencionais (como `"mini "`) são preservados e enviados para a API (`/cadastro/produtos?q=mini%20`).

### 3.2 Backend (`ProductService.list_products` & `src/core/search.py`):
Implementar ordenação por **Pontuação de Relevância Textual (`relevance_score`)** via `CASE WHEN` no PostgreSQL:

| Tier | Critério de Relevância | Pontuação | Exemplo com `"mini "` | Exemplo com `"mini"` |
| :--- | :--- | :---: | :--- | :--- |
| **10** | SKU / Código exato ou Código ERP Inside | **1000 - 950** | SKU: `PRD-001` | SKU: `PRD-001` |
| **9** | **Frase exata com espaço** (quando `has_trailing_space = True`) | **850 - 800** | `"MINI RACK"`, `"NOBREAK MINI III"` | N/A |
| **8** | Nome começa com o termo sem espaço | **750** | `"MINI ..."` | `"MINI RACK..."` |
| **7** | Palavra inteira exata delimitada por espaços | **700** | `"NOBREAK MINI III"` | `"NOBREAK MINI III"` |
| **6** | Palavra dentro do nome começa com o termo | **600** | `"CANALETA MINICANAL"` | `"CANALETA MINICANAL"` |
| **5** | Múltiplos tokens (ex: `"nobreak 1000"`) | **550 - 450** | Frase contígua ou todos os tokens presentes | Frase contígua ou todos os tokens presentes |
| **4** | Substring genérica no meio de palavra (sem espaços) | **200** | `"ALUMINIO"` | `"ALUMINIO"` |
| **3** | NCM parcial | **100** | NCM compatível | NCM compatível |

### 3.3 Prioridade Final da Ordenação:
1. `relevance_score.desc()` *(Relevância textual é prioritária quando há busca)*
2. `stock_pos.desc()` *(Dentro do mesmo nível de relevância, prioriza quem tem estoque na empresa selecionada)*
3. `cost_pos.desc()` *(Prioriza custo válido)*
4. `desc(Product.created_at)` *(Mais recentes)*

---

## 4. Arquivos Modificados

1. `apps/api/src/core/search.py`: Adição de utilitários de busca por fronteira de palavra / prefixo se aplicável.
2. `apps/api/src/modules/products/service.py`: Implementação da ordenação por relevância multi-nível e preservação de espaços.
3. `apps/web/src/components/modals/ProductSearchModal.tsx`: Preservação de espaços finais no `searchTerm`.

---

## 5. Plano de Validação e Testes

1. Teste de sintaxe Python e compilação SQLAlchemy.
2. Execução de script de teste contra o banco de dados simulando:
   - Busca por `"mini"`: Verifica se `"NOBREAK MINI"` e `"MINICANAL"` vêm antes de `"ALUMINIO"`.
   - Busca por `"mini "`: Verifica se itens com `"MINI "` vêm antes de `"MINICANAL"` e `"ALUMINIO"`.
   - Busca por múltiplos termos `"nobreak 1000"`: Verifica se encontra `"NOBREAK MINI III 1000VA"`.
3. Verificação do bundle frontend do Vite.
