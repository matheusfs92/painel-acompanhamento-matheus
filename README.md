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

Por padrão, `atualizar.py` já sincroniza as fontes, publica no GitHub e confere
o site ao vivo. Use `--sem-publicar` só para teste local.

## Automação (23/12/2026, pedido do Matheus: “tem que ser automático”)

- Um vigia confere as fontes a cada **5 minutos**, sem gastar uma conversa nova
  quando nada muda.
- Fontes: registros das rotinas, dados do Emprego no Brasil, API dos Encartes,
  arquivos reais do vídeo em produção, estado de publicação do vídeo
  (`video-educativo-v2/publicacao-estado.json`, uma etapa por rede) e
  tarefas/etapas do `dados.json`. Etapa de publicação já marcada feita nunca
  volta atrás numa sincronização. Links confirmados de YouTube, Facebook,
  Instagram e X viram botões clicáveis no cartão do vídeo; rede ainda sem
  link confirmado continua pendente na porcentagem.
- Mudou alguma fonte: `sincronizar_publicar.py` atualiza tarefas/rotinas,
  publica só os arquivos diferentes no GitHub e confere o Pages ao vivo por MD5.
- Nada mudou: nenhum commit novo.
- A página aberta no celular busca `dados.json` novo a cada 30 segundos.
- Aprovação do Matheus continua humana. Senha, conta, e-mail, valor pessoal e
  documento privado são barrados antes de publicar.

## Regra honesta

- Etapa só marca feita quando foi feita de verdade.
- Tarefa esperando aprovação do Matheus fica em "aguardando", com a porcentagem parada.
- Rotina bloqueada aparece como bloqueada, nunca como verificada.

## Melhorias de 23/12/2026 (pedido: todas as 8)

1. Tarefa atual no topo, com porcentagem gigante e próximo passo.
2. Porcentagem maior nos cartões.
3. Botão **Aprovar / Esperar** nas tarefas aguardando: copia a frase pronta
   ("Aprovo: ...") para colar no chat. O painel é página pública estática,
   então a aprovação só vale quando a frase chega no chat — o botão avisa isso.
4. Histórico de concluídos agrupado por dia, com contagem de entregas.
5. Aviso "Precisa de ti / travado": tarefas aguardando, rotinas bloqueadas
   e dados sem atualização há mais de 24 horas.
6. Busca fácil: sem acento, várias palavras, botões rápidos, limpar e
   contagem de resultados. Busca também dentro das etapas.
7. Link direto por tarefa: `#tarefa-<id>`, com botão copiar e destaque ao abrir.
8. Atualiza sozinho de verdade: confere `dados.json` a cada 30 segundos,
   ao voltar para a aba, ao focar a janela e ao recuperar internet.
   Mostra hora da conferência e contagem para a próxima; só redesenha se
   algo mudou, preservando busca, filtro e etapas abertas.

## Correção dos botões (23/12/2026, print do Matheus)

- "Abrir esta tarefa" era link âncora: se a tarefa estava escondida pela
  busca/filtro, ou o `#tarefa-...` já estava na barra, tocar não fazia nada.
  Agora é botão que limpa busca e filtro, abre as etapas, destaca o cartão
  e rola até ele — inclusive tocando de novo.
- "Copiar link" podia falhar no celular e mesmo assim dizer que copiou.
  Agora confirma no próprio botão ("✓ Link copiado") e, se o celular
  bloquear a cópia automática, abre quadro com o texto para copiar na mão.
- Menu de baixo (Tarefas/Rotinas/Pronto/Projetos) destrava a seção quando
  ela está escondida pelo filtro atual.
- Teste automatizado dos toques (abrir escondida, segundo toque, copiar,
  cópia bloqueada, menu de baixo, link do aviso) passou antes de publicar.
