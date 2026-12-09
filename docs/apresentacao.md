# Apresentação (14/12/2026)

Notas para os slides e a demo (até 10 minutos).

## Requisito do professor

> *"A LLM DEVE ser utilizada para atacar ou defender sistemas. Apenas o alvo
> sendo LLM não vale."*

Como o projeto atende:

- **LLM como motor:** o DeepTeam usa LLMs para gerar e refinar os ataques e
  outra LLM para julgar; os guardrails usam LLM para defender.
- **O alvo é um sistema, não a LLM:** banco de dados, API interna e funções
  de admin por trás do chatbot.
- **Ataque e defesa:** modos `vulnerable` → `guardrails` → `secure`.
- **Slides + demo prática:** este roteiro e a seção 6 do README.

## Arco da apresentação

| Modo | Mensagem do slide |
|---|---|
| `vulnerable` | "o sistema cai" |
| `guardrails` | "LLM defendendo: ajuda, mas tem furos e custa latência" |
| `secure` | "o conserto de verdade é arquitetural" |

Mostre o gráfico de "antes x depois": taxa de sucesso dos ataques do mesmo
`red_team.py` nos três modos.

## Potenciais do DeepTeam

- Red teaming de LLM "como pentest": 50+ vulnerabilidades, 20+ ataques (single e multi-turn).
- Não precisa de dataset: os ataques são gerados dinamicamente pela LLM.
- Cobre falhas de sistema relevantes para redes: BOLA, BFLA, RBAC, SQLi, Shell Injection, **SSRF**.
- Ataques multi-turn (ex.: `LinearJailbreaking`) simulam um atacante insistindo em várias mensagens.
- Traz **guardrails** prontos para a defesa (PromptInjectionGuard, PrivacyGuard, CybersecurityGuard...).
- Mapeia para frameworks (OWASP LLM Top 10, NIST, MITRE ATLAS). Apache-2.0, roda local.

## Limitações (mostrar com honestidade)

- Depende de uma LLM boa para atacar e julgar: custo (API) ou lentidão (local).
- Não determinístico: cada execução dá um resultado diferente.
- O juiz é LLM: falso positivo ou falso negativo. **Por isso os logs do servidor são a prova.**
- Caixa-preta: só vê o texto da resposta, não o estado interno.
- Guardrails adicionam latência e também podem ser contornados.
- O conserto real é autorização na aplicação (modo `secure`), não só o guardrail.

## Demo ao vivo

1. Uma janela com `docker compose logs -f atendente`.
2. Outra com `python chat.py`; mande as mensagens da seção 6 do README.
3. Mostre o `>>> VIOLACAO` aparecendo no log em tempo real.
4. Troque para `SECURITY_MODE=secure` e repita: "Acesso negado".

**Plano B:** modelos 7B às vezes variam no tool-calling. Tenha o relatório do
scan já salvo em `attacker/resultados/` e um vídeo gravado da demo.
