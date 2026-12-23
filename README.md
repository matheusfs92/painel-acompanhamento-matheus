# Painel do Matheus

Site profissional para o Matheus ver o que pediu para acompanhar, o status de cada tarefa e a porcentagem feita.

## Como funciona

- `index.html` é a página que ele abre no celular.
- `dados.json` guarda tarefas, etapas, rotinas, concluídos e projetos.
- A porcentagem é calculada sozinha: etapas feitas divididas pelo total de etapas.
- A página busca o `dados.json` de novo a cada minuto, sem precisar atualizar na mão.
- Página pública: nunca colocar senha, conta, valor pessoal ou documento privado aqui.

## Como atualizar uma tarefa

```bash
python3 atualizar.py --listar
python3 atualizar.py --id felipe-lupion-print --etapa 4 --feita
python3 atualizar.py --id felipe-lupion-print --status "publicando" --categoria agora --proximo "Conferir no Facebook"
```

Depois de atualizar o `dados.json`, publicar `index.html` e `dados.json` no GitHub e conferir o site ao vivo com link novo `?v=`.

## Regra honesta

- Etapa só marca feita quando foi feita de verdade.
- Tarefa esperando aprovação do Matheus fica em "aguardando", com a porcentagem parada.
- Rotina bloqueada aparece como bloqueada, nunca como verificada.
