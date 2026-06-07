# RAG Fiscal — Front (Next.js)

UI portfolio pour le **RAG local de documentation fiscale française** (DGFiP
brochure pratique, service-public.fr). Cette app est un **client HTTP pur**
de l'API FastAPI existante — elle ne touche pas au backend (retrieval,
rerank, génération, vérificateur, ingestion).

## Stack

- **Next.js 16.2** (App Router, React 19, Turbopack)
- **TypeScript** (strict)
- **Tailwind v4** (PostCSS)
- **Composants shadcn/ui hand-rolled** (Button, Card, Badge, Input, Textarea,
  Skeleton) — pas de CLI, zéro dépendance radix pour les primitives simples
- **lucide-react** pour les icônes
- `next-themes` n'est **pas** utilisé : un `ThemeProvider` maison (12 lignes)
  suffit, ça évite d'amener une lib pour un toggle

## Lancer en local

### 1. Démarrer l'API RAG (FastAPI, côté backend)

**Important : bind sur `127.0.0.1` (localhost only).** C'est cohérent avec
le front et évite d'exposer le port sur le LAN.

```bash
# depuis la racine du repo 6-RAG
$env:PYTHONPATH="src"
uv run --no-sync uvicorn rag.api.main:app --host 127.0.0.1 --port 8001
# Sanity :
curl http://127.0.0.1:8001/health
# -> {"status":"ok","llm_model":"qwen3:1.7b-q4_K_M","embedding_model":"bge-m3"}
```

> **Pourquoi :8001 et pas :8000 ?** Par défaut Next.js dev utilise :3000 et
> uvicorn :8000. Sur cette machine, :8000 était squatté par un process
> fantôme (détecté par `Get-NetTCPConnection` mais invisible à
> `tasklist`/`Get-Process`, probablement un zombie d'une session précédente
> ou un service). On a libéré :8000 mais on garde :8001 par convention
> pour cette machine. Pour revenir à :8000, change le port ET la var
> `NEXT_PUBLIC_API_URL` dans `.env.local`.

### 2. Démarrer le front

Le script `dev` bind sur **`127.0.0.1` strict** (pas d'exposition LAN).
Pour ouvrir au LAN (ex: démo depuis un autre poste), utilise `dev:lan`.

```bash
# depuis frontend/
npm install          # ou pnpm/yarn, une seule fois
npm run dev          # bind 127.0.0.1:3000
# ou :
npm run dev:lan      # bind 0.0.0.0:3000 (expose le dev server au LAN)
# -> http://127.0.0.1:3000
```

> **CORS.** L'API FastAPI expose `CORSMiddleware` avec
> `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]`. La
> var `CORS_ALLOWED_ORIGINS` (CSV, défaut
> `http://localhost:3000,http://127.0.0.1:3000`) contrôle les origines
> autorisées. Les DEUX écritures du loopback sont acceptées par défaut
> (les navigateurs les traitent comme des origines CORS distinctes, même
> si elles résolvent à la même IP). Le front Next.js est couvert quel que
> soit le spelling.

## Variables d'environnement

| Var                       | Défaut                  | Description                              |
| ------------------------- | ----------------------- | ---------------------------------------- |
| `NEXT_PUBLIC_API_URL`     | `http://127.0.0.1:8001` | Base URL de l'API RAG (FastAPI uvicorn)  |

Copier `.env.example` → `.env.local` (gitignored) pour overrider.

## Scripts

```bash
npm run dev      # next dev -H 127.0.0.1  (localhost only, Recommended)
npm run dev:lan  # next dev -H 0.0.0.0    (expose au LAN si besoin)
npm run build    # production build
npm run start    # start prod server (après build, bind 127.0.0.1)
npm run lint     # eslint (next/core-web-vitals + next/typescript)
```

## Arborescence

```
frontend/
├── .env.example              # template des variables d'env
├── .env.local                # gitignored, valeur réelle
├── README.md                 # ce fichier
├── package.json
├── tsconfig.json             # paths "@/*" -> src/*
├── next.config.ts
├── eslint.config.mjs
├── postcss.config.mls
└── src/
    ├── app/
    │   ├── layout.tsx        # root layout: header + footer + theme
    │   ├── page.tsx          # page "Question"
    │   └── globals.css       # tailwind v4 + tokens
    ├── components/
    │   ├── ui/               # primitives shadcn (button, card, badge, ...)
    │   ├── header.tsx
    │   ├── health-badge.tsx  # /health polling, vert/rouge
    │   ├── theme-provider.tsx
    │   ├── theme-toggle.tsx
    │   ├── answer-text.tsx   # rend la réponse + chips [n]
    │   └── sentence-check-item.tsx  # ✅/❌ mal cité / hallucination
    └── lib/
        ├── api.ts            # fetch client typé (/health /documents /query)
        ├── types.ts          # miroir des schémas Pydantic
        └── utils.ts          # cn() = clsx + tailwind-merge
```

## Endpoints API consommés

| Méthode | Chemin       | Usage                                                  |
| ------- | ------------ | ------------------------------------------------------ |
| GET     | `/health`    | Badge d'état du header (polling 30 s, pause si onglet caché) |
| POST    | `/query`     | Question grounded, body `{question, top_k?, backend?, include_trace?}` |
| GET     | `/documents` | (Prévu pour la page Corpus — NEXT)                     |

## Comportements clés

- **Refus** : la chaîne `REFUSAL_MESSAGE` du serveur est rendue telle quelle
  (jamais réécrite, jamais traduite — règle dure du `CLAUDE.md`).
- **503** : bannière dédiée "Backend de génération/retrieval indisponible"
  + lien vers `/docs` pour debug.
- **422** : bannière "Question invalide" avec le détail.
- **Cold start** : la 1ère requête `/query` peut prendre 1–2 min (chargement
  reranker + génération sur GPU 4 GB). Skeleton + message pédagogique.
- **Citations cliquables** : un chip `[n]` dans la réponse scroll la carte de
  citation correspondante.
- **Thème** : suit l'OS au premier load, persisté en `localStorage`, flash
  évité via script inline pre-paint.

## Ce que ce sprint ne fait PAS (voir HANDOFF NEXT)

- Page Corpus (`/documents`)
- Toggle retrieval hybride ↔ dense seul
- Polish UX (animations, score-rerank sur graphe, …)
- Docker du front
- CORS sur l'API (résolu Phase 7.1)
