# Cronômetro e Organizador de Treino (offline)

Cronômetro e organizador de treinos para Android, 100% offline.
Python + Flet + SQLite.

<p>
  <img src="docs/etapa2-descanso.png" width="230" alt="Descanso">
  <img src="docs/etapa2-tabata.png" width="230" alt="Intervalado">
  <img src="docs/etapa3-ficha.png" width="230" alt="Ficha de treino">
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
- Botão de descanso no exercício abre o cronômetro já configurado.
- 100% offline: todos os dados ficam em SQLite no aparelho.

## Arquitetura

- `timer_service.py`: motor do cronômetro sem UI, baseado em `CLOCK_BOOTTIME` (continua contando com o aparelho em suspensão) e testado com relógio falso.
- `dial_math.py` + `views/dial.py`: matemática do arraste dos ponteiros (ângulo, voltas, corretor de 15 s) separada do desenho em `flet.canvas`.
- `notification_service.py`: notificação com cronômetro nativo do Android e alarme agendado via [flet-android-notifications](https://github.com/alex-stoica/flet-android-notifications).
- `database.py`: camada SQLite com migração por `PRAGMA user_version`, chaves estrangeiras com `ON DELETE CASCADE`.
- `views/`: telas em Flet; todas ficam montadas num `Stack` e só muda a visibilidade, para o timer seguir rodando entre abas.

## Estrutura

```
app-treino/
├── pyproject.toml        # config do flet build (APK) e permissões Android
├── scripts/patch_android.py  # ajusta o manifest gerado (serviço, alarme, tela cheia)
├── requirements.txt
├── src/
│   ├── main.py           # entrada + barra de navegação
│   ├── database.py       # SQLite: fichas, exercícios, histórico de carga, settings
│   ├── models.py         # dataclasses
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
│       └── history_view.py
└── tests/
    ├── test_background.py
    ├── test_database.py
    ├── test_dial_math.py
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
- [ ] Futuro: gamificação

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
