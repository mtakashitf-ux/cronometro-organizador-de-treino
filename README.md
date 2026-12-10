# Cronômetro e Organizador de Treino (offline)

Cronômetro e organizador de treinos para Android, 100% offline.
Python + Flet + SQLite.

<p>
  <img src="docs/etapa2-descanso.png" width="230" alt="Descanso">
  <img src="docs/etapa2-tabata.png" width="230" alt="Intervalado">
  <img src="docs/etapa3-ficha.png" width="230" alt="Ficha de treino">
</p>
<p>
  <img src="docs/etapa4-dashboard.png" width="230" alt="Dashboard">
  <img src="docs/etapa4-registro-series.png" width="230" alt="Registro por série com aquecimento">
  <img src="docs/etapa4-wod.png" width="230" alt="Placar de WOD">
</p>

## Funcionalidades

- **Cronômetro** em 5 modos: Geral (com voltas), Descanso (+1 min / +15 s e atalhos), Intervalado (estilo Tabata), Meta por minuto (EMOM) e Contra o relógio (AMRAP, contador de rounds). O ícone "!" em cada modo explica como usar.
- Roda em `asyncio`: o tempo continua correndo enquanto você navega ou edita cargas.
- Alertas com bipe 3-2-1, som e vibração na troca de fase, flash na cor da fase e tela sempre ligada durante o timer.
- **Mostrador com ponteiros**: escala 0-60; ponteiro pequeno = segundos (1 volta = 1 min), grande = minutos (1 volta = 1 h). Andam com o tempo e, no Descanso, dá para arrastar para ajustar o tempo (ímã leve de 15 s).
- **Alarme de fim** em janela própria: som em loop até deslizar para desbloquear ou apertar Reset.
- **Segundo plano (Android)**: com o app minimizado, uma notificação mostra o tempo correndo (foreground service) e o fim é agendado como alarme do sistema, que toca e acende a tela mesmo com o celular bloqueado.
- **Fichas de treino** (CRUD completo, duplicar), exercícios com séries, reps, carga, descanso (min:seg) e observações.
- **Registro de carga** com comparação automática com o treino anterior, recorde por exercício e histórico geral.
- **Registro por série** (modelo Hevy/Strong): carga e reps de cada série, com tipo Normal, Aquecimento (A), Até a falha (F) ou Drop set (D). A ficha prevê quantas séries de aquecimento o exercício tem e já sugere a rampa de carga.
- **Placar de WOD** (modelo Wodify/SugarWOD) nas fichas de CrossFit/funcional: Por tempo, AMRAP (rounds + reps), EMOM, Intervalado ou Carga máxima, com Rx/Adaptado e descrição dos movimentos.
- **Dashboard** na aba Treinos: dias treinados (semana, 30 dias, média semanal, semanas seguidas e calendário de 13 semanas) e gráfico de evolução da carga máxima por exercício, com recorde e 1RM estimado (Epley). Séries de aquecimento nunca entram nos números.
- Botão de descanso no exercício abre o cronômetro já configurado.
- 100% offline: todos os dados ficam em SQLite no aparelho.

## Arquitetura

- `timer_service.py`: motor do cronômetro sem UI, baseado em `CLOCK_BOOTTIME` (continua contando com o aparelho em suspensão) e testado com relógio falso.
- `dial_math.py` + `views/dial.py`: matemática do arraste dos ponteiros (ângulo, voltas, corretor de 15 s) separada do desenho em `flet.canvas`.
- `notification_service.py`: notificação com cronômetro nativo do Android e alarme agendado via [flet-android-notifications](https://github.com/alex-stoica/flet-android-notifications).
- `database.py`: camada SQLite com migração por `PRAGMA user_version`, chaves estrangeiras com `ON DELETE CASCADE`. Cada registro guarda todas as séries (`set_logs`); o resumo em `load_history` usa só as séries válidas.
- `stats.py` + `views/dashboard.py`: cálculos do dashboard sem UI (testados) e gráficos desenhados em `flet.canvas`, sem biblioteca extra no APK.
- `views/`: telas em Flet; todas ficam montadas num `Stack` e só muda a visibilidade, para o timer seguir rodando entre abas.

## Estrutura

```
app-treino/
├── pyproject.toml        # config do flet build (APK) e permissões Android
├── scripts/patch_android.py  # ajusta o manifest gerado (serviço, alarme, tela cheia)
├── requirements.txt
├── src/
│   ├── main.py           # entrada + barra de navegação
│   ├── database.py       # SQLite: fichas, exercícios, séries, WODs, settings
│   ├── models.py         # dataclasses (séries, WOD, cronômetro)
│   ├── stats.py          # frequência e escala dos gráficos (testável)
│   ├── timer_service.py  # motor do cronômetro (sem UI, testável)
│   ├── dial_math.py      # ângulos e arraste dos ponteiros (testável)
│   ├── alert_service.py  # bipes gerados em memória, alarme em loop, vibração
│   ├── notification_service.py  # notificação em segundo plano + alarme do sistema
│   ├── theme.py          # cores (escuro + laranja)
│   ├── assets/
│   └── views/
│       ├── common.py
│       ├── timer_view.py
│       ├── dial.py       # mostrador com ponteiros arrastáveis
│       ├── workouts_view.py
│       ├── workout_detail_view.py
│       ├── session_dialog.py  # registro por série e placar de WOD
│       ├── dashboard.py  # frequência + evolução de carga
│       └── history_view.py
└── tests/
    ├── test_background.py
    ├── test_database.py
    ├── test_dial_math.py
    ├── test_stats.py
    └── test_timer_service.py
```

## Rodar no PC (Windows)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
flet run src/main.py
```

## Testes

```
python -m unittest discover -s tests -v
```

## Status

- [x] Etapa 1: base, banco e navegação
- [x] Etapa 2: cronômetro (geral, descanso, Tabata, EMOM, AMRAP)
- [x] Etapa 3: organizador de treinos com histórico de carga
- [x] Etapa 4: APK
- [x] Alarme com janela de desbloqueio, notificação e alarme com tela desligada
- [x] Dashboard (frequência e evolução de carga), registro por série com aquecimento, placar de WOD

### Próximos passos

- [ ] **UI/UX detalhado**: identidade visual própria (logomarca, ícone do app e tela de abertura), paleta e tipografia definidas num guia de estilo, ícones consistentes entre as telas, animações de transição e revisão de acessibilidade (contraste, tamanho de toque e textos)
- [ ] Gamificação: XP e níveis, ofensiva (streak), lootbox e personagem com inventário

## Gerar o APK

Automático: cada push na branch `main` roda os testes e gera o APK no GitHub Actions
(aba **Actions** > último build > **Artifacts** > `app-treino-apk`).

Manual no PC (baixa Flutter e Android SDK na primeira vez, vários GB). O build
roda duas vezes porque o manifest gerado precisa do patch das notificações:

```
flet build apk
python scripts/patch_android.py build/flutter
flet build apk
```

A primeira passada pode falhar no Gradle; é esperado, o patch corrige.
O arquivo sai em `build/apk/`.

Na primeira vez que iniciar um timer, o Android pede permissão de notificações:
aceite, senão o alarme com a tela desligada não aparece.
