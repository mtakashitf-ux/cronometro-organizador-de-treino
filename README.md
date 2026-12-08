# Cronômetro e Organizador de Treino (offline)

Cronômetro e organizador de treinos para Android, 100% offline.
Python + Flet + SQLite.

<p>
  <img src="docs/etapa2-descanso.png" width="230" alt="Descanso">
  <img src="docs/etapa2-tabata.png" width="230" alt="Tabata">
  <img src="docs/etapa3-ficha.png" width="230" alt="Ficha de treino">
</p>

## Funcionalidades

- **Cronômetro** em 5 modos: Geral (com voltas), Descanso (+1 min / +15 s e atalhos), Tabata, EMOM e AMRAP (contador de rounds).
- Roda em `asyncio`: o tempo continua correndo enquanto você navega ou edita cargas.
- Alertas com bipe 3-2-1, som e vibração na troca de fase, flash na cor da fase e tela sempre ligada durante o timer.
- **Fichas de treino** (CRUD completo, duplicar), exercícios com séries, reps, carga, descanso (min:seg) e observações.
- **Registro de carga** com comparação automática com o treino anterior, recorde por exercício e histórico geral.
- Botão de descanso no exercício abre o cronômetro já configurado.
- 100% offline: todos os dados ficam em SQLite no aparelho.

## Arquitetura

- `timer_service.py`: motor do cronômetro sem UI, baseado em `time.monotonic()` (preciso mesmo se a tela atualizar devagar) e testado com relógio falso.
- `database.py`: camada SQLite com migração por `PRAGMA user_version`, chaves estrangeiras com `ON DELETE CASCADE`.
- `views/`: telas em Flet; todas ficam montadas num `Stack` e só muda a visibilidade, para o timer seguir rodando entre abas.

## Estrutura

```
app-treino/
├── pyproject.toml        # config do flet build (APK)
├── requirements.txt
├── src/
│   ├── main.py           # entrada + barra de navegação
│   ├── database.py       # SQLite: fichas, exercícios, histórico de carga, settings
│   ├── models.py         # dataclasses
│   ├── timer_service.py  # motor do cronômetro (sem UI, testável)
│   ├── alert_service.py  # bipes gerados em memória + vibração + tela ligada
│   ├── theme.py          # cores (escuro + laranja)
│   ├── assets/
│   └── views/
│       ├── common.py
│       ├── timer_view.py
│       ├── workouts_view.py
│       ├── workout_detail_view.py
│       └── history_view.py
└── tests/
    ├── test_database.py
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
- [ ] Etapa 4: APK
- [ ] Futuro: gamificação

## Gerar o APK

Automático: cada push na branch `main` roda os testes e gera o APK no GitHub Actions
(aba **Actions** > último build > **Artifacts** > `app-treino-apk`).

Manual no PC (baixa Flutter e Android SDK na primeira vez, vários GB):

```
flet build apk
```

O arquivo sai em `build/apk/`.
